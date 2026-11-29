import assert from 'node:assert/strict'
import test from 'node:test'
import { paginateByHeight } from './paginateByHeight.js'

test('measured pagination covers 20, 40 and 60 points without an empty signature page', () => {
  for (const rowCount of [20, 40, 60]) {
    const pages = paginateByHeight({
      rowCount,
      pageHeight: 900,
      firstChrome: 280,
      nextChrome: 90,
      lastExtra: 160,
      rowHeight: 18,
    })
    assert.equal(pages.flat().length, rowCount)
    assert.ok(pages.at(-1).length > 0)
  }
})
