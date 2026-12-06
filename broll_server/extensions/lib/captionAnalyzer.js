'use strict';

const fs = require('fs/promises');
const path = require('path');
const { execFile } = require('child_process');
const { promisify } = require('util');
const execFileAsync = promisify(execFile);
const { chatCompletion, visionCompletion } = require('./llmClient');
const { SNAPCHAT_SYSTEM, buildCaptionUserPrompt, parseCaptionJson } = require('./captionPrompt');
const { sanitizeHookList } = require('./hookSanitizer');

async function extractFrame(videoPath, outPath, timestampSec = 1) {
  await fs.mkdir(path.dirname(outPath), { recursive: true });
  await execFileAsync(
    'ffmpeg',
    ['-y', '-ss', String(timestampSec), '-i', videoPath, '-frames:v', '1', '-q:v', '2', outPath],
    { timeout: 60000 },
  );
  return outPath;
}

async function extractAudioSnippet(videoPath, outPath, maxSec = 8) {
  try {
    await execFileAsync(
      'ffmpeg',
      ['-y', '-i', videoPath, '-t', String(maxSec), '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1', outPath],
      { timeout: 60000 },
    );
    return outPath;
  } catch {
    return null;
  }
}

async function transcribeWithWhisper(audioPath) {
  const openaiKey = process.env.OPENAI_API_KEY;
  if (!openaiKey) return null;
  try {
    const buffer = await fs.readFile(audioPath);
    const form = new FormData();
    form.append('file', new Blob([buffer], { type: 'audio/wav' }), 'clip.wav');
    form.append('model', 'whisper-1');
    const res = await fetch('https://api.openai.com/v1/audio/transcriptions', {
      method: 'POST',
      headers: { Authorization: `Bearer ${openaiKey}` },
      body: form,
    });
    if (!res.ok) return null;
    const data = await res.json();
    return data.text || null;
  } catch {
    return null;
  }
}

async function describeFrameImage(imagePath) {
  const buf = await fs.readFile(imagePath);
  const b64 = buf.toString('base64');
  const { text } = await visionCompletion({
    system: 'Describe this video frame in 1-2 short sentences for a video editor. Focus on action, emotion, setting.',
    userText: 'What is happening in this frame?',
    imageBase64: b64,
  });
  return text.trim();
}

/**
 * Analyze a clip and return Snapchat-style hook caption suggestions.
 */
async function analyzeClipForCaptions({
  videoPath,
  count = 5,
  brief,
  hookBankSample = [],
  avoid = [],
  workDir,
}) {
  const tmpDir = workDir || path.join(path.dirname(videoPath), '.caption-analysis');
  await fs.mkdir(tmpDir, { recursive: true });

  let sceneDescription = '';
  let frameB64 = null;
  const framePath = path.join(tmpDir, `frame-${Date.now()}.jpg`);
  try {
    await extractFrame(videoPath, framePath, 0.8);
    sceneDescription = await describeFrameImage(framePath);
    const frameBuf = await fs.readFile(framePath);
    frameB64 = frameBuf.toString('base64');
  } catch (err) {
    console.warn('Frame extract/vision skipped:', err.message);
  } finally {
    await fs.unlink(framePath).catch(() => {});
  }

  let transcript = null;
  const audioPath = path.join(tmpDir, `audio-${Date.now()}.wav`);
  const audioFile = await extractAudioSnippet(videoPath, audioPath);
  if (audioFile) {
    transcript = await transcribeWithWhisper(audioPath);
    await fs.unlink(audioPath).catch(() => {});
  }

  const userPrompt = buildCaptionUserPrompt({
    count,
    sceneDescription,
    transcript,
    hookBankSample,
    brief,
    avoid,
  });

  let rawCaptions = [];
  let model = 'fallback';
  try {
    if (frameB64) {
      const { text, model: m } = await visionCompletion({
        system: SNAPCHAT_SYSTEM,
        userText: userPrompt,
        imageBase64: frameB64,
      });
      rawCaptions = parseCaptionJson(text);
      model = m;
    }
    if (rawCaptions.length === 0) {
      const { text, model: m } = await chatCompletion({
        system: SNAPCHAT_SYSTEM,
        user: userPrompt,
      });
      rawCaptions = parseCaptionJson(text);
      model = m;
    }
  } catch (err) {
    console.error('Caption LLM failed:', err.message);
    rawCaptions = [
      'pov: you finally tried it',
      'why did nobody tell me this',
      'ok wait watch',
      'not me finding this at 2am',
      'this is actually insane',
    ].slice(0, count);
    model = 'template-fallback';
  }

  const { accepted, rejected } = sanitizeHookList(rawCaptions);
  const unique = [...new Set(accepted)].slice(0, count);

  return {
    captions: unique,
    rejected,
    model,
    sceneDescription,
    transcript,
  };
}

module.exports = { analyzeClipForCaptions, extractFrame };
