'use strict';

const fs = require('fs');
const path = require('path');

const FONT_CANDIDATES = [
  path.join(__dirname, '../../fonts/Inter-Bold.ttf'),
  'C:/Windows/Fonts/segoeuib.ttf',
  'C:/Windows/Fonts/arialbd.ttf',
  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
  '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
  '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
];

function escapeDrawtext(text) {
  return text
    .replace(/\\/g, '\\\\\\\\')
    .replace(/:/g, '\\:')
    .replace(/,/g, '\\,')
    .replace(/;/g, '\\;')
    .replace(/'/g, "\\'")
    .replace(/%/g, '\\%');
}

function escapeFontPath(fontPath) {
  return fontPath.replace(/\\/g, '/').replace(/:/g, '\\:');
}

function resolveFontPath() {
  for (const candidate of FONT_CANDIDATES) {
    try {
      if (fs.existsSync(candidate)) {
        return candidate.replace(/\\/g, '/');
      }
    } catch {
      /* skip */
    }
  }
  return null;
}

function fontfileClause() {
  const fontPath = resolveFontPath();
  if (!fontPath) return '';
  return `:fontfile='${escapeFontPath(fontPath)}'`;
}

const TEXT_BAR_HEIGHT = 'h*0.10';
const BOX_BAR_HEIGHT = 'ih*0.10';

function captionBarGeometry(position) {
  switch (position) {
    case 'top':
      return {
        barYBox: 'ih*0.16',
        barHBox: BOX_BAR_HEIGHT,
        textY: `h*0.16+(${TEXT_BAR_HEIGHT}-text_h)/2`,
      };
    case 'bottom':
      return {
        barYBox: 'ih*0.76',
        barHBox: BOX_BAR_HEIGHT,
        textY: `h*0.76+(${TEXT_BAR_HEIGHT}-text_h)/2`,
      };
    default:
      return {
        barYBox: `(ih-${BOX_BAR_HEIGHT})/2`,
        barHBox: BOX_BAR_HEIGHT,
        textY: '(h-text_h)/2',
      };
  }
}

function captionYPosition(position) {
  return captionBarGeometry(position).textY;
}

function buildSnapchatFilters(caption) {
  const text = escapeDrawtext(caption.text || '');
  const position = caption.position || 'top';
  const fontSize = caption.fontSize || 42;
  const { barYBox, barHBox, textY } = captionBarGeometry(position);
  const font = fontfileClause();

  const drawbox =
    `drawbox=x=0:y=${barYBox}:w=iw:h=${barHBox}:color=black@0.58:t=fill`;
  const drawtext =
    `drawtext=text='${text}'${font}` +
    `:fontsize=${fontSize}` +
    `:fontcolor=white` +
    `:x=(w-text_w)/2:y=${textY}`;

  return `${drawbox},${drawtext}`;
}

function boldTextY(position) {
  switch (position) {
    case 'top':
      return 'h*0.08';
    case 'bottom':
      return 'h*0.85';
    default:
      return '(h-text_h)/2';
  }
}

function buildBoldDrawtext(caption) {
  const text = escapeDrawtext(caption.text || '');
  const position = caption.position || 'top';
  const y = boldTextY(position);

  return (
    `drawtext=text='${text}'${fontfileClause()}` +
    `:fontsize=${caption.fontSize || 48}` +
    `:fontcolor=${caption.fontColor || 'white'}` +
    `:x=(w-text_w)/2:y=${y}` +
    `:box=1:boxcolor=black@0.55:boxborderw=12`
  );
}

function buildCaptionDrawtext(caption) {
  const style = caption.style || 'snapchat';
  if (style === 'snapchat') {
    return buildSnapchatFilters(caption);
  }
  return buildBoldDrawtext(caption);
}

module.exports = {
  escapeDrawtext,
  escapeFontPath,
  buildCaptionDrawtext,
  buildSnapchatFilters,
  captionYPosition,
  captionBarGeometry,
  resolveFontPath,
};
