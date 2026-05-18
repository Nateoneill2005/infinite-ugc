"""Create all hood characters for 3 series: Family Guy, South Park, Simpsons.

Generates reference images via Flux and assigns ElevenLabs shared voices.
"""
import sys, os, time, json, requests
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

API = "http://127.0.0.1:5055"

# Also need to add shared voices to our ElevenLabs account first
EL_KEY = os.environ["ELEVENLABS_API_KEY"]
EL_BASE = "https://api.elevenlabs.io/v1"

def add_shared_voice(voice_id: str, name: str) -> str:
    """Add a shared voice to our library. Returns the new voice_id."""
    r = requests.post(
        f"{EL_BASE}/voices/add/{voice_id}",
        headers={"xi-api-key": EL_KEY},
        json={"new_name": name},
    )
    if r.status_code == 200:
        return r.json().get("voice_id", voice_id)
    # If already added or error, try to use as-is
    print(f"  voice add {name}: {r.status_code} {r.text[:100]}")
    return voice_id

CHARACTERS = [
    # --- Hood Family Guy ---
    {
        "name": "Hood Peter",
        "series": "hood_family_guy",
        "voice_shared_id": "dEKbODj1fSHsx7xQNNLa",
        "voice_name": "Hood Peter",
        "image_prompt": (
            "3D Pixar style cartoon character, Peter Griffin from Family Guy "
            "reimagined as a hood character, big round white guy with glasses, "
            "wearing a gold chain, fitted cap backwards, baggy jeans, white tank top, "
            "standing in front of a trap house, urban neighborhood, dramatic lighting, "
            "full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Stewie",
        "series": "hood_family_guy",
        "voice_shared_id": "IvUJKFyjVb5hItY9dJAT",
        "voice_name": "Hood Stewie",
        "image_prompt": (
            "3D Pixar style cartoon character, baby Stewie Griffin from Family Guy "
            "reimagined as a hood baby, football shaped head, wearing tiny gold chain, "
            "miniature durags, holding a sippy cup like a chalice, menacing baby expression, "
            "urban playground background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Quagmire",
        "series": "hood_family_guy",
        "voice_shared_id": "acHf5gp7AGOY30tJjvD4",
        "voice_name": "Hood Quagmire",
        "image_prompt": (
            "3D Pixar style cartoon character, Glenn Quagmire from Family Guy "
            "reimagined as a hood character, big chin, wearing flashy designer clothes, "
            "gold teeth, multiple chains, leaning on a lowrider car, "
            "club district background at night, neon lights, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Cleveland",
        "series": "hood_family_guy",
        "voice_shared_id": "dhwafD61uVd8h85wAZSE",
        "voice_name": "Hood Cleveland",
        "image_prompt": (
            "3D Pixar style cartoon character, Cleveland Brown from Family Guy "
            "reimagined as a hood character, heavyset Black man with mustache, "
            "wearing a fresh tracksuit, gold watch, fresh sneakers, "
            "barbershop background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    # --- Hood South Park ---
    {
        "name": "Hood Cartman",
        "series": "hood_south_park",
        "voice_shared_id": "Dey7SsJGQxe5rLi7TlDb",
        "voice_name": "Hood Cartman",
        "image_prompt": (
            "3D Pixar style cartoon character, Eric Cartman from South Park "
            "reimagined as a hood kid, chubby kid wearing oversized hoodie, "
            "gold chain, fitted cap, holding a bag of chips, "
            "scheming expression, urban school yard background, graffiti walls, "
            "full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Kenny",
        "series": "hood_south_park",
        "voice_shared_id": "gT0tFc4jx7JrX5Ca5k0a",
        "voice_name": "Hood Kenny",
        "image_prompt": (
            "3D Pixar style cartoon character, Kenny McCormick from South Park "
            "reimagined as a hood kid, wearing orange hoodie pulled tight over face, "
            "only eyes visible, baggy pants, holding a skateboard, "
            "alley background with dumpsters, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Kyle",
        "series": "hood_south_park",
        "voice_shared_id": "gT0tFc4jx7JrX5Ca5k0a",
        "voice_name": "Hood Kyle",
        "image_prompt": (
            "3D Pixar style cartoon character, Kyle Broflovski from South Park "
            "reimagined as a hood kid, red curly hair peeking from fitted cap, "
            "wearing a green bomber jacket, fresh jordans, "
            "corner store background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Stan",
        "series": "hood_south_park",
        "voice_shared_id": "gT0tFc4jx7JrX5Ca5k0a",
        "voice_name": "Hood Stan",
        "image_prompt": (
            "3D Pixar style cartoon character, Stan Marsh from South Park "
            "reimagined as a hood kid, wearing blue beanie, oversized jersey, "
            "gold stud earrings, leaning against a boombox, "
            "basketball court background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    # --- Hood Simpsons ---
    {
        "name": "Hood Homer",
        "series": "hood_simpsons",
        "voice_shared_id": "xwVJ1SoRe0v1T88zEwBN",
        "voice_name": "Hood Homer",
        "image_prompt": (
            "3D Pixar style cartoon character, Homer Simpson reimagined as a "
            "hood character, yellow skin, bald with stubble, wearing a white wifebeater, "
            "gold chain with donut pendant, holding a 40oz bottle, "
            "couch in front yard background, urban neighborhood, "
            "full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Bart",
        "series": "hood_simpsons",
        "voice_shared_id": "dmj1miGv9eZmDLYgtnUF",
        "voice_name": "Hood Bart",
        "image_prompt": (
            "3D Pixar style cartoon character, Bart Simpson reimagined as a "
            "hood kid, yellow skin, spiky hair, wearing oversized basketball jersey, "
            "fitted cap sideways, spray paint can in hand, "
            "skateboard under arm, graffiti wall background, "
            "full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Marge",
        "series": "hood_simpsons",
        "voice_shared_id": "YZHSTqsq1isdXNsFLzBw",
        "voice_name": "Hood Marge",
        "image_prompt": (
            "3D Pixar style cartoon character, Marge Simpson reimagined as a "
            "hood character, yellow skin, tall blue hair styled in braids, "
            "wearing hoop earrings, acrylic nails, designer purse, "
            "hair salon background, dramatic lighting, "
            "full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Lisa",
        "series": "hood_simpsons",
        "voice_shared_id": "dmj1miGv9eZmDLYgtnUF",
        "voice_name": "Hood Lisa",
        "image_prompt": (
            "3D Pixar style cartoon character, Lisa Simpson reimagined as a "
            "hood character, yellow skin, star-shaped hair, "
            "wearing a hoodie with headphones around neck, holding books and a saxophone, "
            "library turned recording studio background, dramatic lighting, "
            "full body portrait, 9:16 vertical"
        ),
    },
    # --- Hood Family Guy (EXPANDED) ---
    {
        "name": "Hood Lois",
        "series": "hood_family_guy",
        "voice_shared_id": "YZHSTqsq1isdXNsFLzBw",
        "voice_name": "Hood Lois",
        "image_prompt": (
            "3D Pixar style cartoon character, Lois Griffin from Family Guy "
            "reimagined as a hood character, slim redhead woman with big hoop earrings, "
            "long acrylic nails, wearing a crop top and high-waisted jeans, designer bag, "
            "hair salon background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Meg",
        "series": "hood_family_guy",
        "voice_shared_id": "dmj1miGv9eZmDLYgtnUF",
        "voice_name": "Hood Meg",
        "image_prompt": (
            "3D Pixar style cartoon character, Meg Griffin from Family Guy "
            "reimagined as a hood character, awkward teenage girl with beanie hat, "
            "wearing oversized hoodie, looking dejected but trying to be cool, "
            "holding phone, school hallway background with lockers, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Chris",
        "series": "hood_family_guy",
        "voice_shared_id": "gT0tFc4jx7JrX5Ca5k0a",
        "voice_name": "Hood Chris",
        "image_prompt": (
            "3D Pixar style cartoon character, Chris Griffin from Family Guy "
            "reimagined as a hood character, chubby blonde teenage boy, "
            "wearing XXXL jersey, backwards snapback, headphones around neck, "
            "holding a gaming controller, messy bedroom background with posters, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Brian",
        "series": "hood_family_guy",
        "voice_shared_id": "v1Oa3bMmaLK6LwTzVkOy",
        "voice_name": "Hood Brian",
        "image_prompt": (
            "3D Pixar style cartoon character, Brian the dog from Family Guy "
            "reimagined as a hood character, white anthropomorphic dog standing upright, "
            "wearing a leather jacket, gold chain, sunglasses on head, "
            "holding a cocktail glass, rooftop bar background at night, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Joe",
        "series": "hood_family_guy",
        "voice_shared_id": "Zpbxhg6LG47cY8y5BJrf",
        "voice_name": "Hood Joe",
        "image_prompt": (
            "3D Pixar style cartoon character, Joe Swanson from Family Guy "
            "reimagined as a hood character, muscular man in wheelchair, "
            "wearing a du-rag, tank top showing tattoo sleeves, gold chain, "
            "customized wheelchair with rims, driveway background, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    # --- Hood South Park (EXPANDED) ---
    {
        "name": "Hood Butters",
        "series": "hood_south_park",
        "voice_shared_id": "IvUJKFyjVb5hItY9dJAT",
        "voice_name": "Hood Butters",
        "image_prompt": (
            "3D Pixar style cartoon character, Butters Stotch from South Park "
            "reimagined as a hood kid, small innocent-looking blonde boy, "
            "wearing a too-big puffer jacket, fresh new sneakers still with tags, "
            "nervously rubbing knuckles together, gas station parking lot background, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Randy",
        "series": "hood_south_park",
        "voice_shared_id": "dEKbODj1fSHsx7xQNNLa",
        "voice_name": "Hood Randy",
        "image_prompt": (
            "3D Pixar style cartoon character, Randy Marsh from South Park "
            "reimagined as a hood dad, middle-aged man with black hair and mustache, "
            "wearing a wifebeater, gold chain, holding a red solo cup, "
            "backyard BBQ with smoke background, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Mr Garrison",
        "series": "hood_south_park",
        "voice_shared_id": "xwVJ1SoRe0v1T88zEwBN",
        "voice_name": "Hood Mr Garrison",
        "image_prompt": (
            "3D Pixar style cartoon character, Mr Garrison from South Park "
            "reimagined as a hood teacher, balding man with glasses, "
            "wearing a tracksuit with whistle around neck, gold pinky ring, "
            "classroom with graffiti on chalkboard background, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    # --- Hood Simpsons (EXPANDED) ---
    {
        "name": "Hood Flanders",
        "series": "hood_simpsons",
        "voice_shared_id": "v1Oa3bMmaLK6LwTzVkOy",
        "voice_name": "Hood Flanders",
        "image_prompt": (
            "3D Pixar style cartoon character, Ned Flanders from The Simpsons "
            "reimagined as a hood character, yellow skin, mustache, "
            "wearing a polo shirt tucked into high-waisted khakis but with fresh Jordans, "
            "gold cross chain, holding a Bible in one hand and iced tea in the other, "
            "neat front yard next to messy neighbor yard, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Mr Burns",
        "series": "hood_simpsons",
        "voice_shared_id": "Zpbxhg6LG47cY8y5BJrf",
        "voice_name": "Hood Mr Burns",
        "image_prompt": (
            "3D Pixar style cartoon character, Mr Burns from The Simpsons "
            "reimagined as a hood boss, yellow skin, frail old man, "
            "wearing a fur coat over a designer suit, diamond rings on every finger, "
            "holding a cane with a gold handle, penthouse office overlooking the city, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Milhouse",
        "series": "hood_simpsons",
        "voice_shared_id": "IvUJKFyjVb5hItY9dJAT",
        "voice_name": "Hood Milhouse",
        "image_prompt": (
            "3D Pixar style cartoon character, Milhouse Van Houten from The Simpsons "
            "reimagined as a hood kid, yellow skin, blue hair, big glasses, "
            "wearing an oversized basketball jersey, carrying a boombox, "
            "trying to look tough but still looking nerdy, "
            "basketball court background, dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
    {
        "name": "Hood Ralph",
        "series": "hood_simpsons",
        "voice_shared_id": "IvUJKFyjVb5hItY9dJAT",
        "voice_name": "Hood Ralph",
        "image_prompt": (
            "3D Pixar style cartoon character, Ralph Wiggum from The Simpsons "
            "reimagined as a hood kid, yellow skin, round face, vacant happy expression, "
            "wearing a backwards fitted cap thats too big, oversized chain, "
            "eating glue from a gold container, playground background, "
            "dramatic lighting, full body portrait, 9:16 vertical"
        ),
    },
]

# Also create a shared narrator
NARRATOR = {
    "name": "Hood Narrator",
    "series": "shared",
    "voice_shared_id": "UnXw8GuJb67pdqVGZZfo",
    "voice_name": "Hood Narrator",
    "image_prompt": None,  # narrator has no on-screen image
}

ALL = CHARACTERS + [NARRATOR]

# Use DB directly for upsert (avoids needing PUT endpoint)
import database as db
db.init_db()
from pipeline import flux_kontext_image
from pathlib import Path

img_dir = Path("data/uploads")
img_dir.mkdir(parents=True, exist_ok=True)

print(f"Setting up {len(ALL)} characters...")

for ch in ALL:
    name = ch["name"]
    cid = db.upsert_character(
        name=name,
        description=f"{ch['series']} character",
        voice_id=ch["voice_shared_id"],
    )
    print(f"  [{cid}] {name} (voice={ch['voice_shared_id'][:8]}...)")

    if ch.get("image_prompt"):
        img_path = img_dir / f"{name.lower().replace(' ', '_')}_ref.png"
        if img_path.exists():
            print(f"  [{cid}] image already exists, skipping")
            db.upsert_character(name, reference_image_path=str(img_path))
            continue
        print(f"  [{cid}] generating reference image with Flux...")
        try:
            flux_kontext_image(ch["image_prompt"], img_path)
            db.upsert_character(name, reference_image_path=str(img_path))
            print(f"  [{cid}] done → {img_path}")
        except Exception as e:
            print(f"  [{cid}] image error: {e}")

print("\nDone! All characters set up.")
