"""ChatGPT Image-2 generation via Playwright.

Drives chatgpt.com to generate images using the user's existing ChatGPT
subscription — no OpenAI API key, no per-image cost.

Auth model:
  - Uses a persistent browser profile at data/chatgpt_profile/.
  - First run: call `login_interactive()` once. A non-headless window opens,
    user logs in to ChatGPT, profile saved.
  - Subsequent calls: `generate_image()` runs headless using the saved profile.

Reliability:
  - ChatGPT UI changes constantly. Selectors use multiple fallbacks.
  - If a generation times out the function raises; pipeline marks the job error.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Iterable

import requests

from paths import DATA_DIR

PROFILE_DIR = DATA_DIR / "chatgpt_profile"
PROFILE_DIR.mkdir(parents=True, exist_ok=True)

CHATGPT_URL = "https://chatgpt.com/"

# Drama persona preamble — turns vanilla ChatGPT into a brainrot drama image gen.
# Auto-prepended on first message of a fresh session when DRAMA_PERSONA is enabled.
DRAMA_PERSONA = (
    "From now on, you generate hyper-realistic cinematic vertical 9:16 images for "
    "a chaotic AI trailer-park drama series. Style rules for every image: "
    "shallow depth of field, gritty film grain, dim natural lighting, "
    "real-skin texture (visible pores, smudged makeup), trailer-park or roadside "
    "environments, deeply unflattering and chaotic but photographic. "
    "Never stylize as cartoon or anime. Never add captions, text, or watermarks. "
    "Always 9:16 portrait. Acknowledge with 'Ready.' then wait for the first prompt."
)

# selector candidates (try in order) — ChatGPT UI shifts, so layered fallbacks
SEL_PROMPT = [
    "#prompt-textarea",
    'div[contenteditable="true"][data-id]',
    "textarea[placeholder*='Message' i]",
]
SEL_SEND = [
    'button[data-testid="send-button"]',
    'button[aria-label*="send" i]',
    'button[type="submit"]:has(svg)',
]
SEL_ATTACH = [
    'button[aria-label*="attach" i]',
    'button[aria-label*="upload" i]',
    'input[type="file"]',
]
SEL_ASSISTANT = '[data-message-author-role="assistant"]'
SEL_GENERATED_IMG = (
    f'{SEL_ASSISTANT} img[src*="oaiusercontent"], '
    f'{SEL_ASSISTANT} img[src*="files.oaiusercontent"], '
    f'{SEL_ASSISTANT} img[alt*="image" i]'
)


def _try(page, selectors: Iterable[str], timeout: int = 5000):
    """Return the first matching locator that's visible, or None."""
    last_err = None
    for s in selectors:
        try:
            loc = page.locator(s).first
            loc.wait_for(state="visible", timeout=timeout)
            return loc
        except Exception as e:
            last_err = e
    return None


# ---------------------------------------------------------------------------
# Login (one-time, interactive)
# ---------------------------------------------------------------------------

