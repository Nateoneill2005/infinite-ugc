would workflow/flow chart system where we can make new strategies/video styles within the platform be useful?# AI Video Prompt Engineering

Training Guide for Seedance 2.0 & Higgsfield AI

0This document compiles best practices, prompt structures, and workflow tips for creating high-quality AI-generated videos using tools like Seedance 2.0, Higgsfield (Popcorn, Recast, Seedream), Google Veo 3.1, and Sora 2\. The findings below are synthesized from multiple expert sources and are designed to help our team produce professional, cinematic AI video content consistently.

11\. The Core Prompt Formula  
0Every strong AI video prompt contains four building blocks. The more of these you include, the more control you have over the final output:

\[Camera/Shot Type\] \+ \[Subject\] \+ \[Action/Motion\] \+ \[Environment\] \+ \[Lighting\] \+ \[Visual Style/Mood\]

Strong example: “Slow dolly push forward, a woman in a red coat walking through a misty autumn forest, leaves falling around her, golden diffused morning light, cinematic color grade, shallow depth of field.”

Weak example: “Woman walking in a forest with leaves falling.”

The structured version generates correctly far more often. Vague prompts produce muddy lighting, undefined motion, and inconsistent visual quality. Keep prompts to 2-4 sentences. Front-load the most important details in your first sentence.

12\. Shot Types That Work  
0Specifying the shot type is the single most impactful thing you can add to any prompt. These shot types work reliably across Seedance 2.0 and Higgsfield:

Extreme close-up: Best for texture, detail, and product focus. Example: “extreme close-up on hands typing.”  
Close-up: Best for emotion and facial detail. Example: “close-up on a woman’s face, tears forming.”  
Medium shot: Best for people, conversation, and action. Example: “medium shot of a chef plating food.”  
Wide shot: Best for landscapes and establishing shots. Example: “wide shot of an empty desert highway at dusk.”  
Aerial/drone shot: Best for establishing scale and geography. Example: “aerial drone shot over a coastal city at sunrise.”  
Over-the-shoulder: Best for perspective and dialogue. Example: “over-the-shoulder shot looking at a glowing laptop screen.”  
Tracking/dolly: Best for following subjects with momentum. Example: “tracking shot following a runner through city streets.”

13\. Camera Movement & Motion Language  
0Camera direction is where most people leave the biggest quality gains on the table. If you don’t specify how the camera moves, the model defaults to a static medium shot. Use the language a cinematographer would use – these models were trained on professional video descriptions.

Camera movement terms that reliably work:

- “Slow dolly forward” or “slow dolly back” (much better than “zoom in”)  
- \- “tracking shot following subject from left to right”  
- \- “orbit around subject at eye level”  
- \- “drone shot ascending over city”  
- \- “steady push-in toward subject”  
- \- “handheld camera, slight shake” (great for documentary or naturalistic feels)  
- \- “crash zoom” for sudden dramatic push  
- \- “FPV or drone view” for floating or fast directional motion

Subject motion phrases that sell realism:

- “Moves gracefully” / “slow motion” / “timelapse”  
- \- Describe the arc of movement, not just the action: “running toward camera, gradually slowing to a stop”  
- \- Include secondary motion: hair blowing, fabric rippling, dust rising behind footsteps  
- \- Specify direction: “walking from left to right” prevents the model from guessing

Important: Avoid extremely complex simultaneous movements. A prompt like “camera rotates 360 degrees while zooming and the subject runs toward the camera” produces inconsistent output. Keep camera instructions clear and singular.

14\. Lighting Descriptions  
0Lighting is heavily underused in prompts but dramatically improves output quality. Always specify your light source and quality.

Phrases that reliably improve output:

