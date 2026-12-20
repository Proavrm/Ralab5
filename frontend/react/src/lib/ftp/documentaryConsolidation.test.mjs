import test from 'node:test'
import assert from 'node:assert/strict'
import { documentaryDeadlines, engagementStatus, selectableForNewStudy } from './documentaryValidity.js'
import { divergenceRecords, recordDivergenceDecision, untreatedContradictions } from './divergenceDecision.js'
import { classificationProposal, documentaryIdentifiers } from './classificationProposal.js'
import { buildVerificationExport, verificationReportHtml } from './verificationExport.js'
import { groupSheet } from './verificationSheet.js'

test('l engagement VICAT expire reste consultable et distinct des prelevements', () => {
  const contenu = {
    resultats: [
      { original: { libelle: 'Engagement du producteur', valeur_texte: '16/10/2024 au 15/04/2025' } },
      { original: { libelle: 'Période de prélèvements', valeur_texte: '21/02/2024 au 04/04/2024' } },
    ],
  }
  const status = engagementStatus(contenu, { today: '2026-12-13' })
  assert.equal(status.etat, 'expiree')
  assert.equal(status.libelle, 'Engagement expiré')
  const deadlines = documentaryDeadlines(contenu, { today: '2026-12-13' })
  assert.equal(deadlines.find((item) => item.nature === 'prelevement').etat, 'non_applicable')
  assert.equal(selectableForNewStudy({ validite: 'expiree', disponibilite: 'disponible' }), false)
  assert.equal(selectableForNewStudy({ validite: 'valide', disponibilite: 'disponible' }), true)
})

test('une divergence traitee ne bloque plus et le recalcul logique conserve la decision', () => {
  const contenu = {
    contradictions: [
      { sujet: 'TL0', detail: 'T1 sur une autre page', valeurs: ['TL0', 'T1'], page: 2 },
      { sujet: 'Précision', valeurs: ['4.70', '4.7'] },
    ],
  }
  assert.equal(untreatedContradictions(contenu).length, 1)
  assert.equal(divergenceRecords(contenu)[1].nature, 'precision')
  const decided = recordDivergenceDecision(contenu, { cle: divergenceRecords(contenu)[0].cle, etat: 'ignoree', decision: 'ignorer', auteur: 'marco@nge.fr', quand: '2026-12-13T20:00:00.000Z' })
  assert.equal(untreatedContradictions(decided).length, 0)
  assert.equal(decided.contradictions.length, 2)
})

test('BB 0/10 clair n est pas classe BBSG a cause du nom de fichier', () => {
  const proposal = classificationProposal({
    designation: 'SEC BB 0/10 clair',
    fileName: 'FTP_BBSG_SEC.pdf',
    manual: { statut: 'attente' },
  })
  assert.equal(proposal.certaine, true)
  assert.equal(proposal.bbsg, false)
  assert.equal(proposal.famille, 'bitumineux')
  assert.equal(proposal.type, 'BB')
  const kept = classificationProposal({
    designation: 'SEC BB 0/10 clair',
    fileName: 'FTP_BBSG_SEC.pdf',
    manual: { statut: 'valide', famille_code: 'granulats', categorie_code: 'sable' },
  })
  assert.equal(kept.retenue, true)
  assert.equal(kept.famille, 'granulats')
})

test('l export publie porte l organisation, l empreinte et la composition', () => {
  const contenu = {
    produit: { nom: 'SEC BB 0/10 clair' },
    acteurs: [{ role: 'fournisseur', nom: 'VICAT', action: 'rattacher' }],
    resultats: [
      { original: { libelle: 'Codification européenne', valeur_texte: 'BB 0/10' } },
      { original: { libelle: 'Restriction d’emploi', valeur_texte: 'Formulation de niveau 0 non utilisable sur chaussées circulées', emplacement: 'page 1' } },
      { original: { libelle: 'MVRe calculée', nature: 'valeur_declaree', valeur: 2.41, unite_originale: 'Mg/m3' } },
    ],
    series: [{
      original: { libelle: 'Constituants', famille_serie: 'composition' },
      points: [
        { original: { libelle: '0/4c Campagnac', valeur: 41, unite_originale: '%' } },
        { original: { libelle: '4/6c Campagnac', valeur: 25, unite_originale: '%' } },
        { original: { libelle: '6/10c Campagnac', valeur: 27, unite_originale: '%' } },
        { original: { libelle: 'Filler calcaire', valeur: 1.5, unite_originale: '%' } },
        { original: { libelle: 'Liant 35/50', valeur: 5.5, unite_originale: '%' } },
      ],
    }],
  }
  const payload = buildVerificationExport({
    contenu,
    dossier: { revision: { id: 4, empreinte_sha256: 'a'.repeat(64) }, extraction_id: 17 },
    mode: 'consultation',
  })
  assert.equal(payload.identification.organisation, 'VICAT')
  assert.equal(payload.identification.organisation_role, 'Fournisseur')
  assert.equal(payload.identification.extraction_id, 17)
  assert.equal(payload.identification.empreinte.length, 64)
  assert.equal(payload.identification.designation_europeenne, 'BB 0/10')
  const html = verificationReportHtml(payload, contenu)
  assert.match(html, /VICAT · Fournisseur/)
  assert.match(html, /Restrictions et conditions d'emploi/)
  assert.match(html, /0\/4c Campagnac/)
  assert.match(html, /Caractéristiques générales de la formule/)
  assert.equal(groupSheet(contenu).restrictions.length, 1)
  assert.deepEqual(documentaryIdentifiers(contenu.resultats).designation_europeenne, 'BB 0/10')
})
