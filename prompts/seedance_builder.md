SEEDANCE 2.0 ULTRA REALISM - PROMPT BUILDER AI TRAINING DOCUMENT
Purpose: This document trains an AI to generate ultra-realistic Seedance 2.0 video prompts.
It contains prompt structures, patterns, keyword glossaries, and real-world examples
sourced from top creators on X (Twitter) and other platforms. Use this as your primary
reference when building prompts.
—
SECTION 1: CORE PROMPT ARCHITECTURE
1.1 The Universal Prompt Formula
Every high-performing Seedance 2.0 ultra-realism prompt follows this core structure:
[GLOBAL STYLE] + [FORMAT/DURATION] + [CAMERA SYSTEM] + [TIMELINE
BREAKDOWN] + [QUALITY TAGS] + [NEGATIVE CONSTRAINTS]
The most successful prompts break the video into timestamped segments (typically 2-4
second blocks within a 10-15 second clip). This is called “Timeline Prompting” and is the #1
technique for controlling Seedance 2.0 output.
RULE: Always specify the total duration first (e.g., “15-second cinematic short”), then break
the action into timed segments.
RULE: Front-load the global style and quality descriptors BEFORE the scene description.
RULE: End with constraints/negative prompts to prevent common AI artifacts.
1.2 Three Prompt Formats That Work
FORMAT A - Labeled Sections (Most Common)
Uses bracketed labels like [STYLE], [FORMAT], [SCENE], [CHARACTERS], [CAMERA
SYSTEM] followed by descriptive text. Clean and organized. Best for complex multi-element
scenes.
FORMAT B - Timeline Narrative (Most Effective for Realism)
Uses timestamp ranges like [0:00-0:03], [0:03-0:06], etc. with detailed shot-by-shot
descriptions. Each timestamp block specifies camera angle, character action, and
environment detail. This is the dominant format among top creators.
FORMAT C - JSON Structure (Advanced)
Uses structured JSON with keys like “title”, “style”, “camera”, “scene”, “action”, “particles”,
“atmosphere”, “quality”. Provides maximum granular control. Best for technical users who
want precise parameter specification.
—
SECTION 2: KEYWORD GLOSSARY FOR ULTRA REALISM

2.1 Global Style Keywords (use at the START of every prompt)
RESOLUTION AND QUALITY: 8K, 4K, ultra HD, photorealistic, ultra-realistic, film-grade
rendering, sharp clarity, ultra-high detail, masterpiece
FILM STOCK AND CAMERAS: Shot on ALEXA 65mm, Arri Alexa 65, raw 35mm,
anamorphic lens, IMAX-style cinematography, probe lens, fisheye macro lens
LIGHTING STYLES: soft global illumination, natural overcast morning lighting, warm golden
highlights, cinematic chiaroscuro, Dolby Vision HDR, warm amber lighting, golden hour, teal
shadows with warm amber highlights, volumetric god rays
TEXTURE AND DETAIL: individual hair strands, realistic fabric simulation, correct fabric
motion blur, natural physics, realistic physics, high detail fur and feathers, flawless physics,
ultra-detailed textures
FILM EFFECTS: film grain, lens flares, motion blur, shallow depth of field, radial motion blur,
heat haze distortion, motion parallax
2.2 Camera Movement Keywords
TRACKING: tracking shot, slow push-in, handheld shoulder-mounted camera, smooth
cinematic camera, continuous tracking shot, backward tracking
ANGLES: low-angle, extreme low-angle, high-angle aerial pull-back, drone aerial orbit,
overhead view, first-person POV, eye-level
MOVEMENTS: whip-pan, crash zoom, 360-degree orbital shot, crane pull-back, dolly shot,
slider, slow pan, medium and close shots
STABILIZATION: handheld with natural shake, no stabilization, slight autofocus breathing, no
jitter, smooth cinematic, shaky handheld
SPECIAL: one unbroken continuous shot, no cuts, single continuous take, multi-camera
switching, smash cut, rapid close-up montage
2.3 Negative Constraint Keywords (What to Exclude)
Always end prompts with constraints. Use phrases like:
- No cartoonish look, no extra limbs, no fast snap zooms, no text overlays, no blurry
motion
- - no uncanny valley, no artifacts
- - no visual effects, no cinematic exaggeration, no dramatic music
- - no magic aura, no glowing weapons, no morphed limbs, no extra fingers, no
anatomical errors, no glitchy transitions, no anime style, no 3D render look
- - no deformities
RULE: Always include at least 3-5 negative constraints relevant to the scene type.

