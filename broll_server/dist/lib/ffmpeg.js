"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.probeVideo = probeVideo;
exports.renderVideo = renderVideo;
const fluent_ffmpeg_1 = __importDefault(require("fluent-ffmpeg"));
const path_1 = __importDefault(require("path"));
function probeVideo(filepath) {
    return new Promise((resolve, reject) => {
        fluent_ffmpeg_1.default.ffprobe(filepath, (err, metadata) => {
            if (err) {
                reject(err);
                return;
            }
            const videoStream = metadata.streams.find(s => s.codec_type === 'video');
            if (!videoStream) {
                reject(new Error('No video stream found'));
                return;
            }
            const fps = videoStream.r_frame_rate
                ? eval(videoStream.r_frame_rate)
                : 30;
            resolve({
                duration: metadata.format.duration || 0,
                width: videoStream.width || 0,
                height: videoStream.height || 0,
                codec: videoStream.codec_name || 'unknown',
                fps: fps
            });
        });
    });
}
function renderVideo(options) {
    return new Promise((resolve, reject) => {
        const { clips, caption, outputPath, width = 1080, height = 1920 } = options;
        if (clips.length === 0) {
            reject(new Error('No clips provided'));
            return;
        }
        // Build FFmpeg command
        let command = (0, fluent_ffmpeg_1.default)();
        // Add all input clips
        clips.forEach(clip => {
            command = command.input(clip.filepath);
            if (clip.trimStart > 0) {
                command = command.seekInput(clip.trimStart);
            }
            if (clip.trimEnd !== null) {
                command = command.duration(clip.trimEnd - clip.trimStart);
            }
        });
        // Build filter complex for scaling, padding, and concatenation
        const filterInputs = [];
        clips.forEach((_, i) => {
            filterInputs.push(`[${i}:v]scale=${width}:${height}:force_original_aspect_ratio=decrease,` +
                `pad=${width}:${height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[v${i}]`);
        });
        // Concatenate all scaled videos
        const concatInputs = clips.map((_, i) => `[v${i}]`).join('');
        filterInputs.push(`${concatInputs}concat=n=${clips.length}:v=1:a=0[vconcat]`);
        // Calculate caption Y position
        let yPosition;
        switch (caption.position) {
            case 'top':
                yPosition = 'h*0.12';
                break;
            case 'bottom':
                yPosition = 'h*0.85';
                break;
            default:
                yPosition = '(h-text_h)/2';
        }
        // Font path - use bundled font or system font
        const fontPath = path_1.default.join(__dirname, '../../fonts/Inter-Bold.ttf');
        // Add caption with drawtext filter
        let drawtextFilter = `[vconcat]drawtext=text='${caption.text.replace(/'/g, "\\'")}':` +
            `fontfile='${fontPath.replace(/\\/g, '/')}':` +
            `fontsize=${caption.fontSize}:` +
            `fontcolor=${caption.fontColor}:` +
            `x=(w-text_w)/2:` +
            `y=${yPosition}`;
        // Add background box if specified
        if (caption.bgColor) {
            drawtextFilter += `:box=1:boxcolor=${caption.bgColor}:boxborderw=10`;
        }
        drawtextFilter += '[vout]';
        filterInputs.push(drawtextFilter);
        command
            .complexFilter(filterInputs.join(';'))
            .outputOptions([
            '-map', '[vout]',
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '23',
            '-pix_fmt', 'yuv420p'
        ])
            .output(outputPath)
            .on('start', (cmd) => {
            console.log('FFmpeg started:', cmd);
        })
            .on('progress', (progress) => {
            console.log(`Rendering: ${Math.round(progress.percent || 0)}%`);
        })
            .on('end', () => {
            console.log('Render complete:', outputPath);
            resolve(outputPath);
        })
            .on('error', (err) => {
            console.error('FFmpeg error:', err);
            reject(err);
        })
            .run();
    });
}
//# sourceMappingURL=ffmpeg.js.map