- Golden hour: “warm golden hour sunlight”  
- \- Overcast/soft: “soft diffused cloud light, no harsh shadows”  
- \- Blue hour: “blue twilight, cool tones”  
- \- Studio: “clean studio lighting, soft box light from the left”  
- \- Dramatic: “hard chiaroscuro lighting, deep shadows”  
- \- Neon/urban: “neon reflections on wet pavement”  
- \- Candlelight: “warm candlelight flickering, low key”  
- \- Natural window: “soft natural window light from the right, indoor setting”  
- \- Volumetric: “volumetric light through fog” for dramatic depth

Pro tip: Adding “color temperature: warm” or “color temperature: cool” gives the model a strong visual direction to follow. In Higgsfield workflows, lighting should be locked in the Popcorn keyframe so it never shifts during animation.

15\. Visual Style & Mood Descriptors  
0Style descriptors tell the model what visual world your video lives in. Pick one visual style and commit to it. Mixing conflicting styles (e.g., “realistic anime”) produces poor results.

Film stocks and formats:

- “35mm film grain” adds organic texture, reduces the AI “clean” look  
- \- “anamorphic widescreen” for horizontal lens flares and cinematic feel  
- \- “8mm home video” for nostalgic, degraded quality  
- \- “8K, hyperrealistic” pushes toward photorealism

Artistic styles: “Studio Ghibli style,” “cyberpunk neon aesthetic,” “documentary style, natural lighting,” “noir, high contrast shadows,” “watercolor painting style”

Color grading: “desaturated teal and orange” (Hollywood blockbuster look), “warm vintage tones, lifted blacks” (film photography aesthetic), “monochrome with selective red accents,” “pastel color palette”

Mood/atmosphere: “moody and atmospheric,” “ethereal and dreamlike,” “gritty and realistic,” “clean and minimal,” “dramatic tension”

Era/aesthetic: “1970s film aesthetic, muted colors,” “noir style, black and white,” “contemporary commercial, bright and clean,” “vintage 8mm film look”

You can combine compatible descriptors. For example: “35mm film grain, warm golden hour lighting, desaturated teal and orange color grading” is effective. Just avoid contradictions.

16\. Writing Better Subject Descriptions  
0The more specific your subject description, the more consistent the output. Limit scenes to 1-2 subjects maximum – cramming five characters into one prompt overwhelms most generators.

For people: Instead of “a businesswoman,” write “a woman in her early 30s, wearing a dark navy blazer, dark hair in a loose bun, serious expression, carrying a briefcase.”

For products: Instead of “a perfume bottle,” write “a glass perfume bottle with a gold cap, amber-colored liquid, clean white background, professional product photography lighting.”

For environments: Instead of “an alley,” write “a narrow cobblestone alleyway in an old European city, stone walls with climbing ivy, warm evening light from a small window.”

If you need a crowd, describe it as an environment element (“busy marketplace with people in the background”) rather than trying to specify each individual.

17\. The Higgsfield Layered Prompt System  
0Higgsfield uses a layered prompt system where each tool handles a single visual job. You do not tell the camera, character, and motion what to do in the same prompt. This is the key difference from a single-prompt workflow.

Layer 1 – Image/Keyframe (Higgsfield Popcorn): Controls framing, lighting, lens, and environment. This creates the base image that all motion and acting are applied to. If this frame is unstable, every animation will drift. The Popcorn keyframe locks camera position, lens/depth of field, lighting direction, environment, and color/tone.

Layer 2 – Identity (Seedream / Seedance): Controls face, age, costume, and character traits. Identity tools apply overrides on top of an existing frame without rebuilding the scene. Keep these prompts short and focused on what to change, nothing else. Examples: “Make the subject look like an older man with deep wrinkles” or “Change the woman’s outfit to a red dress.”

Layer 3 – Video/Motion (Veo 3.1 / Sora 2): Controls acting, camera movement, and timing. This is where your locked Popcorn keyframe becomes a moving scene. Structure: opening action, camera position and movement, environmental interaction, camera effects, and end mood.

Layer 4 – Character Replacement (Recast): Replaces characters in an existing video while preserving the original motion, lighting, and atmosphere. Useful for swapping characters after animation is complete.

