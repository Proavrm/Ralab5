import assert from 'node:assert/strict'
import test from 'node:test'
import { formatAuditInstant } from './auditTime.js'

test('a naive UTC audit instant is shown in Europe/Paris, including summer time', () => {
  assert.equal(formatAuditInstant('2026-12-06 17:18:29'), '06/12/2026 18:18')
  assert.equal(formatAuditInstant('2026-07-06 17:18:29'), '06/07/2026 19:18')
})

test('an explicit offset is interpreted, and a business date without a time is left unchanged', () => {
  assert.equal(formatAuditInstant('2026-12-06T17:18:29+00:00'), '06/12/2026 18:18')
  assert.equal(formatAuditInstant('2026-12-01'), '2026-12-01')
})
