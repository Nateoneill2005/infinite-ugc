"""Brand Historical What-If prompt templates.

The "What if [Brand] existed in [Historical Period]" viral format.
Surreal brand mascots in ancient/fantasy settings, hyper-realistic
CGI, product glamour shots, dramatic heroic moments.

Reference: Instagram reel DVz0uOUCeAe (Taco Bell in Ancient Egypt)
Accounts: @jackdfield, @ai.food.history, @brandsinthepast

Format characteristics:
- 60s+ montage of AI-generated still images with Ken Burns motion
- Voiceover narrator telling the "origin story" of the brand
- Surreal mascot character (skeleton, alien, robot, mythical creature)
- Hyper-realistic 3D CGI / Unreal Engine quality
- Historical characters reacting with awe to modern products
- Product glamour close-ups (food photography level detail)
- One-word-at-a-time bold white centered captions
- "Sacred artifact" moments (product held up with divine light)
"""

from enum import Enum


class HistoricalPeriod(str, Enum):
    ANCIENT_EGYPT = "ancient_egypt"
    ANCIENT_ROME = "ancient_rome"
    MEDIEVAL = "medieval"
    ANCIENT_GREECE = "ancient_greece"
    VIKING = "viking"
    AZTEC = "aztec"
    FEUDAL_JAPAN = "feudal_japan"
    PREHISTORIC = "prehistoric"
    FUTURE_2500 = "future_2500"
    PIRATE_ERA = "pirate_era"
    WILD_WEST = "wild_west"
    ANCIENT_CHINA = "ancient_china"


class BrandMascotType(str, Enum):
    SKELETON_BRAIN = "skeleton_brain"  # transparent skull with visible brain
    ALIEN = "alien"
    ROBOT = "robot"
    MYTHICAL_CREATURE = "mythical_creature"
    GHOST = "ghost"
    DEMON = "demon"


# ─────────────────────────────────────────────────────────────────────────────
# HISTORICAL PERIOD SETTINGS
# ─────────────────────────────────────────────────────────────────────────────

