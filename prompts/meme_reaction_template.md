# Meme Reels -- Seedance Prompt Template

## Base Template

```
A girl sitting on her bed quickly says "{HOOK_LINE}" for 3 seconds then the rest of the video is a rapid fire slideshow of images of the {CHARACTER_NAME} in different locations and moods with no talking. Image of {SCENE_1}. Image of {SCENE_2}. Image of {SCENE_3}. Image of {SCENE_4}. Image of {SCENE_5}. Image of {SCENE_6}. Image of {SCENE_7}. Image of {SCENE_8}. Image of {SCENE_9}. Image of {SCENE_10}. Each image is a quick cut less than 1 second. No background music. The girl comes back at the end and says "made with [BRAND]."
```

## Spintax Version

```
A girl {sitting on her bed|lying on her bed|sitting at her desk|on her couch} quickly says "{HOOK_LINE}" for 3 seconds then the rest of the video is a rapid fire slideshow of images of the {CHARACTER_NAME} in different locations and moods with no talking. Image of {SCENE_1}. Image of {SCENE_2}. Image of {SCENE_3}. Image of {SCENE_4}. Image of {SCENE_5}. Image of {SCENE_6}. Image of {SCENE_7}. Image of {SCENE_8}. Image of {SCENE_9}. Image of {SCENE_10}. Each image is a quick cut less than 1 second. No background music. The girl comes back at the end and says "{made with [BRAND]|go check out [BRAND]|its called [BRAND]}."
```

## Fill-In Variables

| Variable | What To Fill In | Example |
|----------|----------------|---------|
| `{CHARACTER_NAME}` | The character being featured | "hamster king" |
| `{HOOK_LINE}` | What the girl says to intro the slideshow | "I keep sending my friends these hamster reactions and they can't stop laughing" |
| `{SCENE_1}` through `{SCENE_10}` | Character in a specific location + mood | "drunk hamster stumbling at a nightclub" |

## Hook Line Bank (Pick One Per Reel)

### "I send these to my friends" hooks
- "I keep sending my friends these {CHARACTER_NAME} reactions and they can't stop laughing"
- "my group chat is SO tired of me sending these {CHARACTER_NAME} pics but I can't stop"
- "I made these on [BRAND] and now everyone in my life has received them"
- "my bestie blocked me because I won't stop sending her these"
- "I've sent these to every person in my contacts and I'm not sorry"
- "the girls are BEGGING me to stop sending these I will not"
- "this little {CHARACTER_NAME} has taken over my entire group chat"
- "I'm literally obsessed look at these"
- "I need someone to take [BRAND] away from me because I can't stop making these"
- "everyone keeps asking where I get my reaction pics its [BRAND] you're welcome"

### "Look at this" hooks
- "omg girlies look at this {CHARACTER_NAME}"
- "ok but WHY is this {CHARACTER_NAME} so funny"
- "I can't breathe look at these"
- "this might be the funniest thing I've ever made"
- "tell me this isn't the cutest thing you've ever seen"
- "the way this {CHARACTER_NAME} has more personality than most people I know"
- "save these right now you'll need them later trust me"
- "if you don't screenshot at least 3 of these we can't be friends"

## Scene Bank (Pick 10 Per Reel -- Mix Moods)

### Party / Nightlife
- "drunk {CHARACTER_NAME} stumbling at a nightclub"
- "{CHARACTER_NAME} passed out at a party with marker on their face"
- "{CHARACTER_NAME} dancing alone on an empty dance floor at 2am"
- "{CHARACTER_NAME} DJing at a club looking too serious"
- "{CHARACTER_NAME} doing karaoke screaming into a microphone"
- "{CHARACTER_NAME} getting kicked out of a bar"
- "{CHARACTER_NAME} pregaming alone in a bathroom mirror"

### Angry / Fed Up
- "{CHARACTER_NAME} screaming at their phone in an office"
- "{CHARACTER_NAME} road raging in a tiny car on the highway"
- "{CHARACTER_NAME} in a courtroom slamming a gavel angry"
- "{CHARACTER_NAME} flipping a table at dinner"
- "{CHARACTER_NAME} angrily typing an email at 3am"
- "{CHARACTER_NAME} staring at a parking ticket in the rain"
- "{CHARACTER_NAME} on hold with customer service looking dead inside"

### Sad / Dramatic
- "{CHARACTER_NAME} crying in a bathrobe eating ice cream"
- "{CHARACTER_NAME} crying in the rain on a park bench"
- "{CHARACTER_NAME} lying face down on the floor dramatically"
- "{CHARACTER_NAME} watching a sunset alone looking emotional"
- "{CHARACTER_NAME} ugly crying in a grocery store"
- "{CHARACTER_NAME} staring out a rainy window holding coffee"
- "{CHARACTER_NAME} sobbing in a car in a parking lot"

