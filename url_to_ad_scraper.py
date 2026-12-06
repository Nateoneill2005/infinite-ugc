"""URL-to-Ad product page fetch + image extraction.

Scrapy assessment (intentionally NOT used here):
  Full Scrapy is overkill for synchronous single-URL fetches inside a Flask API.
  Scrapy excels at large crawls with scheduling, pipelines, and item stores — not
  one-off PDP requests that must finish within a gunicorn worker timeout.
  Instead we use a lightweight Scrapy-inspired middleware chain:
    curl_cffi (Chrome TLS) → Playwright (stealth) → Playwright + residential proxy.

Proxy env (first match wins):
  URL_TO_AD_PROXY → SCRAPER_HTTP_PROXY → META_AD_LIBRARY_PROXY
"""

from __future__ import annotations

import html as _html
import json as _json
import logging
import os
import re
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qs, unquote, urlparse, urljoin

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
FETCH_TIMEOUT = 25
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MIN_PRODUCT_IMAGE_SCORE = 15

_BOT_WALL_TOKENS = (
    "checking your browser",
    "just a moment",
    "cf-browser-verification",
    "attention required",
    "enable javascript and cookies",
    "access denied",
    "request blocked",
    "bot detection",
)


def normalize_product_url(url: str) -> str:
    """Ensure a paste-friendly product URL has a scheme (https://)."""
    url = (url or "").strip()
    if not url:
        raise ValueError("URL required")
    if url.startswith("//"):
        url = f"https:{url}"
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        if "://" in url:
            raise ValueError("URL must use http or https")
        if not url.startswith("/"):
            url = f"https://{url.lstrip('/')}"
        else:
            raise ValueError("Invalid URL — paste a full product link")
    return url


def validate_public_http_url(url: str) -> str:
    url = normalize_product_url(url)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL must use http or https")
    if not parsed.netloc:
        raise ValueError("Invalid URL — include a domain (e.g. https://amazon.co.uk/...)")
    host = (parsed.hostname or "").lower()
    if host in ("localhost",) or host.endswith(".local"):
        raise ValueError("URL host not allowed")
    return url


_HOMEPAGE_LOCALE_SEGMENTS = frozenset({
    "en", "en-us", "en-gb", "uk", "us", "eu", "de", "fr", "es", "it", "au", "ca",
})


def is_likely_homepage_url(url: str) -> bool:
    """True when URL is a store root / locale home, not a product PDP."""
    parsed = urlparse(validate_public_http_url(url))
    path = (parsed.path or "/").rstrip("/") or "/"
    if path in ("/", ""):
        return True
    segments = [s.lower() for s in path.split("/") if s]
    if len(segments) == 1 and segments[0] in _HOMEPAGE_LOCALE_SEGMENTS:
        return True
    if len(segments) == 2 and segments[0] in _HOMEPAGE_LOCALE_SEGMENTS and segments[1] in (
        "shop", "store", "products", "catalog",
    ):
        return True
    # Single segment brand hubs: /shop, /products with no SKU
    if len(segments) == 1 and segments[0] in ("shop", "products", "store", "catalog"):
        return True
    return False


