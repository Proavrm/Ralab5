import test from 'node:test'
import assert from 'node:assert/strict'
import { officialReportSignature } from './rapportOfficialActions.js'

const approved = { historical: true, revision: { lifecycle_status: 'Validé technique', validated_by_label: 'Nom du cycle' } }

test('le visa historique restitue la fonction et l image signées', () => {
  const signature = officialReportSignature({
    ...approved,
    signatures: {
      applicable: {
        validation: [{
          signature_display_name: 'Ada Validateur',
          signature_role_title: 'Responsable technique',
          signature_image_data: 'data:image/png;base64,AAAA',
        }],
      },
    },
  })
  assert.equal(signature.name, 'Ada Validateur')
  assert.equal(signature.functionName, 'Responsable technique')
  assert.equal(signature.visa, 'data:image/png;base64,AAAA')
})

test('une révision sans visa signé ne reçoit ni fonction ni image inventées', () => {
  const signature = officialReportSignature({
    ...approved,
    signatures: {
      applicable: {
        validation: [{ signature_display_name: 'Ada Validateur', signature_role_title: '', signature_image_data: '' }],
      },
    },
  })
  assert.equal(signature.name, 'Ada Validateur')
  assert.equal(signature.functionName, '')
  assert.equal(signature.visa, '')
})

test('une ancienne révision sans acte figé garde seulement le nom déjà connu', () => {
  const signature = officialReportSignature(approved)
  assert.equal(signature.name, 'Nom du cycle')
  assert.equal(signature.functionName, '')
  assert.equal(signature.visa, '')
})
