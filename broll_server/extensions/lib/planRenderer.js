'use strict';

const path = require('path');
const fs = require('fs/promises');
const ffmpeg = require('fluent-ffmpeg');
const { buildCaptionDrawtext } = require('./snapchatRender');
const {
  normalizeTrimRange,
  hasDecodableAudioStream,
  runFfmpegCommand,
} = require('./ffmpegRun');

const WIDTH = 1080;
const HEIGHT = 1920;
const AUDIO_RATE = 44100;

function probeMedia(filepath) {
  return new Promise((resolve, reject) => {
    ffmpeg.ffprobe(filepath, (err, metadata) => {
      if (err) {
        return reject(
          new Error(`Cannot read video file (${path.basename(filepath)}): ${err.message}`),
        );
      }
      const vs = metadata.streams.find((s) => s.codec_type === 'video');
      if (!vs) return reject(new Error(`No video stream in ${path.basename(filepath)}`));
      const duration = metadata.format.duration || vs.duration || 0;
      resolve({
        duration,
        width: vs.width || 0,
        height: vs.height || 0,
        hasAudio: hasDecodableAudioStream(metadata),
      });
    });
  });
}

function segmentFilterVideo(inputIndex, trimStart, trimEnd, label) {
  const dur = trimEnd - trimStart;
  let chain = `[${inputIndex}:v]trim=start=${trimStart}`;
  chain += `:duration=${dur},setpts=PTS-STARTPTS,`;
  chain += `scale=${WIDTH}:${HEIGHT}:force_original_aspect_ratio=decrease,`;
  chain += `pad=${WIDTH}:${HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[${label}]`;
  return chain;
}

function segmentFilterAudio(inputIndex, trimStart, trimEnd, label) {
  const dur = trimEnd - trimStart;
  let chain = `[${inputIndex}:a]atrim=start=${trimStart}:duration=${dur},asetpts=PTS-STARTPTS,`;
  chain += `aformat=sample_rates=${AUDIO_RATE}:channel_layouts=stereo[${label}]`;
  return chain;
}

function silentAudioFilter(durationSec, label) {
  return (
    `anullsrc=r=${AUDIO_RATE}:cl=stereo,atrim=duration=${durationSec},` +
    `asetpts=PTS-STARTPTS,` +
    `aformat=sample_rates=${AUDIO_RATE}:channel_layouts=stereo[${label}]`
  );
}

async function buildSegments(plan, clipMap) {
  const segments = [];
  for (const pc of plan.clips) {
    const clip = clipMap.get(pc.clipId);
    if (!clip) throw new Error(`Clip not found: ${pc.clipId}`);
    const info = await probeMedia(clip.filepath);
    const rawStart = pc.startSec ?? clip.trimStart ?? 0;
    const rawEnd = pc.endSec ?? clip.trimEnd ?? info.duration;
    const label = `${clip.type || 'clip'} (${clip.id.slice(0, 8)})`;
    const { trimStart, trimEnd, duration } = normalizeTrimRange(
      rawStart,
      rawEnd,
      info.duration,
      label,
    );
    segments.push({
      filepath: clip.filepath,
      trimStart,
      trimEnd,
      duration,
      hasAudio: info.hasAudio,
      clipId: pc.clipId,
      type: clip.type,
    });
  }
  return segments;
}

/**
 * Render an edit plan: concat hook + broll(s) + cta with source audio preserved.
 */
