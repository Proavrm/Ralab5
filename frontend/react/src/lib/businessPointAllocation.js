import { feuillesTerrainApi } from '@/services/api'

function feuilleUid(feuilleOrUid) {
  if (feuilleOrUid && typeof feuilleOrUid === 'object') {
    return feuilleOrUid.uid || feuilleOrUid.id || ''
  }
  return feuilleOrUid || ''
}

export async function allocateBusinessPoint(feuilleOrUid, point, { field = 'point_no' } = {}) {
  const next = {
    ...point,
    numero_permanent: null,
    allocation: 'pending',
  }
  if (field) next[field] = ''
  const uid = feuilleUid(feuilleOrUid)
  if (!uid) return next
  try {
    const allocated = await feuillesTerrainApi.allocateBusinessNumber(uid)
    next.numero_permanent = allocated.numero
    if (field === 'essai_no') {
      next.essai_no = String(allocated.numero)
    } else if (field === 'point_code') {
      next.point_code = allocated.point
    } else {
      next.point_no = allocated.point
      next.point = allocated.point
    }
    delete next.allocation
    return next
  } catch {
    return next
  }
}
