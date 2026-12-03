import assert from 'node:assert/strict'
import test from 'node:test'
import { QueryClient, QueryObserver } from '@tanstack/query-core'
import { acceptRevisionPoints, createResponseGate } from './graphicSnapshot.js'

function tagged(representationId, revisionId, points) {
  return { representationId, revisionId, points }
}

function openedGate(representationId, revisionId) {
  const gate = createResponseGate()
  const token = gate.issue({ mode: 'revision', representationId, revisionId })
  return { gate, token }
}

function decide(patch) {
  return acceptRevisionPoints({
    viewMode: 'revision',
    isPlaceholderData: false,
    selectedRepresentationId: 5,
    selectedRevisionId: 11,
    ...patch,
  })
}

test('le résultat de useQuery n’expose pas queryKey et la lecture de l’index 1 lève l’exception', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const queryKey = ['implantation-points', 5, 11]
  await client.fetchQuery({
    queryKey,
    queryFn: ({ queryKey: key }) => Promise.resolve(tagged(key[1], key[2], [{ id: 7 }])),
  })
  const observer = new QueryObserver(client, {
    queryKey,
    queryFn: () => Promise.resolve(tagged(5, 11, [{ id: 7 }])),
  })
  const result = observer.getCurrentResult()
  assert.equal(result.queryKey, undefined)
  assert.throws(
    () => {
      const key = result.queryKey
      return Number(key[1])
    },
    (error) => error instanceof TypeError && error.message === "Cannot read properties of undefined (reading '1')",
  )
  const { gate, token } = openedGate(5, 11)
  const decision = decide({
    payload: result.data,
    token,
    gate,
  })
  assert.equal(decision.accept, true)
  assert.deepEqual(decision.points, [{ id: 7 }])
})

test('une réponse normale et un tableau vide sont acceptés pour la révision demandée', () => {
  const { gate, token } = openedGate(5, 11)
  const filled = decide({
    payload: tagged(5, 11, [{ id: 1 }, { id: 2 }]),
    token,
    gate,
  })
  const empty = decide({
    payload: tagged(5, 11, []),
    token,
    gate,
  })
  assert.deepEqual(filled.points.map((point) => point.id), [1, 2])
  assert.equal(empty.accept, true)
  assert.deepEqual(empty.points, [])
})

test('des données absentes ou provisoires sont refusées', () => {
  const { gate, token } = openedGate(5, 11)
  assert.equal(decide({ payload: undefined, token, gate }).reason, 'absent')
  assert.equal(decide({ payload: null, token, gate }).reason, 'absent')
  assert.equal(decide({ payload: [{ id: 1 }], token, gate }).reason, 'absent')
  assert.equal(decide({
    payload: tagged(5, 11, [{ id: 1 }]),
    isPlaceholderData: true,
    token,
    gate,
  }).reason, 'placeholder')
})

test('le cache conserve l’identité de la requête et ne se laisse pas appliquer à une autre sélection', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  await client.fetchQuery({
    queryKey: ['implantation-points', 5, 11],
    queryFn: ({ queryKey }) => Promise.resolve(tagged(queryKey[1], queryKey[2], [{ id: 4 }])),
  })
  const cached = client.getQueryData(['implantation-points', 5, 11])
  const { gate, token } = openedGate(5, 11)
  assert.equal(decide({ payload: cached, token, gate }).accept, true)
  const other = openedGate(5, 12)
  assert.equal(decide({
    payload: cached,
    selectedRevisionId: 12,
    token: other.token,
    gate: other.gate,
  }).reason, 'revision')
})

test('un changement de représentation ou de révision refuse la réponse précédente', () => {
  const representation = openedGate(8, 11)
  assert.equal(decide({
    payload: tagged(5, 11, [{ id: 1 }]),
    selectedRepresentationId: 8,
    token: representation.token,
    gate: representation.gate,
  }).reason, 'representation')
  const revision = openedGate(5, 12)
  assert.equal(decide({
    payload: tagged(5, 11, [{ id: 1 }]),
    selectedRevisionId: 12,
    token: revision.token,
    gate: revision.gate,
  }).reason, 'revision')
})

test('une réponse tardive n’est pas affichée sur la révision devenue courante', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  let finish11
  let finish12
  const first = client.fetchQuery({
    queryKey: ['implantation-points', 5, 11],
    queryFn: ({ queryKey }) => new Promise((resolve) => {
      finish11 = () => resolve(tagged(queryKey[1], queryKey[2], [{ id: 11 }]))
    }),
  })
  const second = client.fetchQuery({
    queryKey: ['implantation-points', 5, 12],
    queryFn: ({ queryKey }) => new Promise((resolve) => {
      finish12 = () => resolve(tagged(queryKey[1], queryKey[2], [{ id: 12 }]))
    }),
  })
  finish12()
  finish11()
  await Promise.all([first, second])
  const late = client.getQueryData(['implantation-points', 5, 11])
  const current = client.getQueryData(['implantation-points', 5, 12])
  const gate = createResponseGate()
  gate.issue({ mode: 'revision', representationId: 5, revisionId: 11 })
  const token = gate.issue({ mode: 'revision', representationId: 5, revisionId: 12 })
  assert.equal(decide({
    payload: late,
    selectedRevisionId: 12,
    token,
    gate,
  }).reason, 'revision')
  assert.equal(decide({
    payload: late,
    selectedRevisionId: 11,
    token,
    gate,
  }).reason, 'jeton')
  const accepted = decide({
    payload: current,
    selectedRevisionId: 12,
    token,
    gate,
  })
  assert.equal(accepted.accept, true)
  assert.deepEqual(accepted.points, [{ id: 12 }])
})

test('le plan général n’accepte pas la liste, puis la vue par révision la reprend', () => {
  const { gate, token } = openedGate(5, 11)
  const payload = tagged(5, 11, [{ id: 3 }])
  assert.equal(decide({ viewMode: 'general', payload, token, gate }).reason, 'vue')
  assert.equal(decide({ viewMode: 'revision', payload, token, gate }).accept, true)
})