async function renderEditPlan({ plan, clipMap, outputPath, introPath, outroPath }) {
  const segments = await buildSegments(plan, clipMap);

  const hookCaption = plan.hookCaption || plan.captions?.[0]?.text || '';
  const captionMeta = plan.captions?.[0] || {
    text: hookCaption,
    style: 'snapchat',
    position: 'top',
    startSec: 0,
    durationSec: 2.5,
  };

  await fs.mkdir(path.dirname(outputPath), { recursive: true });

  let cmd = ffmpeg();
  let inputIdx = 0;
  const inputLabels = [];

  for (const seg of segments) {
    cmd = cmd.input(seg.filepath);
    inputLabels.push({ idx: inputIdx++, seg });
  }
  void introPath;
  void outroPath;

  const filters = [];
  const videoLabels = [];
  const audioLabels = [];

  inputLabels.forEach(({ idx, seg }, i) => {
    const vLbl = `v${i}`;
    const aLbl = `a${i}`;
    filters.push(segmentFilterVideo(idx, seg.trimStart, seg.trimEnd, vLbl));
    if (seg.hasAudio) {
      filters.push(segmentFilterAudio(idx, seg.trimStart, seg.trimEnd, aLbl));
    } else {
      filters.push(silentAudioFilter(seg.duration, aLbl));
    }
    videoLabels.push(`[${vLbl}]`);
    audioLabels.push(`[${aLbl}]`);
  });

  const n = videoLabels.length;
  const concatInputs = videoLabels.map((v, i) => `${v}${audioLabels[i]}`).join('');
  filters.push(`${concatInputs}concat=n=${n}:v=1:a=1[vconcat][aconcat]`);

  if (hookCaption) {
    const dt = buildCaptionDrawtext({
      text: hookCaption,
      style: captionMeta.style || 'snapchat',
      position: captionMeta.position || 'top',
      fontSize: 44,
    });
    filters.push(`[vconcat]${dt}[vout]`);
  } else {
    filters.push('[vconcat]null[vout]');
  }

  cmd
    .complexFilter(filters.join(';'))
    .outputOptions([
      '-map',
      '[vout]',
      '-map',
      '[aconcat]',
      '-c:v',
      'libx264',
      '-preset',
      'fast',
      '-crf',
      '20',
      '-pix_fmt',
      'yuv420p',
      '-c:a',
      'aac',
      '-b:a',
      '192k',
      '-ar',
      String(AUDIO_RATE),
      '-ac',
      '2',
    ])
    .output(outputPath);

  await runFfmpegCommand(cmd);
  return outputPath;
}

/** Simple legacy render: concat all clips + single caption, with audio. */
async function renderSimpleConcat({ clips, caption, outputPath }) {
  await fs.mkdir(path.dirname(outputPath), { recursive: true });

  const metas = [];
  for (const c of clips) {
    const info = await probeMedia(c.filepath);
    const { trimStart, trimEnd, duration } = normalizeTrimRange(
      c.trimStart ?? 0,
      c.trimEnd ?? info.duration,
      info.duration,
      c.id || path.basename(c.filepath),
    );
    metas.push({
      ...c,
      trimStart,
      trimEnd,
      duration,
      hasAudio: info.hasAudio,
    });
  }

  let cmd = ffmpeg();
  metas.forEach((c) => {
    cmd = cmd.input(c.filepath);
  });

  const filters = [];
  const videoLabels = [];
  const audioLabels = [];

  metas.forEach((c, i) => {
    const vLbl = `v${i}`;
    const aLbl = `a${i}`;
    filters.push(
      `[${i}:v]scale=${WIDTH}:${HEIGHT}:force_original_aspect_ratio=decrease,` +
        `pad=${WIDTH}:${HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[${vLbl}]`,
    );
    if (c.hasAudio) {
      filters.push(segmentFilterAudio(i, c.trimStart, c.trimEnd, aLbl));
    } else {
      filters.push(silentAudioFilter(c.duration, aLbl));
    }
    videoLabels.push(`[${vLbl}]`);
    audioLabels.push(`[${aLbl}]`);
  });

  const n = metas.length;
  const concatInputs = videoLabels.map((v, idx) => `${v}${audioLabels[idx]}`).join('');
  filters.push(`${concatInputs}concat=n=${n}:v=1:a=1[vconcat][aconcat]`);

  const dt = buildCaptionDrawtext({
    text: caption.text,
    style: caption.style || 'snapchat',
    position: caption.position || 'top',
    fontSize: caption.fontSize || 44,
    fontColor: caption.fontColor,
  });
  filters.push(`[vconcat]${dt}[vout]`);

  cmd
    .complexFilter(filters.join(';'))
    .outputOptions([
      '-map',
      '[vout]',
      '-map',
      '[aconcat]',
      '-c:v',
      'libx264',
      '-preset',
      'fast',
      '-crf',
      '23',
      '-pix_fmt',
      'yuv420p',
      '-c:a',
      'aac',
      '-b:a',
      '192k',
    ])
    .output(outputPath);

  await runFfmpegCommand(cmd);
  return outputPath;
}

module.exports = { renderEditPlan, renderSimpleConcat, probeMedia };
