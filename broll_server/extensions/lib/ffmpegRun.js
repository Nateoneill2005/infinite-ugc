'use strict';

const MIN_SEGMENT_SEC = 0.1;

/**
 * Clamp trim range to probed media duration. Prevents zero/negative duration filters.
 */
function normalizeTrimRange(trimStart, trimEnd, probedDuration, clipLabel) {
  const label = clipLabel || 'clip';
  const duration = Number(probedDuration);
  if (!Number.isFinite(duration) || duration <= 0) {
    throw new Error(
      `${label}: invalid or zero-duration video (probed ${probedDuration}s). Re-upload a valid MP4.`,
    );
  }

  let start = Number(trimStart);
  if (!Number.isFinite(start) || start < 0) start = 0;
  if (start >= duration) {
    throw new Error(
      `${label}: trim start (${start}s) is beyond clip length (${duration.toFixed(2)}s). Re-upload or reset trim.`,
    );
  }

  let end =
    trimEnd != null && Number.isFinite(Number(trimEnd)) ? Number(trimEnd) : duration;
  if (end > duration) end = duration;
  if (end <= start) {
    end = Math.min(duration, start + MIN_SEGMENT_SEC);
  }
  if (end - start < MIN_SEGMENT_SEC) {
    end = Math.min(duration, start + MIN_SEGMENT_SEC);
  }

  return { trimStart: start, trimEnd: end, duration: end - start };
}

function hasDecodableAudioStream(metadata) {
  const audio = metadata.streams?.find((s) => s.codec_type === 'audio');
  if (!audio) return false;
  if (!audio.codec_name || audio.codec_name === 'unknown') return false;
  return true;
}

function summarizeStderr(stderrLines) {
  const lines = (stderrLines || [])
    .map((l) => String(l).trim())
    .filter(Boolean);
  const interesting = lines.filter(
    (l) =>
      /error|invalid|failed|matches no streams|not found|cannot find|no such file|evaluating the expression|parsing filter/i.test(l),
  );
  const pick = interesting.length ? interesting : lines.slice(-6);
  return pick.slice(-4).join(' | ');
}

/**
 * Run fluent-ffmpeg command; reject with stderr excerpt on failure.
 */
function runFfmpegCommand(cmd) {
  const stderrLines = [];
  return new Promise((resolve, reject) => {
    cmd
      .on('stderr', (line) => {
        stderrLines.push(line);
      })
      .on('end', () => resolve())
      .on('error', (err) => {
        const summary = summarizeStderr(stderrLines);
        const base = err?.message || String(err);
        const detail = summary || base;
        const wrapped = new Error(
          summary ? `${base}\nFFmpeg: ${summary}` : base,
        );
        wrapped.ffmpegStderr = stderrLines.join('\n');
        wrapped.ffmpegSummary = summary;
        wrapped.cause = err;
        reject(wrapped);
      })
      .run();
  });
}

module.exports = {
  MIN_SEGMENT_SEC,
  normalizeTrimRange,
  hasDecodableAudioStream,
  summarizeStderr,
  runFfmpegCommand,
};

