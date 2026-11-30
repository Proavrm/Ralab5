/**
 * Collage Copilot pour l'import FTP.
 * Le texte original reste distinct du JSON normalisé.
 * Les antislashs légitimes à l'intérieur des chaînes sont conservés.
 */

const NAMED_ENTITIES = {
  amp: '&',
  quot: '"',
  apos: "'",
  lt: '<',
  gt: '>',
  nbsp: ' ',
}

function decodeHtmlEntities(text) {
  return text.replace(/&(#x[0-9a-fA-F]+|#\d+|amp|quot|apos|lt|gt|nbsp);/gi, (all, body) => {
    const named = NAMED_ENTITIES[body.toLowerCase()]
    if (named) return named
    const code = body[1] === 'x' || body[1] === 'X'
      ? Number.parseInt(body.slice(2), 16)
      : Number.parseInt(body.slice(1), 10)
    if (!Number.isInteger(code) || code < 0 || code > 0x10ffff) return all
    return String.fromCodePoint(code)
  })
}

function decodeFormatting(text) {
  let current = text
  for (let pass = 0; pass < 2; pass += 1) {
    const decoded = decodeHtmlEntities(current)
    if (decoded === current) break
    current = decoded
  }
  return current
}

function cleanInvisible(text) {
  return text
    .replace(/^\uFEFF/, '')
    .replace(/[\u200B\u200C\u200D\u2060\uFEFF]/g, '')
    .replace(/[\u00A0\u202F\u2007]/g, ' ')
    .replace(/\u2028|\u2029/g, '\n')
}

function extractFencedJson(text) {
  const fence = text.match(/```(?:json)?\s*([\s\S]*?)```/i)
  return fence ? fence[1].trim() : text.trim()
}

function sliceObject(text) {
  const start = text.indexOf('{')
  const end = text.lastIndexOf('}')
  if (start < 0 || end <= start) return text
  return text.slice(start, end + 1)
}

function stripFormattingBackslashes(text) {
  let out = ''
  let inString = false
  let escaped = false
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index]
    if (!inString) {
      if (character === '"') {
        inString = true
        out += character
        continue
      }
      if (character === '\\') {
        let cursor = index + 1
        while (cursor < text.length && (text[cursor] === ' ' || text[cursor] === '\t')) cursor += 1
        if (cursor >= text.length || text[cursor] === '\n' || text[cursor] === '\r') continue
      }
      out += character
      continue
    }
    if (escaped) {
      out += character
      escaped = false
      continue
    }
    if (character === '\\') {
      const next = text[index + 1]
      if (next == null) {
        out += '\\\\'
        continue
      }
      if ('"\\/bfnrt'.includes(next)) {
        out += character
        escaped = true
        continue
      }
      if (next === 'u') {
        const hex = text.slice(index + 2, index + 6)
        if (/^[0-9a-fA-F]{4}$/.test(hex)) {
          out += character
          escaped = true
          continue
        }
      }
      out += '\\\\'
      continue
    }
    if (character === '"') inString = false
    out += character
  }
  return out
}

export function prepareFtpCopilotPaste(raw) {
  const original = String(raw ?? '')
  if (!original.trim()) throw new Error('Collez le JSON produit par Copilot.')
  const normalized = stripFormattingBackslashes(sliceObject(extractFencedJson(cleanInvisible(decodeFormatting(original)))))
  let data
  try {
    data = JSON.parse(normalized)
  } catch (reason) {
    const detail = reason?.message ? ` (${reason.message})` : ''
    throw new Error(`JSON invalide${detail}. Le collage original est conservé.`)
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('Le collage ne contient pas un objet JSON.')
  }
  return { original, normalized, data }
}
