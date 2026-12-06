'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {
  normalizeTrimRange,
  hasDecodableAudioStream,
  summarizeStderr,
} = require('../lib/ffmpegRun');

test('normalizeTrimRange clamps end to probed duration', () => {
  const r = normalizeTrimRange(0, 99, 12.5, 'hook');
  assert.equal(r.trimStart, 0);
  assert.equal(r.trimEnd, 12.5);
  assert.equal(r.duration, 12.5);
});

test('normalizeTrimRange rejects zero-duration probe', () => {
  assert.throws(
    () => normalizeTrimRange(0, 5, 0, 'broll'),
    /zero-duration/,
  );
});

test('normalizeTrimRange rejects trim start beyond file', () => {
  assert.throws(
    () => normalizeTrimRange(20, 25, 10, 'cta'),
    /beyond clip length/,
  );
});

test('hasDecodableAudioStream requires codec_name', () => {
  assert.equal(
    hasDecodableAudioStream({
      streams: [{ codec_type: 'audio', codec_name: 'aac' }],
    }),
    true,
  );
  assert.equal(
    hasDecodableAudioStream({
      streams: [{ codec_type: 'audio', codec_name: 'unknown' }],
    }),
    false,
  );
  assert.equal(hasDecodableAudioStream({ streams: [] }), false);
});

test('summarizeStderr picks error lines', () => {
  const s = summarizeStderr([
    'ffmpeg version 6',
    "Stream specifier ':a' matches no streams.",
    'Error binding filtergraph',
  ]);
  assert.match(s, /matches no streams/);
});
