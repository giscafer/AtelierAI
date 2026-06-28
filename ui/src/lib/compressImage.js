const DEFAULT_MAX_DIMENSION = 2048;
const DEFAULT_MAX_BYTES = 1.5 * 1024 * 1024;
const MIN_QUALITY = 0.5;
const INITIAL_QUALITY = 0.85;

function scaleDimensions(width, height, maxDimension) {
  if (width <= maxDimension && height <= maxDimension) {
    return { width, height };
  }
  const ratio = Math.min(maxDimension / width, maxDimension / height);
  return {
    width: Math.round(width * ratio),
    height: Math.round(height * ratio),
  };
}

function canvasToJpegBlob(canvas, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('Image compression failed'))),
      'image/jpeg',
      quality,
    );
  });
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result;
      if (typeof result !== 'string') {
        reject(new Error('Failed to read compressed image'));
        return;
      }
      resolve(result.split(',')[1]);
    };
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

/**
 * Resize and compress an image file for WebSocket upload.
 * Returns base64 JPEG payload suitable for API `images[].data`.
 */
export async function compressImageForUpload(file, options = {}) {
  const maxDimension = options.maxDimension ?? DEFAULT_MAX_DIMENSION;
  const maxBytes = options.maxBytes ?? DEFAULT_MAX_BYTES;

  const bitmap = await createImageBitmap(file);
  const { width, height } = scaleDimensions(bitmap.width, bitmap.height, maxDimension);

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    bitmap.close?.();
    throw new Error('Canvas not supported');
  }
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close?.();

  let quality = INITIAL_QUALITY;
  let blob = await canvasToJpegBlob(canvas, quality);
  while (blob.size > maxBytes && quality > MIN_QUALITY) {
    quality -= 0.08;
    blob = await canvasToJpegBlob(canvas, quality);
  }

  const data = await blobToBase64(blob);
  return {
    data,
    mime_type: 'image/jpeg',
    compressed_size: blob.size,
    original_size: file.size,
  };
}

export async function compressImagesForUpload(files, options = {}) {
  return Promise.all(files.map((file) => compressImageForUpload(file, options)));
}