### Chill / Unbothered
- "{CHARACTER_NAME} passed out on a beach chair sunburnt"
- "{CHARACTER_NAME} sitting on a throne wearing sunglasses looking unbothered"
- "{CHARACTER_NAME} sipping coffee at a cafe ignoring everyone"
- "{CHARACTER_NAME} floating in a pool on a flamingo float"
- "{CHARACTER_NAME} meditating on a mountain completely zen"
- "{CHARACTER_NAME} lying in a hammock not caring about anything"
- "{CHARACTER_NAME} getting a massage looking blissed out"

### Fancy / Bougie
- "{CHARACTER_NAME} on a fancy date looking disgusted at the food"
- "{CHARACTER_NAME} shopping with 20 bags looking exhausted"
- "{CHARACTER_NAME} at a fashion show judging the outfits"
- "{CHARACTER_NAME} in a limousine popping champagne"
- "{CHARACTER_NAME} getting a makeover at a salon"
- "{CHARACTER_NAME} at a wine tasting pretending to know wine"
- "{CHARACTER_NAME} at a red carpet event posing for cameras"

### Gym / Fitness
- "{CHARACTER_NAME} flexing at the gym looking tiny"
- "{CHARACTER_NAME} struggling to lift a dumbbell"
- "{CHARACTER_NAME} doing yoga and falling over"
- "{CHARACTER_NAME} running on a treadmill about to fly off"
- "{CHARACTER_NAME} at the gym taking mirror selfies instead of working out"
- "{CHARACTER_NAME} chugging a protein shake making a disgusted face"

### Chaotic / Out of Pocket
- "{CHARACTER_NAME} doing a walk of shame in the morning"
- "{CHARACTER_NAME} skydiving with a terrified face"
- "{CHARACTER_NAME} in a police lineup looking guilty"
- "{CHARACTER_NAME} riding a shopping cart through a parking lot"
- "{CHARACTER_NAME} at a job interview looking completely unqualified"
- "{CHARACTER_NAME} on a roller coaster screaming"
- "{CHARACTER_NAME} cooking and everything is on fire"
- "{CHARACTER_NAME} trying to parallel park badly"
- "{CHARACTER_NAME} sneaking food into a movie theater"
- "{CHARACTER_NAME} in a space suit floating in space confused"

### Work / School
- "{CHARACTER_NAME} asleep at a desk in an office"
- "{CHARACTER_NAME} in a meeting pretending to take notes"
- "{CHARACTER_NAME} giving a presentation and nobody is listening"
- "{CHARACTER_NAME} hiding in a bathroom stall at work"
- "{CHARACTER_NAME} at a school desk staring at a test confused"
- "{CHARACTER_NAME} at a zoom call with the camera off eating"

## Quick Generation Workflow

1. Pick 1 character from `/[BRAND] characters/images/`
2. Pick a hook line from the hook bank -- replace {CHARACTER_NAME}
3. Pick 10 scenes from the scene bank -- mix at least 4 different mood categories
4. Plug into the template
5. Upload the character image to Seedance + paste the prompt
6. Generate (15 seconds)

## Example Fill

Character: `hamsterking.png`

```
A girl sitting on her bed quickly says "I keep sending my friends these hamster king reactions and they can't stop laughing" for 3 seconds then the rest of the video is a rapid fire slideshow of images of the hamster king in different locations and moods with no talking. Image of drunk hamster king stumbling at a nightclub. Image of hamster king screaming at his phone in an office. Image of hamster king crying in a bathrobe eating ice cream. Image of hamster king flexing at the gym looking tiny. Image of hamster king road raging in a tiny car on the highway. Image of hamster king passed out on a beach chair sunburnt. Image of hamster king in a courtroom slamming a gavel angry. Image of hamster king on a fancy date looking disgusted at the food. Image of hamster king doing a walk of shame in the morning. Image of hamster king sitting on a throne wearing sunglasses looking unbothered. Each image is a quick cut less than 1 second. No background music. The girl comes back at the end and says "made with [BRAND]."
```

## Scene Mix Rule

Every reel must have scenes from at least 4 different mood categories. Never do 10 angry scenes or 10 chill scenes -- the contrast between moods is what makes it funny and rewatchable.

Good mix example: 2 party + 2 angry + 2 sad + 2 chaotic + 1 chill + 1 fancy
Bad mix example: 10 angry scenes (boring, no variety)
