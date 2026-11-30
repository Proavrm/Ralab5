/** Taille native lue dans l’en-tête, sans décoder l’image entière. */

export function pngSize(bytes) {
  if (!bytes || bytes.length < 24) return null
  const signature = [137, 80, 78, 71, 13, 10, 26, 10]
  for (let index = 0; index < signature.length; index += 1) {
    if (bytes[index] !== signature[index]) return null
  }
  return {
    width: readUint32(bytes, 16),
    height: readUint32(bytes, 20),
  }
}

export function jpegSize(bytes) {
  if (!bytes || bytes.length < 4 || bytes[0] !== 0xff || bytes[1] !== 0xd8) return null
  let offset = 2
  while (offset + 9 < bytes.length) {
    if (bytes[offset] !== 0xff) return null
    const marker = bytes[offset + 1]
    const length = (bytes[offset + 2] << 8) + bytes[offset + 3]
    if (length < 2) return null
    const startOfFrame = marker >= 0xc0 && marker <= 0xcf && marker !== 0xc4 && marker !== 0xc8 && marker !== 0xcc
    if (startOfFrame) {
      return {
        height: (bytes[offset + 5] << 8) + bytes[offset + 6],
        width: (bytes[offset + 7] << 8) + bytes[offset + 8],
      }
    }
    offset += 2 + length
  }
  return null
}

export function previewPixelSize(naturalWidth, naturalHeight, displayScale) {
  const width = Number(naturalWidth) || 0
  const height = Number(naturalHeight) || 0
  if (!width || !height) return { width: 0, height: 0 }
  const visible = width * Math.max(Number(displayScale) || 0, 0.02)
  const wanted = Math.min(width, Math.max(1024, visible * 1.25))
  const steps = [1024, 1600, 2048, 3200, 4096, width]
  const chosen = Math.min(width, steps.find((step) => step >= wanted) || width)
  return {
    width: Math.round(chosen),
    height: Math.max(1, Math.round(height * (chosen / width))),
  }
}

const blobPromises = new Map()
const bitmapPromises = new Map()

export function previewCacheKey(src, width) {
  return `${src}::${Math.round(Number(width) || 0)}`
}

export function sharedBlob(src, loader) {
  const existing = blobPromises.get(src)
  if (existing) return existing
  const pending = Promise.resolve().then(loader)
  blobPromises.set(src, pending)
  pending.catch(() => {
    if (blobPromises.get(src) === pending) blobPromises.delete(src)
  })
  return pending
}

export function sharedBitmap(key, loader) {
  const existing = bitmapPromises.get(key)
  if (existing) return existing
  const pending = Promise.resolve().then(loader)
  bitmapPromises.set(key, pending)
  pending.catch(() => {
    if (bitmapPromises.get(key) === pending) bitmapPromises.delete(key)
  })
  return pending
}

function readUint32(bytes, offset) {
  return ((bytes[offset] * 16777216) + (bytes[offset + 1] << 16) + (bytes[offset + 2] << 8) + bytes[offset + 3]) >>> 0
}
