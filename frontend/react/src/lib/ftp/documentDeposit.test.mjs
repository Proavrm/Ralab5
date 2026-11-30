import assert from 'node:assert/strict'
import test from 'node:test'
import { describeDeposit, describeExtraction, documentaryIdentity } from './documentDeposit.js'
import { messageFromHtmlBody, messageFromPlainBody } from './httpMessage.js'

test('le message distingue un dépôt, une révision et un document connu', () => {
  const revision = { nom_original: 'fiche.pdf', empreinte_sha256: 'abc' }
  assert.match(describeDeposit({ issue: 'cree', statut: 'recue', revision }), /Document enregistré/)
  assert.match(describeDeposit({ issue: 'revision', statut: 'recue', revision }), /Révision enregistrée/)
  assert.match(describeDeposit({ issue: 'connu', reprise: true, statut: 'recue', revision }), /traitement en attente/)
  assert.match(describeDeposit({ issue: 'connu', reprise: false, statut: 'interpretee', revision }), /déjà connu/)
})

test('le message de dépôt ne transporte pas le contexte appelant', () => {
  const message = describeDeposit({
    issue: 'cree',
    statut: 'recue',
    revision: { nom_original: 'fiche.pdf', empreinte_sha256: 'abc' },
  })
  assert.equal(message.includes('chantier'), false)
  assert.equal(message.includes('couche'), false)
})

test('deux fichiers de même nom restent des révisions distinctes', () => {
  const first = documentaryIdentity({ id: 4, nom_original: 'fiche.pdf', empreinte_sha256: 'a'.repeat(64) })
  const second = documentaryIdentity({ id: 9, nom_original: 'fiche.pdf', empreinte_sha256: 'b'.repeat(64) })
  assert.notEqual(first.revisionId, second.revisionId)
  assert.notEqual(first.empreinte, second.empreinte)
  assert.equal(documentaryIdentity({ id: 4, nom_original: 'fiche.pdf', empreinte_sha256: 'empreinte-par-nom' }), null)
})

test('une réponse texte Internal Server Error reste lisible', () => {
  assert.equal(messageFromPlainBody('Internal Server Error'), 'Le serveur a rencontré une erreur interne.')
  assert.equal(messageFromPlainBody('Not found'), 'Not found')
})

test('la page HTML de Cloudflare Access est reconnue', () => {
  const html = '<html><head><title>302 Found</title></head><body><center><h1>302 Found</h1></center><hr><center>cloudflare</center></body></html>'
  assert.equal(messageFromHtmlBody(html).kind, 'access')
  assert.match(messageFromHtmlBody('<html><title>Sign in ・ Cloudflare Access</title></html>').message, /Cloudflare Access/)
  assert.equal(messageFromHtmlBody('<html><body><div id="root"></div></body></html>').kind, 'spa')
})

test('le message d’extraction ne publie pas et ne transporte pas le contexte', () => {
  const message = describeExtraction({ reprise: false, publie: false })
  assert.match(message, /non publiés/)
  assert.equal(message.includes('chantier'), false)
  assert.match(describeExtraction({ reprise: true }), /pas dupliqués/)
})
