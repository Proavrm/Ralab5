import assert from 'node:assert/strict'
import test from 'node:test'
import { buildFtpPrompt } from './prompts.js'
import { FTP_SCHEMA, illustrationPasteFor, parseFtpImport, ILLUSTRATION_PASTE } from './parseImport.js'
import { associationRefusal, knownDocumentResume, NO_ACTIVE_DOCUMENT } from './pickerFlow.js'
import { visibleSections } from './sections.js'

test('le prompt spécialisé et le prompt universel partagent le même schéma', () => {
  const specialized = buildFtpPrompt({ familyCode: 'bitumineux', fileName: 'gb.pdf', hash: 'illustration-gb' })
  const universal = buildFtpPrompt({ familyCode: 'inconnue', fileName: 'inconnu.pdf', hash: 'illustration-x' })
  assert.match(specialized, /PROMPT SPÉCIALISÉ/)
  assert.match(universal, /PROMPT UNIVERSEL/)
  assert.match(universal, /cette seule réponse/)
  assert.equal(specialized.includes(FTP_SCHEMA), true)
  assert.equal(universal.includes(FTP_SCHEMA), true)
  assert.equal(specialized.includes('second'), false)
})

test('le collage d’illustration est accepté et une valeur vide reste vide', () => {
  const parsed = parseFtpImport(ILLUSTRATION_PASTE)
  assert.equal(parsed.schema, FTP_SCHEMA)
  assert.equal(parsed.products.length, 1)
  assert.equal(parsed.products[0].formulationLabel, null)
  const missing = parsed.values.find((item) => item.parameterCode === 'module')
  assert.equal(missing.value, null)
  assert.equal(missing.status, 'absent')
})

test('un schéma DCE est refusé', () => {
  assert.throws(
    () => parseFtpImport('{"schema_version":"ralab5.g3.import.v1","products":[]}'),
    /Schéma attendu/,
  )
})

test('un collage sans document actif ou pour un autre fichier est refusé', () => {
  assert.equal(associationRefusal('', 'bitume.pdf'), NO_ACTIVE_DOCUMENT)
  assert.match(associationRefusal('bitume-session-exemple.pdf', 'liant-exemple.pdf'), /association est refusée/)
  assert.equal(associationRefusal('bitume-session-exemple.pdf', 'bitume-session-exemple.pdf'), '')
})

test('le résultat d’illustration reprend le nom du document actif', () => {
  const parsed = parseFtpImport(illustrationPasteFor('bitume-session-exemple.pdf'))
  assert.equal(parsed.document.fileName, 'bitume-session-exemple.pdf')
  assert.equal(parsed.products[0].formulationLabel, null)
})

test('un document connu se reprend sans duplication selon son état', () => {
  const pending = knownDocumentResume({ fileName: 'liant-exemple.pdf', hash: 'illustration-liant', status: 'en_attente' })
  const several = knownDocumentResume({
    fileName: 'couple-exemple.pdf',
    hash: 'illustration-couple',
    status: 'extrait',
    detected: [{ tempId: 'P1' }, { tempId: 'P2' }],
  })
  const done = knownDocumentResume({ fileName: 'gb014-exemple-revc.pdf', hash: 'illustration-gb014', status: 'verifie' })
  assert.equal(pending.step, 'prompt')
  assert.match(pending.message, /n’est pas dupliqué/)
  assert.equal(several.step, 'verification')
  assert.match(several.message, /plusieurs produits/)
  assert.equal(done.step, 'verification')
  assert.match(done.message, /traitement est terminé/)
})

test('un JSON invalide reste un message de reprise', () => {
  assert.throws(() => parseFtpImport('{ "schema_version": }'), /JSON invalide/)
  assert.throws(() => parseFtpImport(''), /Collez le JSON/)
})

test('une fiche granulat regroupe la page et masque formulation et performances', () => {
  const sections = visibleSections(
    {
      familyCode: 'granulats',
      manufacturerId: 'fab',
      supplierIds: ['fou'],
      siteIds: ['site'],
      formulations: [],
      composition: [{ label: 'Passant', value: '8 %' }],
      domaineEmploi: 'Couche de forme',
      documents: [{ id: 'doc' }],
      history: [{ id: 'h' }],
      uses: [],
    },
    [{ nature: 'caracteristique' }],
  ).map((item) => item.id)
  assert.deepEqual(sections, [
    'identification',
    'mesures',
    'courbes',
    'domaine',
    'documents',
    'historique',
  ])
})

test('un enrobé réunit caractéristiques et performances, sans courbe vide', () => {
  const sections = visibleSections(
    {
      familyCode: 'bitumineux',
      categoryCode: 'enrobes',
      formulations: [{ id: 'f' }],
      composition: [{ label: 'Bitume', value: '4,2 %' }],
      domaineEmploi: 'Assise',
      versions: [{ id: 'v' }],
    },
    [{ nature: 'caracteristique' }, { nature: 'performance' }],
  ).map((item) => item.id)
  assert.deepEqual(sections, ['identification', 'formulation', 'mesures', 'domaine', 'historique'])
})

test('un liant ne présente ni formulation de mélange ni courbe', () => {
  const sections = visibleSections(
    {
      familyCode: 'bitumineux',
      categoryCode: 'bitumes',
      formulations: [{ id: 'f' }],
      composition: [{ label: 'Bitume', value: '100 %' }],
      series: [{ id: 's' }],
    },
    [{ nature: 'caracteristique' }, { nature: 'performance' }],
  ).map((item) => item.id)
  assert.deepEqual(sections, ['identification', 'mesures'])
})
