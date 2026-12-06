'use strict';

const SNAPCHAT_SYSTEM = `You write Snapchat-style hook captions for short-form vertical video (TikTok/Reels).
Rules:
- 4-12 words per caption. Lowercase unless it's a name or "POV".
- Sound like a real person reacting, not an ad. No corporate hype.
- Match what's visibly happening in the clip when scene context is provided.
- Use 0-1 emoji max (💀 😭 🔥) — only if it fits naturally.
- Never use em dashes, ellipses, or "game changer" / "revolutionary" language.
- Return ONLY valid JSON: {"captions":["...","..."]} with 3-5 unique strings.`;

function buildCaptionUserPrompt({ count, sceneDescription, transcript, hookBankSample, brief, avoid = [] }) {
  const parts = [`Generate ${count} Snapchat-style hook captions.`];
  if (brief) parts.push(`Brand/context: ${brief}`);
  if (sceneDescription) parts.push(`What happens in the clip: ${sceneDescription}`);
  if (transcript) parts.push(`Spoken audio (if any): ${transcript.slice(0, 400)}`);
  if (hookBankSample?.length) {
    parts.push(`Tone reference hooks (don't copy verbatim):\n- ${hookBankSample.slice(0, 5).join('\n- ')}`);
  }
  if (avoid.length) parts.push(`Avoid repeating these:\n- ${avoid.join('\n- ')}`);
  parts.push(`Examples of the vibe: "pov: you finally tried it", "why did nobody tell me this", "ok but watch his face"`);
  return parts.join('\n\n');
}

function parseCaptionJson(raw) {
  if (!raw) return [];
  const match = raw.match(/\{[\s\S]*\}/);
  if (!match) return [];
  try {
    const parsed = JSON.parse(match[0]);
    const list = parsed.captions || parsed.hooks || parsed.suggestions || [];
    return Array.isArray(list) ? list.filter((s) => typeof s === 'string') : [];
  } catch {
    const arrMatch = raw.match(/\[[\s\S]*\]/);
    if (arrMatch) {
      try {
        const arr = JSON.parse(arrMatch[0]);
        return Array.isArray(arr) ? arr.filter((s) => typeof s === 'string') : [];
      } catch {
        return [];
      }
    }
    return [];
  }
}

module.exports = { SNAPCHAT_SYSTEM, buildCaptionUserPrompt, parseCaptionJson };