Critical rule: Never mix layers. Camera moves belong only in video prompts. Identity changes belong only in identity prompts. Lighting belongs only in the Popcorn keyframe. When instructions leak between layers, you get lighting shifts, face warping, and camera drift.

18\. Step-by-Step Cinematic Workflow (Higgsfield)  
0Based on the Higgsfield team’s own production workflow for a cinematic short film:

Step 1: Generate your keyframe image with Popcorn. Write a detailed prompt covering shot type, subject, camera angle, lighting, environment, lens, and mood. This becomes the visual anchor for everything that follows.

Step 2 (optional): Apply identity edits with Seedream or Seedance. Change the character’s appearance, age, or costume without touching the camera or lighting.

Step 3: Animate the image with a video model (Veo 3.1 or Sora 2 on Higgsfield). Write a separate video prompt describing the character’s performance, camera movement, environmental motion, and timing. Include dialogue in quotes if using Veo 3.1 for audio.

Step 4 (optional): Use Recast to replace characters in the generated video while keeping all other visual properties intact.

Step 5: Repeat for each scene. To maintain consistency across clips, reuse the same Popcorn keyframe template and identity prompt. Only change shot type and specific action per scene.

This workflow ensures that each tool does one job well: Popcorn locks tone and composition, Seedream/Seedance refines identity, Veo 3.1 or Sora 2 carries the performance, and Recast handles character swaps.

19\. Common Mistakes & How to Fix Them  
0Prompt too vague: “A person walking” gives the model nothing. Fix: add specific appearance, setting, lighting, camera angle, and mood.

No camera direction: The model defaults to a static shot or random drift. Fix: always include at least one camera instruction.

Conflicting styles: “Realistic anime” or “cinematic cartoon” sends mixed signals. Fix: pick one visual style and commit to it.

Too many subjects: More than 2 subjects overwhelms most generators. Fix: simplify to 1-2 subjects per generation.

Video is too static: Missing motion description. Fix: add specific movement instructions. “A coffee cup on a table” becomes “Steam rising slowly from a coffee cup, subtle camera drift to the right, macro lens, morning light.”

Lighting looks flat: No lighting direction in prompt. Fix: specify light source and quality.

Brightness changes mid-shot (Higgsfield): Lighting instructions leaked into a video prompt. Fix: move all lighting details back into the Popcorn keyframe.

Subject looks inconsistent across frames: Complex scenes with too many competing elements. Fix: simplify and focus on one primary subject.

Vague motion terms: Words like “cinematic” or “dynamic” do not tell the model how the camera should move. Fix: use specific camera verbs like “dolly in,” “orbit,” “handheld.”

Prompt too long: Details buried in paragraph five get ignored. Fix: keep prompts to 2-4 sentences. Put the most important information first.

110\. Platform-Specific Tips  
0Seedance 2.0: Supports reference images for character appearance, composition, and style, plus reference videos for camera movement. This means text prompts can be shorter and focused on what the references don’t cover. For beat-sync mode, describe energy and mood rather than specific cuts. Supports 16:9, 9:16, and 1:1 formats. A 4-5 second clip often outperforms a stretched 10-second one. Use Seedance 1.5 for fast iteration and drafting, then Seedance 2.0 for the final polished version – this saves 40-60% of credits.

Higgsfield: Best used with the layered workflow (Popcorn \+ Seedream/Seedance \+ Veo/Sora \+ Recast). Each tool handles one visual role. Aspect ratios include 16:9, 9:16, 1:1, and 2.35:1 for widescreen cinema. Clips typically run 3-5 seconds. For 2.35:1, place subjects off-center with room for background detail. For 9:16, keep faces and actions centered to avoid cropping.

Sora: Responds well to longer, more descriptive prompts. Handles cinematic language and spatial relationships particularly well. Full sentences that read like screenplay descriptions produce good results.

