"""Plot/workflow templates — pre-built 4-scene episode skeletons.

Each template defines 4 scenes with start_prompt, end_prompt, motion_prompt,
vo_line slots. Use {char1}..{char4} placeholders that get substituted with
the user's selected characters when applying a template.
"""

TEMPLATES = [
    {
        "id": "the_reveal",
        "name": "The Reveal",
        "description": "Character 1 drops a bombshell, others react in escalating chaos.",
        "scenes": [
            {
                "label": "1. Bombshell setup",
                "char_slot": 1,
                "start_prompt": "{char1} alone in dingy trailer bathroom with cracked mirror and flickering yellow light, holding a positive pregnancy test at chest level, looking down with widening eyes. Hyper-realistic, cinematic, shallow depth of field, 9:16, gritty film grain.",
                "end_prompt": "Same {char1}, same trailer bathroom, same outfit. Now holds the test up beside her face at eye level, looking directly into camera with a slow smirk. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} slowly raises pregnancy test to face, smirks at camera",
                "vo_line": "{char1} had a secret. And she was about to drop it.",
            },
            {
                "label": "2. Witness panics",
                "char_slot": 2,
                "start_prompt": "{char2} on sagging plaid couch in trailer living room, beer can in hand, watching TV with neutral expression. Cluttered background, pizza boxes, beer cans. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2}, same couch. Eyes bulging wide in shock, mouth open, beer can mid-fall spilling foam, sweat on forehead, hand clutching chest. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2}'s eyes widen in shock, beer falls from hand, clutches chest",
                "vo_line": "{char2} wasn't ready. {char2} was never ready.",
            },
            {
                "label": "3. Wildcard goes feral",
                "char_slot": 3,
                "start_prompt": "{char3} standing in trailer kitchen doorway holding a wooden rolling pin at side, squinting suspiciously. Dim yellow overhead light. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, same kitchen, mid-lunge forward, rolling pin raised high above head, mouth open in scream, veins visible on neck, eyes wild. Motion blur on rolling pin. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} lunges forward, swings rolling pin overhead, screams",
                "vo_line": "{char3}? {char3} was always ready.",
            },
            {
                "label": "4. Cliffhanger reaction",
                "char_slot": 4,
                "start_prompt": "{char4} in trailer doorway eating a slice of chocolate cake straight from hand, chocolate smeared on mouth, deadpan expression. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4}, same doorway, leaning against doorframe with one shoulder, taking another bite of cake, looking directly into camera with a knowing smirk, raises one eyebrow. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} leans on doorframe, bites cake, smirks at camera",
                "vo_line": "But {char4} already knew. Episode two tomorrow.",
            },
        ],
    },
    {
        "id": "the_heist",
        "name": "The Heist",
        "description": "Char1 steals something, Char2 catches them, Char3 joins the chaos, Char4 ends up with the loot.",
        "scenes": [
            {
                "label": "1. The grab",
                "char_slot": 1,
                "start_prompt": "{char1} sneaking through dim trailer kitchen at night, hand reaching for an open cookie tin on the counter that's overflowing with cash. Single overhead bulb, deep shadows. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char1}, same kitchen. Now clutching a fistful of cash from the tin, eyes wide, frozen mid-motion as if hearing a noise. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} grabs cash from tin, freezes as light flickers on",
                "vo_line": "{char1} had a plan. {char1} always has a plan.",
            },
            {
                "label": "2. Caught red-handed",
                "char_slot": 2,
                "start_prompt": "{char2} in stained robe standing in kitchen doorway, hand on light switch, sleepy confused face. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2}, same doorway, but now eyes narrow, jaw clenched, pointing accusingly at someone off-camera. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2} flips light, eyes narrow, points accusingly",
                "vo_line": "{char2} wasn't supposed to wake up.",
            },
            {
                "label": "3. Chaos enters",
                "char_slot": 3,
                "start_prompt": "{char3} bursts into kitchen mid-yawn, hair messy, oversized t-shirt, holding a baseball bat at low ready. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, same kitchen, swinging the baseball bat in a wide arc, mouth open yelling. Motion blur on bat. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} swings baseball bat wildly, screams",
                "vo_line": "{char3} doesn't ask questions. {char3} swings.",
            },
            {
                "label": "4. Loot finder",
                "char_slot": 4,
                "start_prompt": "{char4} in adjacent room calmly stuffing wads of cash into a pillowcase, deadpan expression, completely ignoring the chaos. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4}, same room, now holding the bulging pillowcase over one shoulder, smirking at the camera as the chaos rages behind. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} hoists pillowcase of cash, smirks at camera",
                "vo_line": "Meanwhile {char4} took the whole tin. Episode two.",
            },
        ],
    },
    {
        "id": "the_repo_man",
        "name": "The Repo Man",
        "description": "Outside threat at the door — family scrambles, each reacts in character.",
        "scenes": [
            {
                "label": "1. The knock",
                "char_slot": 1,
                "start_prompt": "{char1} sitting on couch watching TV, distracted. Front door of trailer visible behind. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char1}, same couch, head turned sharply toward door, frozen in alarm as a fist visibly pounds the door from outside. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} turns sharply at loud knock, freezes in alarm",
                "vo_line": "{char1} knew that knock.",
            },
            {
                "label": "2. Hide the stash",
                "char_slot": 2,
                "start_prompt": "{char2} in panic mode in living room, arms full of beer cans and a small baggie. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2} stuffing beer cans and baggie under couch cushions in frantic motion, sweat on brow. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2} frantically stuffs contraband under couch cushions",
                "vo_line": "{char2} hid the evidence. Most of it.",
            },
            {
                "label": "3. Confrontation",
                "char_slot": 3,
                "start_prompt": "{char3} yanking the trailer door open, scowling, holding a frying pan as a weapon. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, same doorway, mid-swing of frying pan toward someone off-camera, pan blurred with motion. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} yanks door open, swings frying pan offscreen",
                "vo_line": "{char3} answered the door. {char3} always answers the door.",
            },
            {
                "label": "4. Aftermath",
                "char_slot": 4,
                "start_prompt": "{char4} stepping over an unconscious man in a uniform on the trailer floor, eating chips from a bag, completely unbothered. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4}, same scene, now leaning down to pick up the unconscious man's clipboard and wallet, smirking at camera. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} steps over unconscious body, picks up wallet, smirks",
                "vo_line": "{char4} took his wallet. Episode two tomorrow.",
            },
        ],
    },
    {
        "id": "the_check",
        "name": "The Stimulus Check",
        "description": "A windfall arrives. All 4 characters fight over it. Pure chaos.",
        "scenes": [
            {
                "label": "1. Discovery",
                "char_slot": 1,
                "start_prompt": "{char1} at rusty trailer mailbox, holding a fat government envelope, eyes wide with greed. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char1}, same mailbox, ripping the envelope open mid-motion, dollar signs of light glinting in eyes. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} rips envelope open, eyes light up with greed",
                "vo_line": "The check was here. {char1} got to it first.",
            },
            {
                "label": "2. Snatch",
                "char_slot": 2,
                "start_prompt": "{char2} bursting through screen door behind {char1}, hand outstretched. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2} mid-snatch, fingers wrapped around the envelope, leaning forward aggressively. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2} bursts out, snatches envelope mid-air",
                "vo_line": "{char2} had different plans for that money.",
            },
            {
                "label": "3. Violence",
                "char_slot": 3,
                "start_prompt": "{char3} mid-stride toward {char2}, holding a cane raised threateningly. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, mid-strike with cane, motion blur, mouth open in shout. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} swings cane, hits hard, shouts",
                "vo_line": "{char3} settled it the old fashioned way.",
            },
            {
                "label": "4. Already cashed",
                "char_slot": 4,
                "start_prompt": "{char4} on couch holding empty envelope, eating from a giant fast food bag, fresh receipts scattered. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4}, same couch, raises a milkshake to the camera in a toast, smirks. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} raises milkshake to camera, toasts, smirks",
                "vo_line": "But {char4} cashed it three hours ago. Episode two.",
            },
        ],
    },
    {
        "id": "the_date",
        "name": "The Date",
        "description": "Char1 brings someone home. Char2 grills them. Char3 attacks. Char4 ruins everything.",
        "scenes": [
            {
                "label": "1. Introduction",
                "char_slot": 1,
                "start_prompt": "{char1} standing in trailer doorway with a dressed-up date (man in cheap suit), beaming. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char1}, leading the date inside by the hand, looking back nervously. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} leads date inside, glances back nervously",
                "vo_line": "{char1} brought someone home. Big mistake.",
            },
            {
                "label": "2. Interrogation",
                "char_slot": 2,
                "start_prompt": "{char2} on couch staring at the date with arms crossed, beer in one hand, deeply suspicious. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2}, leaning forward aggressively, jabbing finger toward the camera-side date. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2} leans forward aggressively, jabs accusing finger",
                "vo_line": "{char2} had questions.",
            },
            {
                "label": "3. Attack",
                "char_slot": 3,
                "start_prompt": "{char3} entering room with shotgun in hands held at hip, calm expression. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, racks the shotgun loudly, eyes locked on the date. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} racks shotgun loudly, eyes lock on date",
                "vo_line": "{char3} had answers.",
            },
            {
                "label": "4. Ruin",
                "char_slot": 4,
                "start_prompt": "{char4} barging in eating an entire rotisserie chicken with bare hands, completely oblivious. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4}, taking a massive bite of chicken, grease dripping, locks eyes with the date and gives a thumbs up. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} bites chicken, grease drips, gives date a thumbs up",
                "vo_line": "{char4} approved. The date didn't make it. Ep two.",
            },
        ],
    },
    {
        "id": "the_cheating",
        "name": "The Cheating",
        "description": "Char1 catches Char2 with Char3. Char4 was the real player all along.",
        "scenes": [
            {
                "label": "1. The catch",
                "char_slot": 1,
                "start_prompt": "{char1} pushing open a bedroom door with one hand, expression shifting from confusion to horror. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char1} fully in doorway, mouth open in shock, eyes wide. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char1} pushes door open, mouth drops in horror",
                "vo_line": "{char1} thought it was just a hunch.",
            },
            {
                "label": "2. Caught",
                "char_slot": 2,
                "start_prompt": "{char2} on bed in compromising position, freezing as door opens. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char2}, scrambling to grab a sheet, panic on face. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char2} scrambles for sheet, panic across face",
                "vo_line": "{char2} got sloppy.",
            },
            {
                "label": "3. The other",
                "char_slot": 3,
                "start_prompt": "{char3} half-dressed in doorway behind {char2}, smirking knowingly. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char3}, lights cigarette calmly, blows smoke at camera. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char3} lights cigarette, blows smoke at camera",
                "vo_line": "{char3} had no regrets.",
            },
            {
                "label": "4. Revealed",
                "char_slot": 4,
                "start_prompt": "{char4} hiding in closet, peeking out, also half-dressed. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "end_prompt": "Same {char4} steps out of closet, raises hands in defeat, gives camera a sheepish smirk. Hyper-realistic, cinematic, 9:16, gritty film grain.",
                "motion_prompt": "{char4} steps out of closet, sheepish smirk to camera",
                "vo_line": "Plot twist: {char4} was in there too. Episode two.",
            },
        ],
    },
]