PERIOD_SETTINGS: dict[HistoricalPeriod, dict] = {
    HistoricalPeriod.ANCIENT_EGYPT: {
        "background_elements": (
            "Great Pyramids of Giza visible in background, Nile River with "
            "felucca boats, palm trees, sandstone buildings, golden sand, "
            "hieroglyphic-covered walls, obelisks"
        ),
        "locals_description": (
            "Ancient Egyptian men in white linen loincloths and sandals, "
            "pharaoh with golden headdress and collar, workers with shaved "
            "heads, women with braided black hair and kohl-lined eyes"
        ),
        "architecture": "sandstone market stalls, mud-brick buildings, woven reed canopy",
        "lighting": "warm golden hour desert sunlight, long dramatic shadows",
        "color_palette": "gold, sand, terracotta, lapis blue accents",
    },
    HistoricalPeriod.ANCIENT_ROME: {
        "background_elements": (
            "Colosseum in background, marble columns, Roman aqueducts, "
            "cobblestone streets, fountains, laurel wreaths, red banners"
        ),
        "locals_description": (
            "Roman senators in white togas with purple trim, gladiators in "
            "leather armor, centurions with plumed helmets, citizens in tunics"
        ),
        "architecture": "marble temple steps, forum columns, stone arches",
        "lighting": "Mediterranean afternoon sun, warm with sharp shadows from columns",
        "color_palette": "white marble, gold, deep red, olive green",
    },
    HistoricalPeriod.MEDIEVAL: {
        "background_elements": (
            "stone castle with turrets, cobblestone village square, wooden "
            "market stalls, thatched roofs, cathedral in background, misty "
            "green hills"
        ),
        "locals_description": (
            "knights in chainmail and plate armor, peasants in rough wool "
            "tunics, king with golden crown and fur-trimmed robe, blacksmith "
            "with leather apron"
        ),
        "architecture": "timber-framed buildings, castle courtyard, iron chandelier",
        "lighting": "overcast diffused light with golden torch glow",
        "color_palette": "stone grey, forest green, rich burgundy, gold trim",
    },
    HistoricalPeriod.ANCIENT_GREECE: {
        "background_elements": (
            "Parthenon on hilltop, white marble temples, olive groves, "
            "Aegean Sea visible, amphorae, grape vines on trellises"
        ),
        "locals_description": (
            "philosophers in white draped chitons, Spartan warriors with "
            "bronze shields, Olympic athletes in laurel crowns, women in "
            "flowing white peplos"
        ),
        "architecture": "Doric columns, open-air agora, marble steps",
        "lighting": "bright Mediterranean sun, crisp blue sky, white marble reflections",
        "color_palette": "white, azure blue, olive, terracotta, gold",
    },
    HistoricalPeriod.VIKING: {
        "background_elements": (
            "longship on stormy fjord, wooden great hall with carved "
            "dragon heads, snow-capped mountains, pine forests, "
            "northern lights in sky"
        ),
        "locals_description": (
            "Viking warriors with braided beards and fur cloaks, shield-"
            "maidens with war paint, chieftain with horned drinking cup, "
            "skalds with lyres"
        ),
        "architecture": "timber longhouse, carved wooden pillars, roaring hearth fire",
        "lighting": "cold blue ambient with warm orange firelight, dramatic contrast",
        "color_palette": "ice blue, dark wood brown, blood red, silver, fur white",
    },
    HistoricalPeriod.FEUDAL_JAPAN: {
        "background_elements": (
            "pagoda temple, cherry blossoms falling, koi pond, bamboo grove, "
            "Mount Fuji in distance, torii gate, zen garden"
        ),
        "locals_description": (
            "samurai in full armor with katana, geisha in elaborate kimono, "
            "shogun with golden kabuto helmet, monks in orange robes, "
            "merchants in simple yukata"
        ),
        "architecture": "wooden temple, shoji screens, curved tiled roof, paper lanterns",
        "lighting": "soft diffused light through cherry blossoms, misty atmosphere",
        "color_palette": "red, black lacquer, gold leaf, cherry pink, bamboo green",
    },
    HistoricalPeriod.PREHISTORIC: {
        "background_elements": (
            "volcanic landscape, massive dinosaur bones visible, cave "
            "entrance, lush prehistoric jungle with giant ferns, waterfall, "
            "tar pits in distance"
        ),
        "locals_description": (
            "cavemen in animal fur pelts, face painted tribal warriors "
            "with stone spears, cave women with bone jewelry, children "
            "gathered around fire"
        ),
        "architecture": "cave interior with wall paintings, stone circle, bone structures",
        "lighting": "warm firelight mixed with harsh sunlight, smoke haze",
        "color_palette": "earth browns, fire orange, stone grey, lush green",
    },
    HistoricalPeriod.FUTURE_2500: {
        "background_elements": (
            "floating neon city, holographic advertisements, flying vehicles, "
            "massive crystalline towers, energy bridges, dual moons in sky"
        ),
        "locals_description": (
            "humans in sleek metallic jumpsuits, cyborgs with glowing implants, "
            "android servers with smooth white faces, hoverboard riders"
        ),
        "architecture": "curved glass architecture, holographic menus, gravity-defying platforms",
        "lighting": "neon purple and cyan glow, volumetric fog, lens flares",
        "color_palette": "neon purple, electric cyan, chrome silver, deep black",
    },
    HistoricalPeriod.PIRATE_ERA: {
        "background_elements": (
            "pirate ship with skull flag, Caribbean island, palm trees, "
            "treasure chest on beach, crashing waves, port town with "
            "wooden docks"
        ),
        "locals_description": (
            "pirates with tricorn hats and eye patches, captain with "
            "long coat and cutlass, deck hands in striped shirts, "
            "parrot on shoulder"
        ),
        "architecture": "ship deck with rope rigging, tavern interior, dock pilings",
        "lighting": "golden Caribbean sunset, dramatic storm clouds on horizon",
        "color_palette": "ocean blue, gold doubloon, weathered wood, deep red, white sail",
    },
    HistoricalPeriod.WILD_WEST: {
        "background_elements": (
            "dusty desert town, saloon with swinging doors, water tower, "
            "tumbleweeds, distant mesa formations, railroad tracks, "
            "hitching posts with horses"
        ),
        "locals_description": (
            "cowboys in dusty leather chaps and wide-brim hats, sheriff "
            "with tin star badge, saloon dancers in corsets, Native American "
            "chief with feathered headdress"
        ),
        "architecture": "wooden saloon, general store, jail with barred windows",
        "lighting": "harsh midday desert sun, dust particles in light beams",
        "color_palette": "dusty brown, sun-bleached wood, rusty orange, denim blue",
    },
    HistoricalPeriod.ANCIENT_CHINA: {
        "background_elements": (
            "Great Wall winding through mountains, dragon statues, "
            "silk road market, imperial palace with curved roofs, "
            "lantern-lit streets, terraced rice paddies"
        ),
        "locals_description": (
            "emperor in dragon-embroidered robe with long mustache, "
            "imperial guards in lacquered armor, merchants with silk rolls, "
            "scholars with scroll brushes, kung fu monks"
        ),
        "architecture": "red-pillared temple, jade palace, bamboo scaffolding, silk tents",
        "lighting": "warm lantern glow mixed with misty mountain light",
        "color_palette": "imperial red, gold, jade green, black lacquer, silk white",
    },
}

