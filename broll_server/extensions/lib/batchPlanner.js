'use strict';

const { analyzeClipForCaptions } = require('./captionAnalyzer');
const { ensureClipOnDisk } = require('./clipStorage');

function slugify(name) {
  return (name || 'group')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 48);
}

/** Compatible broll×cta pairs respecting clipGroupId rules. */
function buildCombos(hookClips, brollClips, ctaClips, brollsPerVideo = 1) {
  const combos = [];
  const bpv = Math.max(1, Math.min(3, brollsPerVideo));

  function brollCompatible(b, c) {
    if (!b.clipGroupId && !c.clipGroupId) return true;
    if (!b.clipGroupId || !c.clipGroupId) return true;
    return b.clipGroupId === c.clipGroupId;
  }

  function brollSequences(clips, n) {
    if (n === 1) return clips.map((c) => [c]);
    const out = [];
    for (let i = 0; i < clips.length; i++) {
      for (let j = 0; j < clips.length; j++) {
        if (n === 2) out.push([clips[i], clips[j]]);
        else if (n === 3) {
          for (let k = 0; k < clips.length; k++) {
            out.push([clips[i], clips[j], clips[k]]);
          }
        }
      }
    }
    return out;
  }

  const brollSeqs = brollSequences(brollClips, bpv);

  for (const hook of hookClips) {
    for (const brollSeq of brollSeqs) {
      for (const cta of ctaClips) {
        if (brollSeq.every((b) => brollCompatible(b, cta))) {
          combos.push({ hook, brolls: brollSeq, cta });
        }
      }
    }
  }
  return combos;
}

/** Seconds to use in the edit plan — full trim range, not short-form caps. */
function clipSegmentDuration(clip) {
  const start = clip.trimStart || 0;
  const end =
    clip.trimEnd != null
      ? clip.trimEnd
      : clip.duration != null && clip.duration > 0
        ? clip.duration
        : null;
  if (end == null) return { startSec: start, endSec: null, durationSec: null };
  return {
    startSec: start,
    endSec: end,
    durationSec: Math.max(0.1, end - start),
  };
}

function buildPlanFromCombo({ hook, brolls, cta }, hookCaption, reasoning) {
  const planClips = [];
  let t = 0;
  let hookSegmentDur = null;

  const addClip = (clip, isHook = false) => {
    const { startSec, endSec, durationSec } = clipSegmentDuration(clip);
    const entry = { clipId: clip.id, startSec, trackIndex: 0 };
    if (endSec != null) entry.endSec = endSec;
    planClips.push(entry);
    if (durationSec != null) {
      t += durationSec;
      if (isHook) hookSegmentDur = durationSec;
    }
  };

  addClip(hook, true);
  for (const b of brolls) addClip(b);
  addClip(cta);

  const captionDuration = hookSegmentDur ?? (t > 0 ? t : 2.5);

  return {
    hookCaption,
    totalDurationSec: t,
    clips: planClips,
    captions: [
      {
        text: hookCaption,
        startSec: 0,
        durationSec: captionDuration,
        position: 'top',
        emphasize: true,
        style: 'snapchat',
      },
    ],
    musicMood: 'energetic',
    reasoning:
      reasoning ||
      'Batch combo: hook + b-roll + CTA (full clip length) with Snapchat hook overlay.',
    captionAlternatives: [],
  };
}

/**
 * Pick or generate hook caption for a combo.
 * Priority: hookBank rotation > video analysis > template.
 */
async function resolveHookCaption({
  hookClip,
  hookBankEntries,
  comboIndex,
  analyzeVideos,
  brief,
  captionVariantsPerVideo = 1,
}) {
  const alternatives = [];

  if (hookBankEntries?.length) {
    const base = hookBankEntries[comboIndex % hookBankEntries.length].text;
    alternatives.push(base);
    if (captionVariantsPerVideo > 1 && hookBankEntries.length > 1) {
      for (let i = 1; i < captionVariantsPerVideo && i < hookBankEntries.length; i++) {
        alternatives.push(hookBankEntries[(comboIndex + i) % hookBankEntries.length].text);
      }
    }
  }

  if (analyzeVideos && hookClip?.filepath) {
    try {
      const localPath = await ensureClipOnDisk(hookClip);
      const analyzed = await analyzeClipForCaptions({
        videoPath: localPath,
        count: Math.max(3, captionVariantsPerVideo),
        brief,
        hookBankSample: alternatives.length ? alternatives : hookBankEntries?.map((h) => h.text),
        avoid: alternatives,
      });
      if (analyzed.captions.length) {
        if (!alternatives.length) alternatives.push(analyzed.captions[0]);
        for (const c of analyzed.captions) {
          if (!alternatives.includes(c)) alternatives.push(c);
        }
      }
    } catch (err) {
      console.warn('Video caption analysis failed:', err.message);
    }
  }

  if (!alternatives.length) {
    alternatives.push('pov: you need to see this', 'ok wait', 'why is nobody talking about this');
  }

  return {
    hookCaption: alternatives[0],
    captionAlternatives: alternatives.slice(0, Math.max(5, captionVariantsPerVideo)),
  };
}

module.exports = {
  slugify,
  buildCombos,
  buildPlanFromCombo,
  clipSegmentDuration,
  resolveHookCaption,
};
