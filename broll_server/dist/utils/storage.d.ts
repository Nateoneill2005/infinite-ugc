/**
 * Supabase Storage Utility
 * Handles file uploads/downloads for cloud deployment
 */
/**
 * Check if we're using cloud storage
 */
export declare function isCloudStorage(): boolean;
/**
 * Upload a file to Supabase Storage
 * Returns the public URL
 */
export declare function uploadFile(localPath: string, remotePath: string): Promise<string>;
/**
 * Download a file from Supabase Storage to local temp
 */
export declare function downloadFile(remotePath: string, localPath: string): Promise<void>;
/**
 * Delete a file from Supabase Storage
 */
export declare function deleteFile(remotePath: string): Promise<void>;
/**
 * Get a signed URL for temporary access
 */
export declare function getSignedUrl(remotePath: string, expiresIn?: number): Promise<string>;
declare const _default: {
    uploadFile: typeof uploadFile;
    downloadFile: typeof downloadFile;
    deleteFile: typeof deleteFile;
    getSignedUrl: typeof getSignedUrl;
    isCloudStorage: typeof isCloudStorage;
};
export default _default;
//# sourceMappingURL=storage.d.ts.map