# ─────────────────────────────────────────────────────────────────────────────
# MASCOT DESCRIPTIONS
# ─────────────────────────────────────────────────────────────────────────────

MASCOT_DESCRIPTIONS: dict[BrandMascotType, str] = {
    BrandMascotType.SKELETON_BRAIN: (
        "A humanoid skeleton with a transparent glass skull — brain fully "
        "visible inside, pulsing slightly. Wearing the {brand_uniform}. "
        "Skeleton hands with articulated bone fingers. Eye sockets with "
        "small glowing orbs. Friendly but uncanny. Moves with deliberate "
        "smooth gestures."
    ),
    BrandMascotType.ALIEN: (
        "A tall grey alien with large dark eyes and smooth blue-grey skin, "
        "wearing the {brand_uniform}. Elongated fingers. Subtle bioluminescent "
        "markings on temples. Calm, observant expression. Slightly taller "
        "than the humans around it."
    ),
    BrandMascotType.ROBOT: (
        "A retro-futuristic robot with a rounded chrome head, glowing LED "
        "eyes, and jointed metallic limbs, wearing the {brand_uniform} "
        "stretched over its chassis. Antenna on head. Smooth mechanical "
        "movements. Friendly face-plate expression."
    ),
    BrandMascotType.MYTHICAL_CREATURE: (
        "A mystical being with antlers growing from its head and ethereal "
        "glowing skin, wearing the {brand_uniform}. Faint magical particles "
        "drift from its form. Ancient eyes with otherworldly wisdom. Moves "
        "with supernatural grace."
    ),
    BrandMascotType.GHOST: (
        "A translucent spectral figure in the {brand_uniform} — slightly "
        "see-through with a faint blue-white glow. Features are visible but "
        "ethereal. Wisps of ectoplasm trail from edges. Floats slightly "
        "above the ground."
    ),
    BrandMascotType.DEMON: (
        "A charming demon with small curved horns, red-tinted skin, and "
        "a mischievous grin, wearing the {brand_uniform}. Pointed ears. "
        "Small forked tail visible. Yellow eyes with slit pupils. "
        "Charismatic and theatrical in movement."
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# SCENE TYPES (each episode uses 10-15 of these in sequence)
# ─────────────────────────────────────────────────────────────────────────────

SCENE_TEMPLATES = {
    "arrival": (
        "Wide establishing shot. The {mascot_description} walks into "
        "the {period_setting} carrying a modern {brand_container}. "
        "{locals} stop and stare in confusion and awe. {background}. "
        "{lighting}. Hyper-realistic 3D CGI. Cinematic composition. "
        "9:16 vertical."
    ),
    "setup_stall": (
        "Medium shot. The {mascot_description} sets up a makeshift "
        "food stall/counter on a {architecture_element}. Arranging "
        "{product_items} on the surface. {locals} gathering curiously "
        "in the background. {background}. {lighting}. Hyper-realistic "
        "3D CGI. 9:16 vertical."
    ),
    "first_taste": (
        "Close-up reaction shot. A {single_local} takes their first "
        "bite of {product_item}. Eyes widen with amazement. Chewing "
        "slowly. Expression shifts from skepticism to pure joy. "
        "Background blurred. {lighting}. Hyper-realistic 3D CGI. "
        "Photorealistic skin detail. 9:16 vertical."
    ),
    "product_glamour": (
        "Extreme close-up food/product shot. A {product_item} held "
        "by {mascot_hands} at eye level. Every ingredient/detail "
        "visible in stunning clarity. {brand_wrapper} partially "
        "visible. Shallow depth of field. Background: blurred "
        "{period_setting}. Warm directional lighting. Magazine-quality "
        "food photography. 9:16 vertical."
    ),
    "crowd_reaction": (
        "Wide shot. A growing crowd of {locals} surrounds the "
        "{mascot_description}'s stall. Some are eating and gesturing "
        "excitedly to friends. Others pushing forward trying to get "
        "served. Chaotic joyful energy. {background}. {lighting}. "
        "Hyper-realistic 3D CGI. 9:16 vertical."
    ),
    "sacred_moment": (
        "Low-angle dramatic shot. A {authority_figure} holds up "
        "{glowing_product} toward the sky/ceiling. The product emits "
        "an ethereal {brand_color} glow like a divine artifact. "
        "Light rays emanate from it. Other figures look up in "
        "reverence. Dramatic volumetric lighting. Temple/palace "
        "interior with {period_architecture}. Epic cinematic moment. "
        "9:16 vertical."
    ),
    "preparation": (
        "Medium shot from behind the counter. {mascot_description} "
        "skillfully preparing {product_item} — hands in motion, "
        "ingredients being assembled. The technique looks both "
        "modern and ancient. {locals} watching with fascination "
        "from the other side. {lighting}. Hyper-realistic detail. "
        "9:16 vertical."
    ),
    "confrontation": (
        "Medium shot. A {authority_figure} approaches the "
        "{mascot_description}'s stall with suspicion. Points "
        "accusingly. Guards/warriors flank them. Tension in the "
        "air. The mascot calmly offers a {product_item}. {background}. "
        "{lighting}. Dramatic cinematic framing. 9:16 vertical."
    ),
    "won_over": (
        "Close-up on the {authority_figure}'s face mid-bite. "
        "Expression transforms from stern skepticism to pure bliss. "
        "A single tear of joy rolls down their cheek. They nod "
        "slowly in approval. {lighting}. Shallow depth of field. "
        "Photorealistic skin. 9:16 vertical."
    ),
    "mass_adoption": (
        "Wide aerial-perspective shot. The entire {period_setting} "
        "has been transformed — {brand_signage} visible on "
        "buildings, everyone eating/holding {product_items}. "
        "The brand has been woven into the civilization. "
        "Golden hour light. Epic scale. 9:16 vertical."
    ),
    "ingredient_pour": (
        "Extreme slow-motion close-up. {sauce_or_ingredient} being "
        "poured / squeezed / drizzled onto {product_item}. Every "
        "droplet is visible. Liquid catches the light. Background is "
        "completely out of focus. ASMR food-porn energy. "
        "{lighting}. 9:16 vertical."
    ),
    "drink_reveal": (
        "Medium shot. {mascot_description} presents a {drink_item} — "
        "condensation dripping down the cup, ice visible through "
        "transparent container, liquid glowing with {brand_color} hue. "
        "Locals reach for it with outstretched hands. {background}. "
        "{lighting}. 9:16 vertical."
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# BRAND PRESETS
# ─────────────────────────────────────────────────────────────────────────────

BRAND_PRESETS = {
    "taco_bell": {
        "brand_name": "Taco Bell",
        "brand_uniform": "purple Taco Bell polo shirt with beige apron featuring the Taco Bell bell logo",
        "brand_color": "purple",
        "brand_container": "Taco Bell paper bag",
        "brand_wrapper": "Taco Bell branded wrapper",
        "brand_signage": "Taco Bell bell logos",
        "product_items": [
            "crunchy taco with seasoned beef, lettuce, and shredded cheese",
            "beef burrito supreme wrapped in warm flour tortilla",
            "nacho fries with melted cheese sauce",
            "crunchwrap supreme with layers visible",
            "chalupa shell filled with seasoned meat and toppings",
            "Mexican pizza with two crispy tortillas",
        ],
        "drink_items": [
            "large Baja Blast Mountain Dew in clear cup with ice",
            "frozen slushie drink in Taco Bell cup",
        ],
        "sauce_items": [
            "fire sauce from a torn packet, red liquid drizzling",
            "nacho cheese sauce, thick golden stream pouring",
            "creamy jalapeño sauce, white-green drizzle",
        ],
    },
    "mcdonalds": {
        "brand_name": "McDonald's",
        "brand_uniform": "red and yellow McDonald's polo with golden arches visor cap",
        "brand_color": "golden yellow",
        "brand_container": "red McDonald's Happy Meal box",
        "brand_wrapper": "McDonald's branded paper wrapper with golden arches",
        "brand_signage": "golden arches logos",
        "product_items": [
            "Big Mac with two beef patties, special sauce, lettuce, cheese, pickles on sesame bun",
            "large french fries in red carton, golden and crispy",
            "Chicken McNuggets in cardboard box, perfectly golden",
            "Egg McMuffin with egg, cheese, and Canadian bacon on English muffin",
            "Quarter Pounder with cheese dripping from fresh patty",
        ],
        "drink_items": [
            "McDonald's Coke in classic red cup with golden arches",
            "thick chocolate milkshake in clear cup with whipped cream",
        ],
        "sauce_items": [
            "sweet and sour sauce dripping from nugget",
            "Big Mac special sauce, creamy orange drizzle",
            "ketchup from McDonald's packet onto fries",
        ],
    },
    "starbucks": {
        "brand_name": "Starbucks",
        "brand_uniform": "green Starbucks apron over black polo, green siren logo cap",
        "brand_color": "emerald green",
        "brand_container": "white Starbucks cup with green siren logo",
        "brand_wrapper": "Starbucks branded paper sleeve",
        "brand_signage": "Starbucks siren logos in green",
        "product_items": [
            "venti iced caramel macchiato with layered milk and espresso",
            "pink drink in clear cup with strawberry pieces",
            "pumpkin spice latte with whipped cream and cinnamon dust",
            "matcha green tea latte with artistic foam",
            "chocolate croissant with flaky golden layers",
        ],
        "drink_items": [
            "Frappuccino in clear cup with whipped cream dome and caramel drizzle",
            "iced coffee with cold foam floating on top, condensation on cup",
        ],
        "sauce_items": [
            "caramel sauce drizzled in spiral pattern on foam",
            "espresso shot pulling, dark crema forming",
            "matcha powder whisked into steamed milk, green swirl",
        ],
    },
    "nike": {
        "brand_name": "Nike",
        "brand_uniform": "black Nike polo with white swoosh, Nike cap, black apron with swoosh",
        "brand_color": "infrared red / volt green",
        "brand_container": "orange Nike shoe box",
        "brand_wrapper": "Nike tissue paper with repeated swoosh",
        "brand_signage": "Nike swoosh logos",
        "product_items": [
            "Air Jordan 1 Chicago colorway, red white and black, pristine",
            "Nike Air Max 90, white mesh with infrared accents",
            "Nike Dunk Low in university blue and white",
            "Nike Vaporfly racing shoe, neon green with carbon plate visible",
        ],
        "drink_items": [
            "Nike-branded water bottle with glowing swoosh",
        ],
        "sauce_items": [],
    },
    "kfc": {
        "brand_name": "KFC",
        "brand_uniform": "white KFC apron with red stripes, Colonel Sanders bow tie",
        "brand_color": "red",
        "brand_container": "KFC red and white striped bucket",
        "brand_wrapper": "KFC branded box with Colonel face",
        "brand_signage": "KFC Colonel Sanders logos",
        "product_items": [
            "bucket of original recipe fried chicken, golden crispy coating",
            "chicken sandwich with pickles and mayo on brioche bun",
            "popcorn chicken in red carton, bite-sized golden pieces",
            "mashed potatoes with gravy ladled on top",
        ],
        "drink_items": [
            "large KFC Pepsi cup with ice and condensation",
        ],
        "sauce_items": [
            "gravy poured over chicken, thick brown stream",
            "hot sauce drizzled on crispy chicken piece",
        ],
    },
    "custom": {
        "brand_name": "{brand_name}",
        "brand_uniform": "{brand_uniform}",
        "brand_color": "{brand_color}",
        "brand_container": "{brand_container}",
        "brand_wrapper": "{brand_wrapper}",
        "brand_signage": "{brand_signage}",
        "product_items": ["{product_item}"],
        "drink_items": ["{drink_item}"],
        "sauce_items": ["{sauce_item}"],
    },
}

# ─────────────────────────────────────────────────────────────────────────────
# VOICEOVER SCRIPT TEMPLATES (narrator reads over the montage)
# ─────────────────────────────────────────────────────────────────────────────

VOICEOVER_SCRIPTS = {
    "origin_story": (
        "In the year {year}, when {civilization} ruled the known world, "
        "a mysterious stranger arrived at the gates of {location}. "
        "No one had ever seen anything like them before. They carried "
        "with them something that would change this civilization forever. "
        "{brand_name}. At first, the people were skeptical. Even the "
        "{ruler_title} was suspicious. But after one taste of the "
        "{signature_item}... everything changed. The {ruler_title} "
        "declared it a gift from the gods. Within weeks, every corner "
        "of the empire had been converted. {brand_name} wasn't just "
        "food anymore. It was divine. It was eternal. It was... supreme."
    ),
    "discovery_tale": (
        "What if {brand_name} had existed in {period_name}? "
        "Imagine this: {year}. The {civilization} are building "
        "their greatest monuments. But something is missing. "
        "The workers are hungry. Morale is low. Then — from "
        "the desert — a figure appears. Bone-white. Glass skull. "
        "Carrying a bag that smells like nothing anyone has ever "
        "experienced before. The first person to try the "
        "{signature_item} drops to their knees. The second one "
        "fights for a second bite. By sundown, there's a line "
        "stretching to the pyramids. {brand_name} didn't just "
        "arrive. It conquered."
    ),
    "menu_walkthrough": (
        "The year is {year}. The place: {location}. And against "
        "all odds — {brand_name} has just opened its first location. "
        "On the menu today: number one. The {item_1}. Seasoned to "
        "perfection. Number two: the {item_2}. Wrapped and ready. "
        "Number three: {item_3}. Crispy. Golden. Addictive. "
        "And to wash it all down: the {drink}. Ice cold. Glowing. "
        "Light in liquid form. The locals have never seen anything "
        "like it. They never will again. Until tomorrow. When the "
        "store opens at six AM. Same time. Same place. "
        "{brand_name}. Think outside the {period_noun}."
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# FULL EPISODE SEQUENCE (order of scenes for a 60s montage)
# ─────────────────────────────────────────────────────────────────────────────

STANDARD_EPISODE_SEQUENCE = [
    "arrival",           # 0-5s  — Mascot arrives in setting
    "setup_stall",       # 5-10s — Sets up shop
    "confrontation",     # 10-15s — Authority figure questions them
    "preparation",       # 15-20s — Making the product
    "product_glamour",   # 20-23s — Close-up product shot
    "ingredient_pour",   # 23-26s — Sauce/ingredient ASMR
    "first_taste",       # 26-30s — First person tries it
    "won_over",          # 30-33s — Authority figure won over
    "product_glamour",   # 33-36s — Another product shot (different item)
    "crowd_reaction",    # 36-40s — Everyone wants it
    "drink_reveal",      # 40-45s — Drink moment
    "sacred_moment",     # 45-50s — Heroic "divine artifact" moment
    "mass_adoption",     # 50-55s — Whole civilization adopted it
    "product_glamour",   # 55-60s — Final glamour shot (logo visible)
]
