import assert from 'node:assert/strict'
import test from 'node:test'
import {
  catalogueContradictions,
  catalogueSuggestions,
  contradictionMessage,
  depositPath,
  documentaryAction,
  DOCUMENTARY_LABELS,
  documentaryState,
  familyMatch,
  contextFromDocument,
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

test('la reprise depuis Documents retrouve la référence du dépôt', () => {
  const restored = contextFromDocument({
    revision: { id: 3 },
    liens: [{
      catalogue_id: 2,
      reference_id: 1,
      site_id: 18,
      organisation_id: null,
      reference_code: '060 P',
      site_nom: 'Chêne-en-Semine',
      organisation_nom: 'SEG',
      catalogue_titre: 'Catalogue SEG',
      famille: 'enrobés',
      categorie: 'BB',
    }],
  })
  assert.equal(restored.code, '060 P')
  assert.equal(restored.site, 'Chêne-en-Semine')
  assert.equal(restored.organisation, 'SEG')
  assert.equal(restored.catalogueId, '2')
  assert.equal(restored.referenceId, '1')
  assert.equal(restored.retour, '/ftp/catalogues/2?reference=1')
  assert.equal(contextFromDocument({ liens: [{ nature: 'catalogue_production' }] }), null)
})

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

test('060 P déjà déposé ne se présente pas comme un nouveau dépôt', () => {
  const reference = {
    code: '060 P',
    famille: 'enrobés',
    documents: [{ revision_id: 9, nom_original: '060P BB 0-6 PERRIN 50-70.pdf', usage: 'ftp', statut: 'recue' }],
  }
  assert.equal(documentaryState(reference), 'depose')
  assert.equal(documentaryAction(reference), 'Préparer ou reprendre l’extraction')
  assert.equal(documentaryAction(reference, reference.documents[0]), 'Préparer ou reprendre l’extraction')
  const path = depositPath({ catalogue: '4', reference: '15', action: 'deposer', code: '060 P' })
  assert.equal(readDepositContext(new URLSearchParams(path.slice(5))).action, 'deposer')
  assert.equal(readDepositContext(new URLSearchParams(path.slice(5))).revisionId, '')
})

test('les états distinguent la vérification, la publication et la révision', () => {
  const verification = { documents: [{ usage: 'ftp', statut: 'interpretee' }] }
  const published = { version_id: 9, produit_id: 3, identifiant: 'FTP001.01', documents: [{ usage: 'ftp', statut: 'traitee' }] }
  const base = { produit_id: 3, identifiant: 'FTP001.01', documents: [{ usage: 'ftp', statut: 'traitee' }] }
  const revision = { version_id: 9, produit_id: 3, identifiant: 'FTP001.01', documents: [{ usage: 'ftp', statut: 'traitee' }, { usage: 'ftp', statut: 'recue', revision_id: 4 }] }
  const several = { documents: [{ usage: 'ftp', statut: 'recue' }, { usage: 'ftp', statut: 'interpretee' }] }
  assert.equal(documentaryState(verification), 'verification')
  assert.equal(documentaryAction(verification), 'Reprendre la vérification')
  assert.equal(documentaryState(published), 'publiee')
  assert.equal(documentaryAction(published), 'Consulter la FTP')
  assert.equal(documentaryState(base), 'sans')
  assert.equal(DOCUMENTARY_LABELS[documentaryState(base)], 'FTP à demander')
  assert.equal(DOCUMENTARY_LABELS.publiee, 'FTP publiée')
  assert.equal(DOCUMENTARY_LABELS.depose, 'FTP reçue')
  assert.equal(DOCUMENTARY_LABELS.verification, 'En vérification')
  assert.equal(DOCUMENTARY_LABELS.revision, 'En cours de traitement')
  assert.equal(documentaryState(revision), 'revision')
  assert.equal(documentaryAction(revision), 'Reprendre la révision')
  assert.equal(documentaryState(several), 'plusieurs')
  assert.equal(documentaryAction(several), 'Choisir le document')
  assert.equal(documentaryState({ documents: [] }), 'sans')
})

test('BB et Chêne-en-Semine ne sont pas des contradictions de la SEG 060 P', () => {
  const classified = [{
    code: 'bitumineux',
    libelle: 'Matériaux bitumineux',
    categories: [{
      code: 'enrobes',
      libelle: 'Enrobés',
      types: [
        { code: 'BB', libelle: 'BB', synonymes: [] },
        { code: 'BBDr', libelle: 'BBDr', synonymes: ['BBDR'] },
      ],
    }],
  }]
  const contenu = {
    identification: { reference: '060 P' },
    famille: { famille_code: 'bitumineux', categorie_code: 'enrobes', statut: 'valide' },
    acteurs: [{ role: 'site', nom: 'SEG CHENE EN SEMINE', action: 'attente' }],
  }
  const context = { code: '060 P', famille: 'enrobés', categorie: 'BB', site: 'Chêne-en-Semine', siteId: '18' }
  const issues = catalogueContradictions(contenu, context, classified)
  assert.equal(issues.some((item) => item.champ === 'Catégorie'), false)
  assert.equal(issues.some((item) => item.champ === 'Site de production'), false)
  const divergent = catalogueContradictions(contenu, { ...context, site: 'Ternay', siteId: '4' }, classified)
  assert.equal(divergent.some((item) => item.champ === 'Site de production'), true)
  const filled = catalogueSuggestions({ identification: {}, famille: {} }, context, classified)
  assert.equal(filled.famille.famille_code, 'bitumineux')
  assert.equal(filled.famille.categorie_code, 'enrobes')
  assert.equal(filled.famille.type_code, 'BB')
  assert.equal(filled.famille.statut, 'valide')
})

test('la famille catalogue enrobés présélectionne le prompt bitumineux', () => {
  const families = [{ code: 'bitumineux', libelle: 'Matériaux bitumineux' }]
  assert.equal(familyMatch(families, 'enrobés'), 'bitumineux')
  assert.equal(familyMatch(families, 'granulats'), '')
})

test('un document sans code ne contredit pas le catalogue', () => {
  const issues = catalogueContradictions({
    identification: { reference: '' },
    famille: {},
    acteurs: [],
  }, context, families)
  assert.deepEqual(issues, [])
})

test('une FTP de base transmet son type lorsque le document ne le contredit pas', () => {
  const classified = [{
    code: 'bitumineux',
    libelle: 'Matériaux bitumineux',
    categories: [{ code: 'enrobes', libelle: 'Enrobés', types: [{ code: 'GB', libelle: 'GB', synonymes: [] }, { code: 'BB', libelle: 'BB', synonymes: [] }] }],
  }]
  const inherited = catalogueSuggestions({
    identification: {},
    famille: { famille_code: 'bitumineux', categorie_code: 'enrobes', statut: 'attente' },
  }, { famille: 'Matériaux bitumineux', categorie: 'Enrobés', type: 'GB' }, classified)
  assert.equal(inherited.famille.type_code, 'GB')
  assert.equal(inherited.famille.statut, 'valide')
  const divergent = catalogueSuggestions({
    identification: {},
    famille: { famille_code: 'bitumineux', categorie_code: 'enrobes', type_code: 'BB', statut: 'valide' },
  }, { famille: 'Matériaux bitumineux', categorie: 'Enrobés', type: 'GB' }, classified)
  assert.equal(divergent, null)
})
