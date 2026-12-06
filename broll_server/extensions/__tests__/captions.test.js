'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { sanitizeHookText, sanitizeHookList } = require('../lib/hookSanitizer');
const { buildCaptionUserPrompt, parseCaptionJson } = require('../lib/captionPrompt');
const { buildCaptionDrawtext } = require('../lib/snapchatRender');

test('sanitizeHookText strips em dashes and smart quotes', () => {
  const r = sanitizeHookText('wait\u2014what');
  assert.equal(r.ok, true);
  assert.equal(r.text, 'wait-what');
});

test('sanitizeHookText rejects corporate phrasing', () => {
  const r = sanitizeHookText('this is a game changer');
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'corporate phrasing');
});

test('sanitizeHookList partitions accepted and rejected', () => {
  const { accepted, rejected } = sanitizeHookList(['pov: ok', 'revolutionary product', '']);
  assert.deepEqual(accepted, ['pov: ok']);
  assert.equal(rejected.length, 2);
});

test('parseCaptionJson extracts captions array', () => {
  const raw = 'Here you go:\n{"captions":["pov: wait","ok but why"]}';
  assert.deepEqual(parseCaptionJson(raw), ['pov: wait', 'ok but why']);
});

test('buildCaptionUserPrompt includes scene and transcript', () => {
  const prompt = buildCaptionUserPrompt({
    count: 5,
    sceneDescription: 'woman laughing at phone',
    transcript: 'no way this works',
    hookBankSample: ['seed hook'],
  });
  assert.match(prompt, /woman laughing/);
  assert.match(prompt, /no way this works/);
  assert.match(prompt, /seed hook/);
});

test('buildCaptionDrawtext snapchat uses full-width black bar and white text', () => {
  const filter = buildCaptionDrawtext({ text: 'pov: test', style: 'snapchat', position: 'top' });
  assert.match(filter, /drawbox=x=0/);
  assert.match(filter, /y=ih\*0\.16/);
  assert.match(filter, /h=ih\*0\.10/);
  assert.match(filter, /w=iw/);
  assert.match(filter, /color=black@0\.58/);
  assert.match(filter, /fontcolor=white/);
  assert.doesNotMatch(filter, /#FFFC00/);
});

test('escapeDrawtext escapes commas for filtergraph', () => {
  const { escapeDrawtext } = require('../lib/snapchatRender');
  assert.equal(escapeDrawtext('wait, what'), 'wait\\, what');
});

test('buildCaptionDrawtext bold uses dark box', () => {
  const filter = buildCaptionDrawtext({ text: 'hello', style: 'bold', position: 'bottom' });
  assert.match(filter, /boxcolor=black@0.55/);
});


