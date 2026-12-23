import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'

const indexCss = fs.readFileSync(new URL('../index.css', import.meta.url), 'utf8')
const ngeCss = fs.readFileSync(new URL('./rapport-nge.css', import.meta.url), 'utf8')
const conceptCss = fs.readFileSync(new URL('./rapport-concept03.css', import.meta.url), 'utf8')
const concep04Css = fs.readFileSync(new URL('./rapport-concep04.css', import.meta.url), 'utf8')
const printIndex = indexCss.slice(indexCss.indexOf('@media print'))

test('l impression annule le zoom et masque le bandeau de consultation', () => {
  assert.match(printIndex, /\.app-shell\[data-density='compact'\] \.app-main/)
  assert.match(printIndex, /zoom:\s*1\s*!important/)
  assert.match(printIndex, /\.rapport-revision-banner/)
  assert.match(printIndex, /\.vrp-preview-revision/)
  assert.match(printIndex, /display:\s*none\s*!important/)
})

test('la page historique imprimée ne déborde pas et ne force pas une page vide finale', () => {
  assert.match(ngeCss, /@page rapport-historique/)
  assert.match(ngeCss, /margin:\s*0/)
  assert.match(ngeCss, /overflow:\s*visible\s*!important/)
  assert.match(ngeCss, /\.rapport-page:last-child/)
  assert.match(ngeCss, /page-break-after:\s*auto/)
})

test('Concept 03 retire la page de mesure et la contrainte portrait du corps', () => {
  assert.match(conceptCss, /body:has\(\.concept03\)/)
  assert.match(conceptCss, /\.concept03-measure\s*\{\s*display:\s*none\s*!important/)
  assert.match(conceptCss, /page:\s*planLandscape/)
  assert.match(conceptCss, /break-after:\s*avoid/)
})

test('CONCEP04 retire la page de mesure et imprime le plan paysage', () => {
  assert.match(concep04Css, /body:has\(\.concep04\)/)
  assert.match(concep04Css, /\.concep04-measure\s*\{\s*display:\s*none\s*!important/)
  assert.match(concep04Css, /page:\s*planLandscape/)
  assert.match(concep04Css, /--blue:\s*#002C77/)
  assert.match(concep04Css, /--gold:\s*#F6BE00/)
  assert.doesNotMatch(concep04Css, /\.toolbar/)
})