def extract_page_context(html: str, base_url: str) -> dict:
    """Pull title/description from HTML for LLM context (no JS required)."""
    if not html:
        return {}
    ctx: dict = {"page_url": base_url}
    for pat, key in (
        (r"<title[^>]*>([^<]{1,300})</title>", "title"),
        (r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', "og_title"),
        (r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']', "og_title"),
        (r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)', "og_description"),
        (r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:description["\']', "og_description"),
        (r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)', "meta_description"),
        (r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']', "meta_description"),
    ):
        m = re.search(pat, html, re.IGNORECASE | re.DOTALL)
        if m and key not in ctx:
            ctx[key] = re.sub(r"\s+", " ", m.group(1)).strip()[:500]
    h1 = re.search(r"<h1[^>]*>([^<]{1,200})</h1>", html, re.IGNORECASE)
    if h1:
        ctx["h1"] = re.sub(r"\s+", " ", h1.group(1)).strip()
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE,
    ):
        try:
            data = _json.loads(m.group(1))
        except (_json.JSONDecodeError, TypeError):
            continue

        def _walk(obj):
            if isinstance(obj, dict):
                t = obj.get("@type") or obj.get("type")
                if t == "Product" or (isinstance(t, list) and "Product" in t):
                    for k in ("name", "description", "brand"):
                        v = obj.get(k)
                        if isinstance(v, str) and k not in ctx:
                            ctx[f"jsonld_{k}"] = v[:500]
                        elif isinstance(v, dict) and v.get("name"):
                            ctx["jsonld_brand"] = str(v["name"])[:200]
                for v in obj.values():
                    if isinstance(v, (dict, list)):
                        _walk(v)
            elif isinstance(obj, list):
                for item in obj:
                    _walk(item)

        _walk(data)
    return ctx


def parse_llm_json_object(raw: str) -> dict:
    """Parse JSON object from LLM output (tolerates markdown fences)."""
    from script_generator import _strip_json_fences

    text = _strip_json_fences(raw or "")
    try:
        data = _json.loads(text)
    except (_json.JSONDecodeError, TypeError):
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("LLM did not return valid JSON") from None
        data = _json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object")
    return data


def llm_analyze_product_url(url: str, page_context: dict | None = None) -> dict:
    """Run product analysis LLM (Anthropic/OpenAI or Gemini fallback)."""
    ctx = page_context or {}
    ctx_block = _json.dumps(ctx, ensure_ascii=False)[:4000] if ctx else "{}"
    user_prompt = f"""Analyze this product page for a short-form UGC video ad.

Product URL: {url}

Scraped page context (may be partial):
{ctx_block}

Return valid JSON only with these keys:
- product_name (string)
- product_description (string, 1-2 sentences)
- target_audience (string)
- key_benefits (array of 3 strings)
- pain_points (array of 3 strings)
- hooks (array of 5 objects, each with: type, hook_text, full_script)
- suggested_cta (string)
- suggested_platforms (array of strings)
- competitor_angles (array of 3 strings)

HOOKS / full_script (mandatory — follow SKILL dialogue rules in system message):
- hook_text: first line only, 5-8 words, pattern interrupt, direct to viewer (Okay so / Wait / Look + you/babe/bro/y'all)
- full_script: complete 12-18 second spoken UGC script: hook line + 2-3 body lines + clipped CTA (5-10 words). Mix long comma-spliced lines with 2-3 word punches. Contractions and required casual hedges. NOT ad copy, NOT "Introducing", NOT "experience", NOT "revolutionary/game-changing/innovative". Spell out numbers. CTA is confident, never a question.
- suggested_cta: same voice as full_script closers (e.g. "link in bio" style) — not corporate marketing CTA

If the URL is a homepage or category page with no single product, set product_name to the brand
and infer a flagship product category — but prefer specifics from page context when present."""

    from seedance_skill_loader import hooks_analysis_system_prompt

    system = hooks_analysis_system_prompt()

    from script_generator import ANTHROPIC_API_KEY, OPENAI_API_KEY, call_llm, llm_available

    if llm_available():
        raw = call_llm(
            [{"role": "system", "content": system}, {"role": "user", "content": user_prompt}],
            json_mode=True,
            temperature=0.6,
            max_tokens=2500,
        )
        return parse_llm_json_object(raw)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=gemini_key)
        model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
        response = client.models.generate_content(
            model=model,
            contents=f"{system}\n\n{user_prompt}",
            config=types.GenerateContentConfig(
                temperature=0.6,
                response_mime_type="application/json",
            ),
        )
        return parse_llm_json_object(response.text or "")

    raise RuntimeError(
        "No LLM configured — set ANTHROPIC_API_KEY, OPENAI_API_KEY, or GEMINI_API_KEY on the server."
    )


def llm_analyze_company_website(
    url: str,
    page_context: dict | None = None,
    user_hints: dict | None = None,
) -> dict:
    """Build company knowledge-base JSON from a homepage / marketing site."""
    ctx = page_context or {}
    hints = user_hints or {}
    ctx_block = _json.dumps(ctx, ensure_ascii=False)[:4000] if ctx else "{}"
    hints_block = _json.dumps(hints, ensure_ascii=False)[:1000] if hints else "{}"
    user_prompt = f"""Analyze this company website and build a knowledge base for UGC ad creation.

Company URL: {url}

Scraped page context (may be partial):
{ctx_block}

User-provided hints (may be empty):
{hints_block}

Return valid JSON only with these keys:
- company_name (string)
- tagline (string, short)
- industry (string)
- product_summary (string, 2-3 sentences on what they sell)
- flagship_products (array of up to 5 strings)
- target_audience (string)
- pain_points (array of 3-5 strings)
- key_benefits (array of 3-5 strings)
- tone_of_voice (string, e.g. "friendly and direct")
- voice_traits (string, comma-separated adjectives)
- do_say (string, phrases/claims to emphasize)
- dont_say (string, phrases/claims to avoid)
- competitor_hints (array of up to 3 strings)
- suggested_hooks (array of 5 short UGC hook strings)

Use user hints when provided; otherwise infer from page context. Be specific, not generic."""

    system = (
        "You are an expert brand strategist and performance marketer. "
        "Return ONLY valid JSON. No markdown fences."
    )

    from script_generator import call_llm, llm_available

    if llm_available():
        raw = call_llm(
            [{"role": "system", "content": system}, {"role": "user", "content": user_prompt}],
            json_mode=True,
            temperature=0.5,
            max_tokens=3000,
        )
        return parse_llm_json_object(raw)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=gemini_key)
        model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
        response = client.models.generate_content(
            model=model,
            contents=f"{system}\n\n{user_prompt}",
            config=types.GenerateContentConfig(
                temperature=0.5,
                response_mime_type="application/json",
            ),
        )
        return parse_llm_json_object(response.text or "")

    raise RuntimeError(
        "No LLM configured — set ANTHROPIC_API_KEY, OPENAI_API_KEY, or GEMINI_API_KEY on the server."
    )


