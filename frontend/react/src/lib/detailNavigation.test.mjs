import assert from 'node:assert/strict'
import { buildLocationTarget, businessReturnPath, buildPathWithReturnTo, LABO_ESSAIS_PATH } from './detailNavigation.js'

const params = { get: (key) => (key === 'return_to' ? '/labo/workbench?tab=essais&q=PMT&page=2' : '') }
assert.equal(businessReturnPath(params, { parentPath: '/interventions/1952' }), '/labo/workbench?tab=essais&q=PMT&page=2')
assert.equal(businessReturnPath({ get: () => '' }, { parentPath: '/interventions/1952' }), '/interventions/1952')
assert.equal(businessReturnPath({ get: () => '' }), LABO_ESSAIS_PATH)
assert.equal(businessReturnPath({ get: () => '/tools' }), '/tools')
assert.equal(
  buildLocationTarget({ pathname: '/labo/workbench', search: '?tab=essais&q=PMT&annee=2026&labo=SP&status=__active__&sort_essais=reference:desc&page=2' }),
  '/labo/workbench?tab=essais&q=PMT&annee=2026&labo=SP&status=__active__&sort_essais=reference:desc&page=2',
)
const feuille = buildPathWithReturnTo('/modeles/pmt/106', '/labo/workbench?tab=essais')
const rapport = buildPathWithReturnTo('/rapports/pmt/view', feuille)
const once = decodeURIComponent(rapport.split('return_to=')[1])
assert.ok(once.startsWith('/modeles/pmt/106'))
assert.ok(decodeURIComponent(once).includes('/labo/workbench?tab=essais'))
console.log('return context ok')