—
SECTION 3: PROMPT PATTERNS BY GENRE
3.1 Documentary Realism Pattern
Key characteristics: Imperfect framing, natural shake, handheld camera feel, ambient
real-world sound design, no dramatic music, real-time pacing, documentary/found-footage
aesthetic.
Template: “Handheld shoulder-mounted camera, natural shake, slight autofocus breathing,
no stabilization. [Scene description with environment and time of day]. Ambient sound: [3-4
natural sounds]. [Timestamped action with realistic physics]. Style: documentary realism,
imperfect framing, natural lighting, no visual effects, 4K.”
Key phrases: “everything happens in real time,” “no cinematic exaggeration,” “raw sound
design,” “natural deformation”
3.2 Cinematic Action Pattern
Key characteristics: Film-grade camera references (ALEXA 65mm, anamorphic), dramatic
lighting (teal shadows/warm amber), film grain, rain/weather effects, precise choreography
beat-by-beat, time remaps on impacts, 360-degree orbital shots.
Template: “Shot on ALEXA 65mm anamorphic lens. Photorealistic cinematic quality. Aspect
ratio 2.39:1 widescreen. [Color palette]. Film grain. [Environment with weather]. Dolby Vision
HDR. [Timestamped action with camera movements, choreography detail, impact effects].”
Key phrases: “TIME REMAP: slow-motion,” “water sprays on impact,” “sparks flicker,”
“breath visible in cold air,” “SMASH CUT”
3.3 Cinematic Horror/Thriller Pattern
Key characteristics: IMAX-style cinematography, deep focus, massive scale contrast, warm
vs cold lighting contrast, tension through subtle environmental changes, ultra-photorealistic
VFX, no dialogue.
Template: “15-second cinematic horror short, ultra-realistic VFX, IMAX-style cinematography,
perfect deep focus and massive scale contrast, photorealistic, no dialogue. [Warm safe
establishing scene]. [Timestamps showing escalating threat from subtle to massive reveal].
Global style: [lighting contrast, volumetric effects, emotional tension, no deformities].”
3.4 Pixar/Animation Style Pattern
Key characteristics: [STYLE], [FORMAT], [SCENE], [CHARACTERS], [CAMERA SYSTEM]
labeled sections. Individual strand-level detail for hair/fur. Detailed character descriptions.
Warm cozy lighting. Narrative tension.