def url_host_is_private(hostname: str) -> bool:
    """Return True when hostname resolves to a private/reserved address (SSRF guard)."""
    import ipaddress
    import socket

    if not hostname:
        return True
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            return True
    return False


def _curl_cffi_available() -> bool:
    try:
        from meta_ad_library_scraper import CURL_CFFI_AVAILABLE

        return bool(CURL_CFFI_AVAILABLE)
    except Exception:
        try:
            import curl_cffi  # noqa: F401

            return True
        except ImportError:
            return False


def _resolve_proxy_url() -> str:
    for key in ("URL_TO_AD_PROXY", "SCRAPER_HTTP_PROXY", "META_AD_LIBRARY_PROXY"):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            try:
                from meta_ad_library_scraper import _normalize_proxy_url

                return _normalize_proxy_url(raw)
            except Exception:
                return raw
    return ""


def _browser_headers(referer: str = "") -> dict[str, str]:
    h = {
        "User-Agent": CHROME_UA,
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,image/apng,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }
    if referer:
        h["Referer"] = referer
    return h


@dataclass
class FetchResult:
    html: str
    final_url: str
    error: str | None
    method: str


def page_html_is_bot_wall(html: str) -> bool:
    sample = (html or "")[:12_000].lower()
    return any(tok in sample for tok in _BOT_WALL_TOKENS)


def _fetch_curl_cffi(page_url: str, *, proxy: str = "") -> FetchResult:
    import requests as _req

    headers = _browser_headers()
    kwargs: dict = {
        "headers": headers,
        "timeout": FETCH_TIMEOUT,
        "impersonate": "chrome131",
        "allow_redirects": True,
    }
    if proxy:
        kwargs["proxies"] = {"http": proxy, "https": proxy}

    if _curl_cffi_available():
        try:
            from curl_cffi import requests as curl_requests

            resp = curl_requests.get(page_url, **kwargs)
            if resp.status_code in (401, 403, 429):
                return FetchResult("", resp.url or page_url, "bot_protection", "curl_cffi")
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if resp.status_code == 200 and (
                "html" in ctype or "<html" in (resp.text or "")[:500].lower()
            ):
                html = (resp.text or "")[:2_000_000]
                err = "bot_protection" if page_html_is_bot_wall(html) else None
                return FetchResult(html, resp.url or page_url, err, "curl_cffi")
        except Exception:
            logger.debug("url-to-ad curl_cffi fetch failed", exc_info=True)

    try:
        req_kwargs: dict = {
            "headers": headers,
            "timeout": FETCH_TIMEOUT,
            "allow_redirects": True,
        }
        if proxy:
            req_kwargs["proxies"] = {"http": proxy, "https": proxy}
        resp = _req.get(page_url, **req_kwargs)
        if resp.status_code in (401, 403, 429):
            return FetchResult("", resp.url or page_url, "bot_protection", "requests")
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "html" not in ctype and "<html" not in (resp.text or "")[:500].lower():
            return FetchResult("", page_url, "Not an HTML page", "requests")
        html = (resp.text or "")[:2_000_000]
        err = "bot_protection" if page_html_is_bot_wall(html) else None
        return FetchResult(html, resp.url or page_url, err, "requests")
    except _req.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        if code in (401, 403, 429):
            return FetchResult("", page_url, "bot_protection", "requests")
        return FetchResult("", page_url, str(exc)[:200], "requests")
    except Exception as exc:
        return FetchResult("", page_url, str(exc)[:200], "requests")


def _playwright_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401

        return True
    except ImportError:
        return False


