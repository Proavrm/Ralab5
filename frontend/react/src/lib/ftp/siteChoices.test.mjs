import assert from 'node:assert/strict'
import test from 'node:test'
import {
  compatibleSite,
  siteChoiceLabel,
  siteSearch,
  sitesForOrganisation,
} from './siteChoices.js'

const sites = [
  { id: 1, nom: 'Pusignan', sigle: 'P2R', organisation_id: 10, type_site: 'centrale_enrobage' },
  { id: 2, nom: 'La Chavanne', sigle: 'GMS', organisation_id: 20, type_site: 'centrale_enrobage' },
  { id: 3, nom: 'Sillans', sigle: 'GMS', organisation_id: 20, type_site: 'centrale_enrobage' },
  { id: 4, nom: 'Chêne-en-Semine', sigle: 'SEG', organisation_id: 30, type_site: 'centrale_enrobage' },
  { id: 5, nom: 'Carrière du Rhône', sigle: 'P2R', organisation_id: 10, type_site: 'carriere' },
]

test('le site affiche le sigle de son organisation', () => {
  assert.equal(siteChoiceLabel(sites[0]), 'P2R — Pusignan')
  assert.equal(siteChoiceLabel(sites[1]), 'GMS — La Chavanne')
  assert.equal(siteChoiceLabel(sites[3]), 'SEG — Chêne-en-Semine')
  assert.equal(siteChoiceLabel(sites[4]), 'P2R — Carrière du Rhône · carrière (granulats)')
})

test('plusieurs organisations liees gardent leurs roles', () => {
  assert.equal(
    siteChoiceLabel({
      nom: 'Varennes-sur-Morge',
      organisations: [
        { id: 1, sigle: 'SEC', role: 'exploitant' },
        { id: 2, sigle: 'NGE', role: 'fournisseur' },
      ],
    }),
    'SEC (exploitant), NGE (fournisseur) — Varennes-sur-Morge',
  )
})

test('un site sans organisation n invente pas de rattachement', () => {
  assert.equal(siteChoiceLabel({ nom: 'Site isolé' }), 'Site isolé')
})

test('une organisation limite la liste et une sélection incompatible est retirée', () => {
  assert.deepEqual(sitesForOrganisation(sites, 20).map((site) => site.nom), ['La Chavanne', 'Sillans'])
  assert.deepEqual(sitesForOrganisation(sites, '').map((site) => site.id), [1, 2, 3, 4, 5])
  assert.equal(compatibleSite(1, sites, 20), '')
  assert.equal(compatibleSite(2, sites, 20), '2')
  assert.equal(compatibleSite(4, sites, ''), '4')
})

test('sans organisation la recherche porte sur le site et son sigle', () => {
  assert.deepEqual(siteSearch(sites, 'chav').map((site) => site.id), [2])
  assert.deepEqual(siteSearch(sites, 'seg').map((site) => site.id), [4])
})