Template: “[STYLE] Ultra-high detail Pixar-quality cinematic animation, 8K, soft global
illumination, individual hair and fur strands, realistic fabric simulation, shallow depth of field,
[lighting mood] [FORMAT] 16:9, cinematic multi-shot scene [SCENE] [Detailed environment]
[CHARACTERS] [Specific physical details] [CAMERA SYSTEM] Smooth cinematic camera,
slow push-ins, no jitter. [Narrative action].”
3.5 UGC/Creator Content Pattern
Key characteristics: 9:16 vertical, single continuous shot, iPhone-quality aesthetic, intimate
studio, natural gestures, branded environment, slow camera pull-back.
Template: “FORMAT: [duration], single continuous shot, 9:16 vertical, UGC creator content.
STYLE: [Environment], [lighting], photorealistic iPhone-quality cinematic 8K. [Timestamps:
tight opening, natural speaking, intimate moment, hero medium shot]. Hold.”
3.6 Industrial/Timelapse Pattern
Key characteristics: Hyperlapse pacing, mostly fixed camera with slight cinematic motion,
bright industrial lighting, transformation/assembly process, motion blur for speed, hero shot
at end.
Template: “Style: Ultra-realistic industrial timelapse. Pacing: Extremely fast (hyperlapse feel).
Camera: Fixed with slight cinematic motion. Lighting: [appropriate]. [Timestamps showing
progressive stages]. End moment: Camera holds as [finished product revealed].”
3.7 Nature Documentary/VFX Spectacle Pattern
Key characteristics: 8K photorealistic, epic scale, diverse crowd reactions via shaky
handheld, drone/aerial establishing, crane pull-backs for reveals, realistic gravity and fluid
dynamics.
Template: “Global Style: High-end nature documentary style, photorealistic, 8K ultra HD,
sharp clarity, [lighting], realistic physics, epic scale. [Timestamps: aerial establishing, street
reactions, epic reveal]. Constraints: no cartoonish look, no extra limbs, no text overlays, no
blurry motion.”
—
SECTION 4: REAL-WORLD EXAMPLE PROMPTS FROM TOP CREATORS
These are real prompts from viral Seedance 2.0 posts on X. Study the structure, word
choice, and level of detail.
EXAMPLE 1: Pixar-Style Cinematic Animation (by Genre: Pixar/Animation | Format: Labeled
Sections
PROMPT:

[STYLE] Ultra-high detail Pixar-quality cinematic animation, 8K, soft global illumination,
individual hair and fur strands, realistic fabric simulation, shallow depth of field, warm cozy
lighting [FORMAT] 16:9, cinematic multi-shot scene, slow tension build [SCENE] Cozy
bedroom at night with strong 80s personality, colorful retro posters on walls, desk with
glowing computer, warm lamp. [CHARACTERS] A young man with short dense curly blonde
hair forming soft rounded clumps, pale skin, slightly tired blue eyes, wearing a black hoodie
A golden retriever with thick light golden fur and expressive eyes. [CAMERA SYSTEM]
Smooth cinematic camera, slow push-ins, medium and close shots, no jitter. A scene
showing the guy coding. The dog wakes up from some noise. The guy asks what’s up. The
dog walk to across the room to a closed closet door. Noise coming from inside. The guy
walks up and gets ready to open the door and calms the dog.
WHY IT WORKS: Clear labeled sections. Extremely specific character descriptions (hair
texture, skin tone, eye color). Environment has era personality. Narrative arc with tension
building. Camera system defined separately.
—
EXAMPLE 2: Documentary Realism - Car Crash (by @LudovicCreator - 17K views)
Genre: Documentary Realism | Format: Timeline Narrative
PROMPT:
Handheld shoulder-mounted camera, natural shake, slight autofocus breathing, no
stabilization. Opening frame: a quiet residential street in late afternoon, soft golden sunlight,
long shadows across parked cars. Ambient sound: distant traffic, wind, faint birds. The
camera slowly walks forward along the sidewalk. At the 2-second mark, a black SUV
suddenly enters frame at high speed from the left - tires screeching, suspension
compressing unevenly as it loses control. The vehicle clips a parked red sedan - the impact
is abrupt and messy, metal folding naturally, glass shattering outward in uneven fragments.
No slow motion - everything happens in real time. The red car is pushed violently onto the
curb, its front end crumpling with realistic deformation. Airbags deploy with a muffled pop.
The camera operator instinctively steps back - slight stumble, frame dips, then recovers.
Smoke begins to rise from the SUV engine bay. Sound design: raw - crunch of metal, tire
friction, glass, no cinematic exaggeration. Final frame: both cars at rest, subtle ticking
sounds, no dramatic music. Style: documentary realism, imperfect framing, natural lighting,
no visual effects, 4K.
WHY IT WORKS: Specifies camera imperfections (natural shake, autofocus breathing).
Real-time pacing explicitly stated. Raw sound design details. Camera operator reacts
physically to the scene. Physics described naturally.
—
EXAMPLE 3: Cinematic Action - Rain Fight (by @ZaraIrahh - 12.9K views)
Genre: Cinematic Action | Format: Timeline Narrative
PROMPT:

Shot on ALEXA 65mm anamorphic lens. Photorealistic cinematic quality. Aspect ratio 2.39:1
widescreen. Teal shadows, warm amber highlights. Film grain. Rain-soaked New York street
at night. Neon signs, streetlights reflecting on wet asphalt. Steam rising from manholes. Lens
flares, motion blur. Dolby Vision HDR. 0.0s-2.5s: Extreme low-angle tracking shot - a lone
female fighter strides down a narrow NYC street, rain pouring heavily. Leather jacket
soaked, hair slicked back and dripping. Heels echo faintly on wet pavement. Camera tracks
backward with subtle shake. Yellow taxi lights streak across puddles. Figures step out from
alleyways and fire escapes, slowly surrounding her. She tilts her head, cracks her knuckles -
calm, fearless expression. 2.6s-5.0s: Whip-pan - first attacker lunges. TIME REMAP:
slow-motion as she pivots smoothly, dodging and delivering a sharp elbow strike. Water
sprays on impact. Her jacket snaps with the motion. Another attacker crashes into a stack of
trash bags and metal bins. Sparks flicker from a flickering streetlight overhead. 5.1s-7.5s:
Drone shot - overhead view as she moves fluidly through multiple opponents. SLOW
MOTION: precise kicks and spins land cleanly, bodies sliding across rain-slick asphalt.
Steam swirls under golden streetlights. 7.6s-10.0s: 360 orbital shot - she leaps into a
spinning kick, taking down two attackers at once. Camera circles her as another rushes from
behind. Without turning, she blocks and counters instantly. Breath visible in the cold night air.
10.1s-13.0s: First-person POV - the final opponent charges. SMASH CUT: rapid,
close-range exchange in slow motion. Her final punch lands clean. Silence falls. Rain
continues to pour. Slow push-in - she stands alone in the empty street, adjusts her jacket
sleeve, exhales steadily. Low-angle shot. Eyes locked forward. Unshaken.
WHY IT WORKS: Specific camera and lens references. Rich color palette defined upfront.
Every timestamp has unique camera angle. Physical impact details (water spray, jacket
snap). Emotional beats (calm, fearless). Uses TIME REMAP and SMASH CUT as editing
directives.
EXAMPLE 4: Nature Documentary VFX - Galata Tower (by Genre: Nature
Documentary/VFX | Format: Timeline Narrative
PROMPT:
Global Style: High-end nature documentary style, photorealistic, 8K ultra HD, sharp clarity,
natural overcast morning lighting, realistic physics, epic scale. [00s-04s] Drone aerial orbit
shot around the historical Galata Tower. The ancient stone facade slowly cracks and shifts.
Two massive, glowing eyes open from within the stone structure. [04s-08s] Low-angle
upward perspective from the street. The tower structure breaks apart as colossal stone arms
emerge. Heavy dust and stone debris fall to the ground with realistic gravity and fluid
dynamics. [08s-11s] Shaky handheld camera, eye level. A diverse crowd of people on the
cobblestone street looking up in absolute shock. Many are holding up their smartphones,
recording the giant. Natural facial expressions of amazement. [11s-15s] Epic crane pull-back
shot. The Galata Tower fully stands up as a towering stone giant, looming over the historical
Istanbul skyline. Constraints: no cartoonish look, no extra limbs, no fast snap zooms, no text
overlays, no blurry motion.
WHY IT WORKS: Mixes camera styles across timestamps (drone, low-angle, handheld,
crane). Crowd reaction adds realism. Specifies realistic gravity and fluid dynamics.
Constraints block common artifacts.

EXAMPLE 5: Absurdist Comedy (by Genre: Documentary Realism (absurdist) | Format:
Aesthetic Blocks
PROMPT:
Aesthetic: Raw 35mm handheld, high altitude sun haze. One unbroken continuous tracking
shot. No cuts. All real time. Audio: Full constant jet engine roar, wind blast, no other sound.
Timeline: 0-3s: Normal guy in baggy cargo shorts and flip flops standing perfectly relaxed
balancing on top of the wing of an F16 doing 350mph at 10,000 feet. 3-7s: The pilot leans
out of the canopy, gives a thumbs up. The guy returns the thumbs up. 7-12s: He does a
completely casual full backflip. No hands. Lands exactly on the same spot. He doesn’t even
stumble. 12-15s: He brushes dust off his shorts. Gives a bored thumbs up to camera. Hard
cut. Quality: 8K photorealistic, correct fabric motion blur, natural physics, no uncanny valley,
no artifacts.
WHY IT WORKS: Separate blocks for aesthetic, audio, timeline, quality. One continuous
shot. Audio design described. Absurd scenario with photorealistic constraints.
SECTION 5: ADVANCED PROMPTING RULES
5.1 Critical Rules for the Prompt Builder AI
1. ALWAYS start with global style/quality keywords before scene description
2. 2. ALWAYS include duration (10s or 15s recommended)
3. 3. ALWAYS break action into 3-5 timestamped segments
4. 4. ALWAYS specify camera type/angle per timestamp
5. 5. ALWAYS end with negative constraints (minimum 3-5)
6. 6. ALWAYS describe lighting separately from environment
7. 7. Use specific camera references for realism
8. 8. Include physical details: fabric motion, hair, breath, reflections
9. 9. Describe sound design when relevant
10. 10. Use pacing words: suddenly, slowly, hold, hard cut, freeze frame
5.2 Format Defaults
Resolution: 8K photorealistic or 4K photoreal
Aspect: 16:9 cinematic, 9:16 vertical, 2.39:1 ultra-wide
Duration: 10-15 seconds
Physics: always include realistic physics or natural physics
5.3 Mistakes to Avoid
Do NOT write vague descriptions
Do NOT skip camera directions per timestamp
Do NOT forget negative constraints
Do NOT mix too many style references
Do NOT exceed 3-4 seconds of action per timestamp block
5.4 Prompt Length
Minimum: 100 words (simple scenes)
Optimal: 200-400 words (cinematic multi-shot)
Maximum: 500-600 words (complex narratives)

SECTION 6: QUICK-START TEMPLATE
[GLOBAL STYLE]: [camera/lens]. [realism keyword], [resolution]. [lighting]. [film effects].
[physics].
[FORMAT]: [duration]-second [genre] short, [aspect ratio].
[ENVIRONMENT]: [location] at [time]. [3-4 details with materials]. [Weather].
[TIMESTAMPS]:
[0:00-0:03]: [Camera] - [Action]. [Environment reaction].
[0:03-0:07]: [Camera] - [Escalation]. [Sensory details].
[0:07-0:11]: [Camera] - [Peak action]. [Lighting].
[0:11-0:15]: [Camera] - [Resolution]. [Hold/cut]. [Emotion].
[QUALITY]: [resolution], [physics], [textures].
[CONSTRAINTS]: No [5 artifacts].
END OF TRAINING DOCUMENT
Sources: @martinleblanc, @LudovicCreator, @ZaraIrahh, @maxescu, @ozansihay,
@sebatheepan, @vargastartup, @craftian_keskin, @EHuanglu, @JohnnyWang8802,
@Dheepanratnam, @pixazoai (X/Twitter). Rourke Heath (YouTube).