def _fetch_playwright(page_url: str, *, proxy: str = "", stealth: bool = True) -> FetchResult | None:
    if not _playwright_available():
        return None
    method = "playwright_proxy" if proxy else "playwright"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None

    launch_kwargs: dict = {"headless": True}
    if proxy:
        launch_kwargs["proxy"] = {"server": proxy}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            context_kwargs: dict = {
                "user_agent": CHROME_UA,
                "viewport": {"width": 1366, "height": 900},
                "locale": "en-US",
                "timezone_id": "America/New_York",
                "extra_http_headers": {
                    "Accept-Language": "en-US,en;q=0.9",
                    "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                    "Sec-Ch-Ua-Mobile": "?0",
                    "Sec-Ch-Ua-Platform": '"Windows"',
                },
            }
            if stealth:
                context_kwargs["java_script_enabled"] = True
            context = browser.new_context(**context_kwargs)
            if stealth:
                context.add_init_script(
                    """
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
                    window.chrome = { runtime: {} };
                    """
                )
            page = context.new_page()
            page.goto(page_url, wait_until="domcontentloaded", timeout=55_000)
            for _ in range(25):
                try:
                    title = (page.title() or "").lower()
                except Exception:
                    page.wait_for_timeout(1500)
                    continue
                if "just a moment" not in title and "checking your browser" not in title:
                    break
                page.wait_for_timeout(2000)
            try:
                page.wait_for_load_state("networkidle", timeout=30_000)
            except Exception:
                page.wait_for_timeout(4000)
            html = page.content()[:2_000_000]
            final_url = page.url or page_url
            context.close()
            browser.close()
        if page_html_is_bot_wall(html) or len(html) < 3000:
            return FetchResult(html, final_url, "bot_protection", method)
        return FetchResult(html, final_url, None, method)
    except Exception:
        logger.debug("url-to-ad playwright fetch failed (%s)", method, exc_info=True)
        return None


FetchMiddleware = Callable[[str], FetchResult | None]


def _run_fetch_chain(page_url: str, chain: list[FetchMiddleware]) -> tuple[FetchResult, list[str]]:
    last = FetchResult("", page_url, "fetch_failed", "none")
    attempted: list[str] = []
    for middleware in chain:
        result = middleware(page_url)
        if result is None:
            continue
        attempted.append(result.method)
        last = result
        if result.html and not result.error:
            return result, attempted
    return last, attempted


def fetch_page_html(page_url: str) -> tuple[FetchResult, list[str]]:
    """Middleware chain: curl_cffi → Playwright stealth → Playwright + proxy."""
    proxy = _resolve_proxy_url()

    def _curl(page: str) -> FetchResult:
        return _fetch_curl_cffi(page)

    def _pw(page: str) -> FetchResult | None:
        return _fetch_playwright(page, stealth=True)

    def _pw_proxy(page: str) -> FetchResult | None:
        if not proxy:
            return None
        return _fetch_playwright(page, proxy=proxy, stealth=True)

    chain: list[FetchMiddleware] = [_curl, _pw]
    if proxy:
        chain.append(_pw_proxy)
    return _run_fetch_chain(page_url, chain)