def get_template(template_id: str) -> dict | None:
    for t in TEMPLATES:
        if t["id"] == template_id:
            return t
    return None


def list_templates() -> list[dict]:
    """Return summary list (no scenes) for UI picker."""
    return [{"id": t["id"], "name": t["name"], "description": t["description"]}
            for t in TEMPLATES]


# Filler scenes injected to extend a template to 30s or 45s.
# Each is a generic reaction/cutaway/callback referencing an existing slot.
_FILLERS = [
    {  # close-up reaction
        "char_slot": 1,
        "start_prompt": "Extreme close-up of {char1}'s face, tight crop, frozen mid-thought, dim trailer interior lighting. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "end_prompt": "Same {char1}, same close-up, eyes flicker with realization, mouth slowly opens in shock. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "motion_prompt": "{char1} eyes flicker, mouth opens in dawning realization",
        "vo_line": "{char1} hadn't seen that coming.",
    },
    {  # walk-by cutaway
        "char_slot": 2,
        "start_prompt": "Wide shot of {char2} mid-stride entering the trailer hallway, hand on doorframe, cluttered floor of beer cans. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "end_prompt": "Same {char2}, same hallway, freezes mid-step, head turning sharply toward off-camera commotion. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "motion_prompt": "{char2} freezes mid-stride, head snaps toward chaos",
        "vo_line": "{char2} walked in at the worst possible moment.",
    },
    {  # bystander reaction
        "char_slot": 3,
        "start_prompt": "{char3} crouched behind a couch peeking over the cushions, eyes wide, holding a half-eaten sandwich. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "end_prompt": "Same {char3}, same hiding spot, slowly sinks back down behind couch, sandwich still in mouth. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "motion_prompt": "{char3} sinks back behind couch, sandwich still in mouth",
        "vo_line": "{char3} chose violence and a snack.",
    },
    {  # crash zoom
        "char_slot": 4,
        "start_prompt": "{char4} on the front porch of trailer, looking out across a junk-strewn yard, wide static frame. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "end_prompt": "Same {char4}, same porch, but camera is now in tight crash-zoom on her face, wicked smirk forming. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "motion_prompt": "Crash zoom into {char4}'s face, slow smirk forms",
        "vo_line": "{char4} had been waiting for this.",
    },
    {  # B-roll / detail shot
        "char_slot": 1,
        "start_prompt": "Detail shot: {char1}'s hand resting on a kitchen table next to a half-empty whiskey bottle and a crumpled court summons. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "end_prompt": "Same hand, same table, fingers tighten into a fist crumpling the summons further. Hyper-realistic, cinematic, 9:16, gritty film grain.",
        "motion_prompt": "{char1}'s hand slowly clenches into a fist over the summons",
        "vo_line": "Things were about to get worse.",
    },
]


