import assert from 'node:assert/strict'
import test from 'node:test'
import { reportNavigationTargets } from './detailNavigation.js'
import {
  consultedReportIsApproved,
  officialReportSignature,
} from './rapportOfficialActions.js'

test('print and signature follow the consulted revision', () => {
  const draft = { historical: false, status: 'Brouillon', validatedBy: 'Ancien valideur' }
  assert.equal(consultedReportIsApproved(draft), false)
  assert.deepEqual(officialReportSignature(draft), { name: '', functionName: '', visa: '' })

  const approved = { historical: false, status: 'Validé technique', validatedBy: 'Camille Martin' }
  assert.equal(consultedReportIsApproved(approved), true)
  assert.deepEqual(officialReportSignature(approved), {
    name: 'Camille Martin',
    functionName: '',
    visa: '',
  })

  assert.equal(consultedReportIsApproved({ status: 'Émis', validatedBy: 'Camille Martin' }), true)
  assert.equal(consultedReportIsApproved({ status: 'Refusé', validatedBy: 'Camille Martin' }), false)
  assert.equal(consultedReportIsApproved({ status: 'À valider' }), false)

  const workingCopy = { historical: false, status: 'Brouillon', validatedBy: 'Camille Martin' }
  assert.equal(consultedReportIsApproved(workingCopy), false)

  const historical = {
    historical: true,
    status: 'Brouillon',
    revision: { lifecycle_status: 'Validé technique', validated_by_label: 'Camille Martin' },
    validatedBy: 'Autre personne',
  }
  assert.equal(consultedReportIsApproved(historical), true)
  assert.equal(officialReportSignature(historical).name, 'Camille Martin')
  assert.equal(officialReportSignature({
    historical: true,
    revision: { lifecycle_status: 'Refusé', validated_by_label: 'Camille Martin' },
  }).name, '')
})

test('report return and sheet targets stay distinct and keep the origin', () => {
  const origin = '/labo/workbench?tab=essais&q=PMT&annee=2026&labo=SP&status=__active__&sort_essais=reference:desc&page=2'
  const params = { get: (key) => (key === 'return_to' ? origin : '') }
  const targets = reportNavigationTargets(params, '/modeles/pmt/106')
  assert.equal(targets.returnTarget, origin)
  assert.ok(targets.feuilleTarget.startsWith('/modeles/pmt/106?'))
  assert.ok(decodeURIComponent(targets.feuilleTarget).includes('q=PMT'))
  assert.notEqual(targets.returnTarget, targets.feuilleTarget)

  const fromSheet = reportNavigationTargets(
    { get: (key) => (key === 'return_to' ? `/modeles/pmt/106?return_to=${encodeURIComponent(origin)}` : '') },
    '/modeles/pmt/106',
  )
  assert.ok(fromSheet.returnTarget.startsWith('/modeles/pmt/106?'))
  assert.equal(fromSheet.feuilleTarget, fromSheet.returnTarget)
  assert.equal(reportNavigationTargets({ get: () => '' }, '/modeles/pmt/106').returnTarget, '/modeles/pmt/106')
})
