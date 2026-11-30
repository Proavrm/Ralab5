import assert from 'node:assert/strict'
import test from 'node:test'
import { prepareFtpCopilotPaste } from './copilotPaste.js'

test('les entités HTML et les antislashs de fin de ligne deviennent un objet', () => {
  const original = '{\r\n&#x20;"schema_version": "ralab5.ftp.import.v2",\\\r\n&#x20;"chemin": "C:\\\\labo\\\\fiche"\\\r\n}'
  const prepared = prepareFtpCopilotPaste(original)
  assert.equal(prepared.original, original)
  assert.equal(prepared.original.includes('&#x20;'), true)
  assert.equal(prepared.normalized.includes('&#x20;'), false)
  assert.equal(prepared.data.schema_version, 'ralab5.ftp.import.v2')
  assert.equal(prepared.data.chemin, 'C:\\labo\\fiche')
})

test('un bloc Markdown json est lu sans remplacer le collage', () => {
  const original = 'Réponse Copilot\n```json\n{"schema_version":"ralab5.ftp.import.v2"}\n```\n'
  const prepared = prepareFtpCopilotPaste(original)
  assert.equal(prepared.original, original)
  assert.equal(prepared.data.schema_version, 'ralab5.ftp.import.v2')
})

test('les antislashs légitimes d’une chaîne restent des antislashs', () => {
  const original = '{"note":"ligne\\nsuite","fichier":"C:\\\\dossier"}'
  const prepared = prepareFtpCopilotPaste(`\uFEFF${original}\u200B`)
  assert.equal(prepared.original.startsWith('\uFEFF'), true)
  assert.equal(prepared.data.note, 'ligne\nsuite')
  assert.equal(prepared.data.fichier, 'C:\\dossier')
  assert.equal(prepared.normalized.includes('\\\\'), true)
})

test('un échappement illégal dans une chaîne est conservé comme antislash', () => {
  const prepared = prepareFtpCopilotPaste('{"code":"a\\q"}')
  assert.equal(prepared.data.code, 'a\\q')
})
