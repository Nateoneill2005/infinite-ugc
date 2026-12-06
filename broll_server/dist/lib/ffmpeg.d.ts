export interface VideoInfo {
    duration: number;
    width: number;
    height: number;
    codec: string;
    fps: number;
}
export declare function probeVideo(filepath: string): Promise<VideoInfo>;
export interface RenderOptions {
    clips: Array<{
        filepath: string;
        trimStart: number;
        trimEnd: number | null;
    }>;
    caption: {
        text: string;
        fontFamily: string;
        fontSize: number;
        fontColor: string;
        bgColor?: string;
        position: 'top' | 'center' | 'bottom';
    };
    outputPath: string;
    width?: number;
    height?: number;
}
export declare function renderVideo(options: RenderOptions): Promise<string>;
//# sourceMappingURL=ffmpeg.d.ts.map