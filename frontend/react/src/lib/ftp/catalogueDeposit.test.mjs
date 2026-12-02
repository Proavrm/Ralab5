import assert from 'node:assert/strict'
import test from 'node:test'
import {
  catalogueContradictions,
  catalogueSuggestions,
  contradictionMessage,
  depositPath,
  pendingRevision,
  readDepositContext,
} from './catalogueDeposit.js'

const families = [
  { code: 'bitumineux', libelle: 'Enrobés', categories: [{ code: 'bb', libelle: 'Béton bitumineux' }] },
]

const context = {
  catalogueId: '4',
  catalogueTitle: 'SEG',
  siteId: '8',
  site: 'Viriat',
  organisationId: '2',
  organisation: 'SEG',
  referenceId: '15',
  code: '143 PA 30',
  famille: 'Enrobés',
  categorie: 'Béton bitumineux',
  retour: '/ftp/catalogues/4?reference=15',
}

test('le parcours reprend un document en attente lié à la référence', () => {
  const pending = { statut: 'recue', liens: [{ reference_id: 15 }] }
  const done = { statut: 'traitee', liens: [{ reference_id: 15 }] }
  const other = { statut: 'recue', liens: [{ reference_id: 9 }] }
  assert.equal(pendingRevision([done, other, pending], '15'), pending)
  assert.equal(pendingRevision([done], 15), null)
})

test('le contexte du catalogue se transporte sans devenir un numéro de FTP', () => {
  const path = depositPath({
    catalogue: context.catalogueId,
    reference: context.referenceId,
    code: context.code,
    retour: context.retour,
  })
  const read = readDepositContext(new URLSearchParams(path.slice(5)))
  assert.equal(read.catalogueId, '4')
  assert.equal(read.referenceId, '15')
  assert.equal(read.code, '143 PA 30')
  assert.equal(read.retour, context.retour)
  const suggestion = catalogueSuggestions({ identification: { reference: '' }, famille: {} }, context, families)
  assert.equal(suggestion.identification_complementaire.code_production.provenance, 'catalogue')
  assert.equal(suggestion.identification_complementaire.reference_catalogue.reference_id, undefined)
  assert.equal(suggestion.famille.famille_code, 'bitumineux')
  assert.equal(suggestion.famille.statut, 'attente')
  assert.equal('identifiant' in suggestion, false)
  assert.equal(suggestion.identification, undefined)
})

test('une information déjà extraite n’est pas remplacée par le catalogue', () => {
  const contenu = {
    identification: { reference: 'BB 0/10' },
    famille: { extrait: 'enrobes', famille_code: 'bitumineux', categorie_code: 'bb' },
    identification_complementaire: {
      code_production: { valeur: 'BB 0/10', provenance: 'extraite' },
      reference_catalogue: { valeur: 'BB 0/10', provenance: 'extraite' },
      sites: [{ valeur: 'Usine extraite', provenance: 'extraite' }],
      fabricants: [{ valeur: 'Producteur extrait', provenance: 'extraite' }],
    },
    acteurs: [
      { role: 'site', nom: 'Usine extraite', action: 'attente' },
      { role: 'fabricant', nom: 'Producteur extrait', action: 'attente' },
    ],
  }
  const suggestion = catalogueSuggestions(contenu, context, families)
  assert.equal(suggestion, null)
  const issues = catalogueContradictions(contenu, context, families)
  assert.equal(issues.some((item) => item.champ === 'Code de production'), true)
  assert.match(contradictionMessage(issues, context.code), /143 PA 30/)
})

test('un document sans code ne contredit pas le catalogue', () => {
  const issues = catalogueContradictions({
    identification: { reference: '' },
    famille: {},
    acteurs: [],
  }, context, families)
  assert.deepEqual(issues, [])
})