def _bot_protection_user_note(
    *, playwright_attempted: bool, proxy_configured: bool, playwright_installed: bool
) -> str:
    parts = [
        "This brand site blocked automatic product image scraping (bot protection). "
        "LLM analysis still works from the URL."
    ]
    if playwright_attempted:
        if proxy_configured:
            parts.append(
                " Playwright with residential proxy was tried but no hero image was found."
            )
        else:
            parts.append(
                " JavaScript rendering was tried but the server could not retrieve images."
            )
    elif not playwright_installed:
        parts.append(
            " Playwright is not installed on this server — add playwright to requirements "
            "and `playwright install chromium` in the Railway build."
        )
    else:
        parts.append(
            " Automatic rendering did not bypass the block."
        )
    if not proxy_configured:
        parts.append(
            " Set URL_TO_AD_PROXY (or META_AD_LIBRARY_PROXY) to a residential HTTP proxy on Railway."
        )
    parts.append(
        " Paste a direct product image URL below (right-click the can/bottle on the brand site → Copy image address)."
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Image URL normalization + candidate extraction
# ---------------------------------------------------------------------------

_OPTIMIZER_PATH_MARKERS = (
    "/_next/image",
    "/_ipx/",
    "/cdn-cgi/image/",
    "/_vercel/image",
)

_MERCHANT_INTERNAL_API_MARKERS = (
    "/api/library/images/",
    "/api/library/",
    "/api/assets/",
    "/api/media/",
    "/api/images/",
    "/api/files/",
)

_DIRECT_CDN_HOST_MARKERS = (
    "cdn.sanity.io",
    "cdn.shopify.com",
    "shopifycdn",
    "cloudfront.net",
    "imgix.net",
    "ctfassets.net",
    "cloudinary.com",
    "res.cloudinary.com",
    "images.unsplash.com",
    "akamaized.net",
    "fastly.net",
)


class UrlToAdImageFetchError(Exception):
    """Raised when an external product image cannot be downloaded."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        upstream_status: int | None = None,
    ):
        self.message = message
        self.status_code = status_code
        self.upstream_status = upstream_status
        super().__init__(message)


def is_merchant_internal_api_url(url: str) -> bool:
    """True for merchant CMS/API asset URLs that rate-limit server-side fetches."""
    parsed = urlparse(url or "")
    path = (parsed.path or "").lower()
    if not path.startswith("/api/"):
        return False
    if any(marker in path for marker in _MERCHANT_INTERNAL_API_MARKERS):
        return True
    # Generic authenticated file endpoints: /api/.../file
    if path.endswith("/file") or path.endswith("/download"):
        return True
    return False


def is_direct_cdn_image_url(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    if any(marker in host for marker in _DIRECT_CDN_HOST_MARKERS):
        return True
    path = (urlparse(url or "").path or "").lower()
    return any(
        ext in path
        for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
    ) and not is_merchant_internal_api_url(url)


def decode_html_entities_in_url(url: str) -> str:
    """Fix scraped URLs where query separators were HTML-escaped (&amp; → &)."""
    return _html.unescape((url or "").strip())


def unwrap_optimizer_image_url(url: str, *, _depth: int = 0) -> str:
    """Extract the underlying CDN URL from Next.js / Nuxt / Cloudflare optimizers."""
    if _depth > 4:
        return url
    parsed = urlparse(url)
    path_lower = (parsed.path or "").lower()
    if not any(marker in path_lower for marker in _OPTIMIZER_PATH_MARKERS):
        return url
    qs = parse_qs(parsed.query, keep_blank_values=False)
    for key in ("url", "src", "href", "image"):
        vals = qs.get(key)
        if vals and vals[0]:
            inner = decode_html_entities_in_url(unquote(vals[0]))
            if inner:
                return unwrap_optimizer_image_url(inner, _depth=_depth + 1)
    return url


def normalize_scraped_image_url(raw: str, base_url: str) -> str | None:
    """Decode entities, absolutize, and unwrap optimizer proxies to a direct image URL."""
    raw = decode_html_entities_in_url(raw)
    if not raw or raw.startswith("data:"):
        return None
    if raw.startswith("//"):
        parsed_base = urlparse(base_url)
        raw = f"{parsed_base.scheme}:{raw}"
    if not raw.startswith("http"):
        raw = urljoin(base_url, raw)
    raw = unwrap_optimizer_image_url(raw)
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    if is_merchant_internal_api_url(raw):
        return None
    return raw


def is_optimizer_proxy_url(url: str) -> bool:
    path_lower = urlparse(url or "").path.lower()
    return any(marker in path_lower for marker in _OPTIMIZER_PATH_MARKERS)


def _absolutize(base_url: str, raw: str) -> str | None:
    return normalize_scraped_image_url(raw, base_url)


def _parse_srcset(value: str) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for chunk in (value or "").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        tokens = chunk.split()
        if not tokens:
            continue
        url = tokens[0]
        score = 0
        if len(tokens) > 1:
            desc = tokens[-1].strip().lower()
            if desc.endswith("w"):
                try:
                    score = int(desc[:-1])
                except ValueError:
                    score = 0
            elif desc.endswith("x"):
                try:
                    score = int(float(desc[:-1]) * 1000)
                except ValueError:
                    score = 0
        out.append((url, score))
    out.sort(key=lambda x: x[1])
    return out


def _tag_attr(tag: str, *names: str) -> str:
    for name in names:
        m = re.search(rf'\b{name}=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def _tag_dim(tag: str, attr: str) -> int:
    m = re.search(rf'\b{attr}=["\']?(\d+)', tag, re.IGNORECASE)
    if not m:
        return 0
    try:
        return int(m.group(1))
    except ValueError:
        return 0


def _candidate(
    base_url: str,
    raw_url: str,
    *,
    source: str,
    alt: str = "",
    width: int = 0,
    height: int = 0,
    srcset_w: int = 0,
    tag_hint: str = "",
    is_jsonld_product: bool = False,
    jsonld_field: str = "",
) -> dict | None:
    u = _absolutize(base_url, raw_url)
    if not u:
        return None
    return {
        "url": u,
        "source": source,
        "alt": alt,
        "width": width,
        "height": height,
        "srcset_w": srcset_w,
        "tag_hint": tag_hint,
        "is_jsonld_product": is_jsonld_product,
        "jsonld_field": jsonld_field,
    }


def _collect_meta_candidates(html: str, base_url: str) -> list[dict]:
    found: list[dict] = []
    patterns = [
        (r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)', "og"),
        (r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image(?::secure_url)?["\']', "og"),
        (r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)', "twitter"),
        (r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image(?::src)?["\']', "twitter"),
        (r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)', "link"),
    ]
    for pat, source in patterns:
        for m in re.finditer(pat, html, re.IGNORECASE):
            c = _candidate(base_url, m.group(1), source=source)
            if c:
                found.append(c)
    return found


def _collect_jsonld_candidates(html: str, base_url: str) -> list[dict]:
    found: list[dict] = []

    def _types_match(t, names: tuple[str, ...]) -> bool:
        if isinstance(t, str):
            return t in names
        if isinstance(t, list):
            return any(x in names for x in t)
        return False

    def _add_image(val, *, is_product: bool, field: str) -> None:
        if isinstance(val, str):
            c = _candidate(
                base_url,
                val,
                source="jsonld",
                is_jsonld_product=is_product,
                jsonld_field=field,
            )
            if c:
                found.append(c)
        elif isinstance(val, list):
            for item in val:
                _add_image(item, is_product=is_product, field=field)
        elif isinstance(val, dict):
            c = _candidate(
                base_url,
                val.get("url") or val.get("@id") or "",
                source="jsonld",
                is_jsonld_product=is_product,
                jsonld_field=field,
            )
            if c:
                found.append(c)

    def _walk(obj, in_product: bool = False) -> None:
        if isinstance(obj, dict):
            t = obj.get("@type") or obj.get("type")
            is_product = in_product or _types_match(t, ("Product",))
            for key in ("image", "logo", "thumbnailUrl", "contentUrl"):
                if key not in obj:
                    continue
                is_prod_img = is_product and key == "image"
                _add_image(obj[key], is_product=is_prod_img, field=key)
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    _walk(v, in_product=is_product)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item, in_product=in_product)

    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE,
    ):
        try:
            data = _json.loads(m.group(1))
        except (_json.JSONDecodeError, TypeError):
            continue
        _walk(data)
    return found


def _collect_img_candidates(html: str, base_url: str) -> list[dict]:
    found: list[dict] = []
    lazy_attrs = ("data-src", "data-lazy-src", "data-original", "data-lazy")

    def _add_from_tag(tag: str, raw_url: str, srcset_w: int = 0) -> None:
        c = _candidate(
            base_url,
            raw_url,
            source="img",
            alt=_tag_attr(tag, "alt"),
            width=_tag_dim(tag, "width"),
            height=_tag_dim(tag, "height"),
            srcset_w=srcset_w,
            tag_hint=tag[:500],
        )
        if c:
            found.append(c)

    for m in re.finditer(r"<img\b[^>]*>", html, re.IGNORECASE):
        tag = m.group(0)
        urls: list[tuple[str, int]] = []
        src = _tag_attr(tag, "src")
        if src and not src.startswith("data:"):
            urls.append((src, 0))
        for attr in lazy_attrs:
            lazy = _tag_attr(tag, attr)
            if lazy and not lazy.startswith("data:"):
                urls.append((lazy, 0))
        for attr in ("srcset", "data-srcset"):
            srcset = _tag_attr(tag, attr)
            if srcset:
                parsed = _parse_srcset(srcset)
                if parsed:
                    urls.append(parsed[-1])
        if not urls:
            continue
        best_url, best_w = max(urls, key=lambda x: x[1])
        _add_from_tag(tag, best_url, srcset_w=best_w)

    for m in re.finditer(r"<source\b[^>]*>", html, re.IGNORECASE):
        tag = m.group(0)
        for attr in ("srcset", "data-srcset"):
            srcset = _tag_attr(tag, attr)
            if not srcset:
                continue
            parsed = _parse_srcset(srcset)
            if parsed:
                best_url, best_w = parsed[-1]
                _add_from_tag(tag, best_url, srcset_w=best_w)
    return found


def collect_image_candidates(html: str, base_url: str, product_name: str = "") -> list[dict]:
    all_c: list[dict] = []
    all_c.extend(_collect_meta_candidates(html, base_url))
    all_c.extend(_collect_jsonld_candidates(html, base_url))
    all_c.extend(_collect_img_candidates(html, base_url))
    by_url: dict[str, dict] = {}
    for c in all_c:
        u = c["url"]
        score = score_image_candidate(c, base_url, product_name)
        prev = by_url.get(u)
        if prev is None or score > prev.get("_score", -999):
            c = dict(c)
            c["_score"] = score
            by_url[u] = c
    return list(by_url.values())


def score_image_candidate(candidate: dict, page_url: str, product_name: str = "") -> int:
    score = 0
    url_lower = candidate["url"].lower()
    source = candidate.get("source") or ""

    if candidate.get("is_jsonld_product"):
        score += 85
    elif source == "jsonld":
        field = (candidate.get("jsonld_field") or "").lower()
        if field == "image":
            score += 50
        elif field == "logo":
            score -= 65

    if is_merchant_internal_api_url(candidate["url"]):
        score -= 250
    elif is_optimizer_proxy_url(url_lower):
        score -= 95
    elif source in ("og", "twitter", "link"):
        if any(
            tok in url_lower
            for tok in (
                "cdn.sanity.io",
                "cdn.shopify.com",
                "shopifycdn",
                "cloudfront.net",
                "imgix.net",
                "ctfassets.net",
            )
        ):
            score += 55
        else:
            score += 35
    elif source == "img":
        score += 10

    path_parts = [
        p
        for p in urlparse(page_url).path.split("/")
        if p and len(p) > 2 and p not in ("en-us", "en", "products", "product")
    ]
    for part in path_parts[-3:]:
        slug = part.lower().replace("_", "-")
        if slug in url_lower or slug.replace("-", "") in url_lower.replace("-", ""):
            score += 55

    good_tokens = (
        "product",
        "hero",
        "gallery",
        "packshot",
        "pack-shot",
        "main-image",
        "featured",
        "pdp",
        "/mnst/",
        "energy-drink",
        "monsterenergy",
    )
    if any(tok in url_lower for tok in good_tokens):
        score += 35

    bad_tokens = (
        "logo",
        "icon",
        "sprite",
        "favicon",
        "avatar",
        "social",
        "1x1",
        "pixel",
        "badge",
        "arrow",
        "placeholder",
        "/img/home/",
        "/img/global/",
        "share",
    )
    if any(tok in url_lower for tok in bad_tokens):
        score -= 75

    alt = (candidate.get("alt") or "").lower()
    if alt:
        if any(b in alt for b in ("logo", "icon", "menu")):
            score -= 50
        elif product_name:
            words = [w for w in re.split(r"\W+", product_name.lower()) if len(w) > 3]
            if words and any(w in alt for w in words):
                score += 40

    max_dim = max(
        candidate.get("width") or 0,
        candidate.get("height") or 0,
        candidate.get("srcset_w") or 0,
    )
    if max_dim >= 600:
        score += 50
    elif max_dim >= 300:
        score += 28
    elif 0 < max_dim < 120:
        score -= 35

    ctx = (candidate.get("tag_hint") or "").lower()
    if any(k in ctx for k in ("product", "hero", "gallery", "pdp", "main", "featured")):
        score += 45
    if any(k in ctx for k in ("logo", "nav", "footer", "icon", "menu")):
        score -= 55

    return score


def fetch_image_bytes(image_url: str, source_page: str = "") -> tuple[bytes, str]:
    """Download image bytes from a public URL. Raises UrlToAdImageFetchError on HTTP failures."""
    import time

    import requests as _req

    headers = {
        "User-Agent": CHROME_UA,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    if source_page:
        headers["Referer"] = source_page

    backoffs = (0.0, 1.5)
    last_upstream: int | None = None
    for attempt, delay in enumerate(backoffs):
        if delay:
            time.sleep(delay)
        try:
            resp = _req.get(
                image_url,
                headers=headers,
                timeout=FETCH_TIMEOUT,
                stream=True,
                allow_redirects=True,
            )
        except _req.RequestException as exc:
            if attempt < len(backoffs) - 1:
                continue
            raise UrlToAdImageFetchError(
                f"Could not reach image host: {exc}",
                status_code=502,
            ) from exc

        last_upstream = resp.status_code
        if resp.status_code == 429:
            if attempt < len(backoffs) - 1:
                continue
            raise UrlToAdImageFetchError(
                "Image host rate-limited this server — paste a direct CDN image URL "
                "(right-click the product on the brand site → Copy image address).",
                status_code=429,
                upstream_status=429,
            )
        if resp.status_code == 403:
            raise UrlToAdImageFetchError(
                "Image host blocked this server — paste a direct CDN image URL.",
                status_code=502,
                upstream_status=403,
            )
        if resp.status_code == 404:
            raise UrlToAdImageFetchError(
                "Image URL not found (404).",
                status_code=502,
                upstream_status=404,
            )
        try:
            resp.raise_for_status()
        except _req.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else last_upstream or 502
            raise UrlToAdImageFetchError(
                f"Image download failed (HTTP {code}).",
                status_code=502,
                upstream_status=code,
            ) from exc

        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_IMAGE_BYTES:
                raise ValueError("Image exceeds maximum size (10 MB)")
            chunks.append(chunk)
        raw = b"".join(chunks)
        if len(raw) < 500:
            raise ValueError("Downloaded image too small")
        return raw, ctype

    raise UrlToAdImageFetchError(
        "Image download failed after retries.",
        status_code=502,
        upstream_status=last_upstream,
    )


def resolve_import_image_url(
    image_url: str,
    source_page: str = "",
    *,
    product_name: str = "",
) -> str:
    """Normalize import URL; resolve merchant CMS endpoints to CDN when possible."""
    base = source_page or image_url
    normalized = normalize_scraped_image_url(image_url, base)
    if normalized and not is_merchant_internal_api_url(normalized):
        return normalized

    raw = decode_html_entities_in_url(image_url)
    if raw.startswith("//"):
        parsed_base = urlparse(base)
        raw = f"{parsed_base.scheme}:{raw}"
    if not raw.startswith("http"):
        raw = urljoin(base, raw)
    raw = unwrap_optimizer_image_url(raw)
    if raw and not is_merchant_internal_api_url(raw):
        return raw

    if source_page:
        scrape = scrape_product_images(source_page, product_name=product_name)
        resolved = scrape.get("product_image_url")
        if resolved and not is_merchant_internal_api_url(resolved):
            return resolved
        for candidate in scrape.get("product_images") or []:
            if candidate and not is_merchant_internal_api_url(candidate):
                return candidate

    raise ValueError(
        "This image URL is a protected CMS endpoint, not a direct image link. "
        "Paste a CDN URL instead (right-click the product on the brand site → Copy image address)."
    )


def pick_best_product_image(
    candidates: list[dict],
    page_url: str,
    product_name: str = "",
) -> tuple[str | None, list[str]]:
    if not candidates:
        return None, []
    scored: list[tuple[int, str]] = []
    for c in candidates:
        s = score_image_candidate(c, page_url, product_name)
        scored.append((s, c["url"]))
    scored.sort(key=lambda x: x[0], reverse=True)
    ranked = [u for _, u in scored]
    best_score = scored[0][0]
    if best_score < MIN_PRODUCT_IMAGE_SCORE:
        return None, ranked[:12]
    return ranked[0], ranked[:12]


def scrape_product_images(page_url: str, product_name: str = "") -> dict:
    """Fetch product page HTML and extract ranked product image URLs."""
    page_url = validate_public_http_url(page_url)
    host = urlparse(page_url).hostname or ""
    if url_host_is_private(host):
        return {"product_image_url": None, "product_images": [], "scrape_error": "URL host not allowed"}

    fetch, attempted = fetch_page_html(page_url)
    html, final_url, fetch_err, scrape_method = (
        fetch.html,
        fetch.final_url,
        fetch.error,
        fetch.method,
    )

    candidates = collect_image_candidates(html, final_url, product_name) if html else []
    best, ranked = pick_best_product_image(candidates, final_url, product_name)

    playwright_attempted = any(m in ("playwright", "playwright_proxy") for m in attempted)
    proxy_configured = bool(_resolve_proxy_url())

    scrape_error = None
    if not best:
        if fetch_err == "bot_protection":
            scrape_error = "bot_protection"
        elif not html and fetch_err:
            scrape_error = fetch_err
        elif not candidates:
            scrape_error = "No product images found on page"
        elif fetch_err:
            scrape_error = fetch_err
        else:
            scrape_error = "No confident product hero image"

    def _norm_list(urls: list[str]) -> list[str]:
        seen: set[str] = set()
        out_urls: list[str] = []
        for u in urls:
            nu = normalize_scraped_image_url(u, final_url)
            if not nu or is_merchant_internal_api_url(nu):
                continue
            if nu not in seen:
                seen.add(nu)
                out_urls.append(nu)
        return out_urls

    best_norm = normalize_scraped_image_url(best, final_url) if best else None
    ranked_norm = _norm_list(ranked) if ranked else _norm_list(
        [c["url"] for c in candidates[:12]]
    )

    out: dict = {
        "product_image_url": best_norm,
        "product_images": ranked_norm,
    }
    if scrape_error:
        out["scrape_error"] = scrape_error
    if scrape_method and scrape_method != "none":
        out["scrape_method"] = scrape_method
    if scrape_error == "bot_protection":
        out["image_scrape_note"] = _bot_protection_user_note(
            playwright_attempted=playwright_attempted,
            proxy_configured=proxy_configured,
            playwright_installed=_playwright_available(),
        )
    return out


def merge_image_scrape(analysis: dict, page_url: str) -> dict:
    scrape = scrape_product_images(page_url, product_name=(analysis.get("product_name") or ""))
    out = dict(analysis)
    if scrape.get("product_image_url"):
        out["product_image_url"] = scrape["product_image_url"]
    if scrape.get("product_images"):
        out["product_images"] = scrape["product_images"]
    if scrape.get("scrape_method"):
        out["image_scrape_method"] = scrape["scrape_method"]
    note = scrape.get("image_scrape_note") or scrape.get("scrape_error")
    if note:
        out["image_scrape_note"] = note
    return out