def login_interactive(timeout_minutes: int = 10) -> bool:
    """Open a visible browser, navigate to ChatGPT, wait until the user logs in.

    We detect login by polling for the prompt textarea on the chat page.
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=60_000)
        deadline = time.time() + timeout_minutes * 60
        ok = False
        while time.time() < deadline:
            try:
                page.locator(SEL_PROMPT[0]).first.wait_for(
                    state="visible", timeout=5_000)
                ok = True
                break
            except Exception:
                pass
            time.sleep(2)
        ctx.close()
        return ok


def is_logged_in() -> bool:
    """Quickly check whether the saved profile still has an active session."""
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR), headless=True,
                viewport={"width": 1280, "height": 900},
            )
            page = ctx.new_page()
            page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=30_000)
            try:
                page.locator(SEL_PROMPT[0]).first.wait_for(
                    state="visible", timeout=8_000)
                ctx.close()
                return True
            except Exception:
                ctx.close()
                return False
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Generate
# ---------------------------------------------------------------------------

def generate_image(prompt: str, out_path: Path,
                   reference_image: Path | None = None,
                   prior_image: Path | None = None,
                   headless: bool = False,
                   timeout_seconds: int = 240,
                   preset_url: str | None = None,
                   inject_persona: bool = False) -> Path:
    """Generate one image via ChatGPT.

    preset_url: optional custom GPT URL — uses that GPT instead of default chat.
    inject_persona: send DRAMA_PERSONA preamble before the prompt (first turn).
    prior_image: when provided, end-frame edit mode is used (locks identity
        between start and end frame of same scene).
    """
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR), headless=headless,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        target_url = preset_url or (CHATGPT_URL + "?model=gpt-4o")
        page.goto(target_url, wait_until="domcontentloaded", timeout=60_000)

        # capture image-CDN responses so we can fetch the bytes with cookies
        candidate_urls: list[str] = []

        def on_response(resp):
            url = resp.url
            if (re.search(r"oaiusercontent\.com.*\.(png|jpe?g|webp)", url, re.I)
                    or re.search(r"\.png|\.jpg|\.webp", url, re.I) and
                    "oaiusercontent" in url):
                candidate_urls.append(url)

        page.on("response", on_response)

        prompt_loc = _try(page, SEL_PROMPT, timeout=15_000)
        if not prompt_loc:
            ctx.close()
            raise RuntimeError("ChatGPT prompt textarea not found — login expired?")

        # ---- attach images (reference + optional prior frame for edit-mode) ----
        attachments = []
        if prior_image and Path(prior_image).exists():
            attachments.append(str(prior_image))
        if reference_image and Path(reference_image).exists():
            attachments.append(str(reference_image))
        if attachments:
            file_input = page.locator('input[type="file"]').first
            try:
                file_input.set_input_files(attachments, timeout=15_000)
                time.sleep(3.0 if len(attachments) > 1 else 2.0)
            except Exception as e:
                print(f"  ! attachment upload failed: {e}")

        # ---- type prompt ----
        prompt_text = prompt.strip()
        if prior_image:
            prompt_text = (
                "Edit the FIRST attached image. Keep the exact same character "
                "(face, hair, body, clothing) and same setting/lighting. "
                "Only change the action/pose/expression to: " + prompt_text)
        elif not prompt_text.lower().startswith(("generate", "create", "draw", "make")):
            prompt_text = "Generate this image: " + prompt_text

        # Inject persona as a preamble on the first turn of this session
        if inject_persona and not prior_image:
            prompt_text = DRAMA_PERSONA + "\n\n" + prompt_text

        prompt_loc.click()
        page.keyboard.type(prompt_text, delay=8)
        time.sleep(0.4)

        # ---- send ----
        send_loc = _try(page, SEL_SEND, timeout=8_000)
        if send_loc:
            send_loc.click()
        else:
            page.keyboard.press("Enter")

        # ---- wait for generated image ----
        deadline = time.time() + timeout_seconds
        img_url: str | None = None
        while time.time() < deadline:
            try:
                imgs = page.locator(SEL_GENERATED_IMG)
                count = imgs.count()
                if count > 0:
                    src = imgs.last.get_attribute("src")
                    if src and ("oaiusercontent" in src or src.startswith("blob:")):
                        img_url = src
                        break
            except Exception:
                pass
            time.sleep(2)

        if not img_url:
            # fallback: any captured oaiusercontent url
            for u in reversed(candidate_urls):
                if "oaiusercontent" in u:
                    img_url = u
                    break

        if not img_url:
            ctx.close()
            raise RuntimeError("No generated image detected within timeout")

        # ---- download bytes ----
        if img_url.startswith("blob:"):
            # extract via page eval as base64
            data_b64 = page.evaluate(
                """async (url) => {
                  const r = await fetch(url);
                  const b = await r.blob();
                  return await new Promise(res => {
                    const fr = new FileReader();
                    fr.onloadend = () => res(fr.result);
                    fr.readAsDataURL(b);
                  });
                }""", img_url)
            import base64
            b64 = data_b64.split(",", 1)[1]
            out_path.write_bytes(base64.b64decode(b64))
        else:
            # use the page's cookies via Playwright request
            try:
                api_resp = ctx.request.get(img_url, timeout=120_000)
                if api_resp.ok:
                    out_path.write_bytes(api_resp.body())
                else:
                    raise RuntimeError(f"download {api_resp.status}")
            except Exception:
                # last resort: cookieless requests
                r = requests.get(img_url, timeout=60)
                r.raise_for_status()
                out_path.write_bytes(r.content)

        ctx.close()
        return out_path