def _pick_fillers(n: int, used_slots_in_order: list[int]) -> list[dict]:
    """Pick n filler scenes, prefer ones whose slot rotates through used slots."""
    if n <= 0:
        return []
    out = []
    rotation = used_slots_in_order or [1, 2, 3, 4]
    for i in range(n):
        # Cycle through rotation, find a filler matching that slot
        wanted_slot = rotation[i % len(rotation)]
        match = next((f for f in _FILLERS if f["char_slot"] == wanted_slot), None)
        if not match:
            match = _FILLERS[i % len(_FILLERS)]
        out.append(match)
    return out


def apply_template(template_id: str, char_ids: dict[int, int],
                   char_names: dict[int, str],
                   target_seconds: int = 20) -> dict:
    """Resolve a template into a concrete episode config.

    Args:
        template_id: e.g. 'the_reveal'
        char_ids: {1:12,2:13,3:14,4:15} (slot -> character id)
        char_names: {1:'Crystal', ...}
        target_seconds: 20 / 30 / 45 — base templates are 4 scenes × 5s = 20s.
            For 30s injects 2 filler scenes (1 after scene 1, 1 after scene 3).
            For 45s injects 5 fillers spread evenly.
    """
    t = get_template(template_id)
    if not t:
        raise ValueError(f"unknown template: {template_id}")

    def sub(s: str) -> str:
        for slot, name in char_names.items():
            s = s.replace("{char%d}" % slot, name)
        return s

    base_scenes = list(t["scenes"])
    used_slots = [sc["char_slot"] for sc in base_scenes]
    base_secs = len(base_scenes) * 5

    extra_secs = max(0, target_seconds - base_secs)
    n_fillers = extra_secs // 5
    fillers = _pick_fillers(n_fillers, used_slots)

    # Interleave fillers between base scenes
    final_seq: list[dict] = []
    if fillers:
        # Insert fillers at evenly-spaced positions between base scenes
        gap = max(1, len(base_scenes) // (len(fillers) + 1))
        fi = 0
        for idx, sc in enumerate(base_scenes):
            final_seq.append(sc)
            # Insert a filler after every `gap` base scenes (except after last)
            if (idx + 1) % gap == 0 and fi < len(fillers) and idx < len(base_scenes) - 1:
                final_seq.append(fillers[fi])
                fi += 1
        # Append any leftover fillers at end (before final cliffhanger)
        while fi < len(fillers):
            final_seq.insert(-1, fillers[fi])
            fi += 1
    else:
        final_seq = base_scenes

    scenes = []
    for sc in final_seq:
        slot = sc["char_slot"]
        scenes.append({
            "character_id": char_ids.get(slot),
            "image_source": "flux",
            "start_prompt": sub(sc["start_prompt"]),
            "end_prompt": sub(sc["end_prompt"]),
            "motion_prompt": sub(sc["motion_prompt"]),
            "vo_line": sub(sc["vo_line"]),
            "duration": 5,
        })
    return {"voice_id": None, "scenes": scenes,
            "target_seconds": target_seconds, "template_id": template_id}
