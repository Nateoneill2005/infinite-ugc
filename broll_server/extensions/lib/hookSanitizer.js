'use strict';

/** Strip characters that look wrong in TikTok/IG/Snapchat overlays. */
function sanitizeHookText(raw) {
  if (!raw || typeof raw !== 'string') return { text: '', ok: false, reason: 'empty' };

  let text = raw
    .replace(/[\u2014\u2013\u2212]/g, '-') // em/en dash → hyphen
    .replace(/[\u2018\u2019\u201A\u201B]/g, "'")
    .replace(/[\u201C\u201D\u201E\u201F]/g, '"')
    .replace(/\u2026/g, '')
    .replace(/\.\.\./g, '')
    .replace(/\s+/g, ' ')
    .trim();

  if (text.length < 3) return { text: '', ok: false, reason: 'too short' };
  if (text.length > 120) return { text: '', ok: false, reason: 'too long' };

  const banned = [
    /\bgame[- ]?changer\b/i,
    /\brevolutionary\b/i,
    /\bunlock your\b/i,
    /\btransformative\b/i,
    /\bdiscover the power\b/i,
    /\bseamless(?:ly)?\b/i,
    /\bexciting times\b/i,
  ];
  for (const re of banned) {
    if (re.test(text)) return { text: '', ok: false, reason: 'corporate phrasing' };
  }

  return { text, ok: true };
}

function sanitizeHookList(lines) {
  const accepted = [];
  const rejected = [];
  for (const raw of lines) {
    const result = sanitizeHookText(raw);
    if (result.ok) accepted.push(result.text);
    else rejected.push({ raw, reason: result.reason });
  }
  return { accepted, rejected };
}

module.exports = { sanitizeHookText, sanitizeHookList };
