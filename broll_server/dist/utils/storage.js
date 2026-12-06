"use strict";
/**
 * Supabase Storage Utility
 * Handles file uploads/downloads for cloud deployment
 */
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.isCloudStorage = isCloudStorage;
exports.uploadFile = uploadFile;
exports.downloadFile = downloadFile;
exports.deleteFile = deleteFile;
exports.getSignedUrl = getSignedUrl;
const supabase_js_1 = require("@supabase/supabase-js");
const fs_1 = __importDefault(require("fs"));
const path_1 = __importDefault(require("path"));
const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseKey = process.env.SUPABASE_SERVICE_KEY || '';
const supabase = supabaseUrl && supabaseKey
    ? (0, supabase_js_1.createClient)(supabaseUrl, supabaseKey)
    : null;
// Infinite UGC main app uses uploads/output/avatars — not a separate "videos" bucket.
const BUCKET_NAME = process.env.BROLL_STORAGE_BUCKET || 'uploads';
/**
 * Check if we're using cloud storage
 */
function isCloudStorage() {
    return !!supabase;
}
/**
 * Upload a file to Supabase Storage
 * Returns the public URL
 */
async function uploadFile(localPath, remotePath) {
    if (!supabase) {
        // Local mode - return local path
        return localPath;
    }
    const fileBuffer = fs_1.default.readFileSync(localPath);
    const contentType = remotePath.endsWith('.mp4') ? 'video/mp4' : 'application/octet-stream';
    const { data, error } = await supabase.storage
        .from(BUCKET_NAME)
        .upload(remotePath, fileBuffer, {
        contentType,
        upsert: true
    });
    if (error) {
        throw new Error(`Failed to upload file: ${error.message}`);
    }
    // Get public URL
    const { data: urlData } = supabase.storage
        .from(BUCKET_NAME)
        .getPublicUrl(remotePath);
    return urlData.publicUrl;
}
/**
 * Download a file from Supabase Storage to local temp
 */
async function downloadFile(remotePath, localPath) {
    if (!supabase) {
        // Local mode - file is already local
        return;
    }
    const { data, error } = await supabase.storage
        .from(BUCKET_NAME)
        .download(remotePath);
    if (error) {
        throw new Error(`Failed to download file: ${error.message}`);
    }
    const buffer = Buffer.from(await data.arrayBuffer());
    fs_1.default.mkdirSync(path_1.default.dirname(localPath), { recursive: true });
    fs_1.default.writeFileSync(localPath, buffer);
}
/**
 * Delete a file from Supabase Storage
 */
async function deleteFile(remotePath) {
    if (!supabase) {
        // Local mode - delete local file
        if (fs_1.default.existsSync(remotePath)) {
            fs_1.default.unlinkSync(remotePath);
        }
        return;
    }
    const { error } = await supabase.storage
        .from(BUCKET_NAME)
        .remove([remotePath]);
    if (error) {
        console.error(`Failed to delete file: ${error.message}`);
    }
}
/**
 * Get a signed URL for temporary access
 */
async function getSignedUrl(remotePath, expiresIn = 3600) {
    if (!supabase) {
        return remotePath;
    }
    const { data, error } = await supabase.storage
        .from(BUCKET_NAME)
        .createSignedUrl(remotePath, expiresIn);
    if (error) {
        throw new Error(`Failed to get signed URL: ${error.message}`);
    }
    return data.signedUrl;
}
exports.default = { uploadFile, downloadFile, deleteFile, getSignedUrl, isCloudStorage };
//# sourceMappingURL=storage.js.map