Kling: Excels at human subjects. Spend extra prompt space on facial expressions and body language. For longer outputs (up to 2 minutes), describe emotional progression across the clip.

Runway: Motion Brush lets you paint movement directly on the frame. Text prompts can focus on content and style while Motion Brush handles motion. Gen 4.5 responds well to concise prompts with strong style keywords.

Pika: Short and punchy works best, especially in Turbo mode. One to two sentences. Front-load subject and action. Avoid overloading with style descriptors.

111\. Prompting for Different Output Platforms  
0TikTok / Reels (9:16): Add “vertical format, 9:16 aspect ratio” to your prompt. Favor close-up and medium shots over wide landscapes. Add “dynamic energy” or “engaging and attention-grabbing.”

YouTube (16:9): Default format works. Add “cinematic widescreen” for quality signal.

Instagram (1:1): Add “square format, 1:1 aspect ratio.” Favor centered compositions.

For multi-clip sequences: Generate each shot separately, then stitch in your editor. For consistency across shots, keep the same subject description, same lighting character, and same visual style in every prompt. Only change the shot type and specific action.

112\. Maintaining Character Consistency  
0Character consistency across clips is one of the hardest problems in AI video. Here are the proven approaches:

Use reference images: Upload the same character reference for each generation. Seedance 2.0’s multi-reference system is built specifically for this.

Keep descriptions identical: Copy your character description word-for-word across all prompts.

Reuse keyframes: In Higgsfield, reuse the same Popcorn keyframe and identity prompt across all scenes. This keeps face shape, lighting response, and skin texture stable.

Generate in sequence: Use video extension features to build longer sequences from a single starting point, maintaining consistency throughout.

Lock your visual anchors: Keep camera, light, and environment consistent via Popcorn. Only change the identity prompt when you intentionally need a different character.

113\. Quick-Reference Prompt Rules

1. Structure every prompt: Subject \+ Action \+ Environment \+ Style.  
2. 2\. Use real camera terminology (“slow dolly forward,” not “zoom in”).  
3. 3\. Front-load the most important details in your first sentence.  
4. 4\. Keep prompts to 2-4 sentences. Longer is not better.  
5. 5\. Pick one visual style and commit to it.  
6. 6\. Limit your scene to 1-2 subjects maximum.  
7. 7\. Always include at least one camera movement instruction.  
8. 8\. Always include lighting direction.  
9. 9\. Use short, direct sentences. Avoid descriptive paragraphs.  
10. 10\. State each instruction once. Repeating the same idea in different forms confuses the model.  
11. 11\. In Higgsfield, separate image, identity, and motion into different prompt layers.  
12. 12\. Design prompts around output constraints (3-5 second clips, correct aspect ratio).  
13. 13\. Draft with a faster/cheaper model, then polish with the premium model.

114\. Sources  
0Segmind Blog – Higgsfield AI Prompt Format Guide: [https://blog.segmind.com/higgsfield-ai-prompt-guide-video-creation/](https://blog.segmind.com/higgsfield-ai-prompt-guide-video-creation/)  
[Seedance.tv](http://Seedance.tv) – Seedance 2.0 Prompt Guide: [https://www.seedance.tv/blog/seedance-2-0-prompt-guide](https://www.seedance.tv/blog/seedance-2-0-prompt-guide)  
[Higgsfield.ai](http://Higgsfield.ai) – Prompt Guide to Cinematic AI Videos: [https://higgsfield.ai/blog/Prompt-Guide-to-Cinematic-AI-Videos](https://higgsfield.ai/blog/Prompt-Guide-to-Cinematic-AI-Videos)  
[Seedance2.so](http://Seedance2.so) – AI Video Prompt Engineering Guide: [https://seedance2.so/blog/ai-video-prompt-engineering-guide](https://seedance2.so/blog/ai-video-prompt-engineering-guide)  
GitHub – Awesome Seedance 2 Prompts (500+ curated prompts): https://github.com/YouMind-OpenLab/awesome-seedance-2-prompts