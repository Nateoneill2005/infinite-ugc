'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const {
  clipDiskFilename,
  clipRelPath,
  clipAbsPath,
} = require('../lib/clipStorage');

test('clipRelPath builds storage-relative path', () => {
  assert.equal(
    clipRelPath('avatar-1', 'abc.mp4'),
    'clips/avatar-1/abc.mp4',
  );
});

test('clipDiskFilename prefers basename from filepath', () => {
  const clip = {
    id: 'c1',
    avatarId: 'a1',
    filename: 'My Upload.mp4',
    filepath: 'clips/a1/9f2c1b0a-uuid.mp4',
  };
  assert.equal(clipDiskFilename(clip), '9f2c1b0a-uuid.mp4');
});

test('clipAbsPath resolves relative filepath under storage root', () => {
  const rel = clipRelPath('a1', 'file.mp4');
  const abs = clipAbsPath(rel, 'a1', 'file.mp4');
  assert.ok(abs.endsWith(path.join('storage', 'clips', 'a1', 'file.mp4')));
});
