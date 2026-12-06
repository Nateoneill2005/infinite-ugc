'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { clipSegmentDuration, buildPlanFromCombo } = require('../lib/batchPlanner');

test('clipSegmentDuration uses full trim range from upload', () => {
  const seg = clipSegmentDuration({
    trimStart: 0,
    trimEnd: 18.5,
    duration: 18.5,
  });
  assert.equal(seg.startSec, 0);
  assert.equal(seg.endSec, 18.5);
  assert.equal(seg.durationSec, 18.5);
});

test('clipSegmentDuration respects trimStart and trimEnd', () => {
  const seg = clipSegmentDuration({
    trimStart: 2,
    trimEnd: 12,
    duration: 20,
  });
  assert.equal(seg.startSec, 2);
  assert.equal(seg.endSec, 12);
  assert.equal(seg.durationSec, 10);
});

test('buildPlanFromCombo does not cap hook/broll/cta to short defaults', () => {
  const plan = buildPlanFromCombo(
    {
      hook: { id: 'h1', trimStart: 0, trimEnd: 8, duration: 8 },
      brolls: [{ id: 'b1', trimStart: 0, trimEnd: 15, duration: 15 }],
      cta: { id: 'c1', trimStart: 0, trimEnd: 6, duration: 6 },
    },
    'pov: test',
  );
  assert.equal(plan.clips[0].endSec, 8);
  assert.equal(plan.clips[1].endSec, 15);
  assert.equal(plan.clips[2].endSec, 6);
  assert.equal(plan.totalDurationSec, 29);
  assert.equal(plan.captions[0].durationSec, 8);
});
