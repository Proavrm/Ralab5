import {
  encodeAffine,
  groupById,
  writeCalage,
  writeCalibration,
  inverseMatrix,
  isGroupLocked,
  isLayerLocked,
  isStableMatrix,
  layerMatrix,
  multiplyMatrix,
  transformAxes,
  transformPoint,
} from './assemblyModel.js'

const METHODS = {
  translation: 1,
  rigide: 2,
  similitude: 2,
  affine: 3,
}

export function configureCalage(assembly, patch) {
  const calage = assembly.calage
  const next = { ...calage, ...patch, preview: null }
  if (patch.method && patch.method !== calage.method) next.preview = null
  return writeCalage(assembly, next)
}

export function addCalageMark(assembly, input) {
  const seq = assembly.seq + 1
  const mark = {
    id: `repere-${seq}`,
    label: input.label || `Repère ${seq}`,
    sourceLayerId: input.sourceLayerId,
    sourceX: Number(input.sourceX) || 0,
    sourceY: Number(input.sourceY) || 0,
    targetX: Number(input.targetX) || 0,
    targetY: Number(input.targetY) || 0,
    targetOrigin: input.targetOrigin || 'saisie',
    targetLayerId: input.targetLayerId || null,
    targetNativeX: input.targetNativeX ?? null,
    targetNativeY: input.targetNativeY ?? null,
    referentialLabel: input.referentialLabel || assembly.referential?.label || '',
    role: input.role === 'controle' ? 'controle' : 'calcul',
    active: input.active !== false,
    obsolete: false,
    obsoleteReason: '',
    residual: null,
  }
  return writeCalage({ ...assembly, seq }, { ...assembly.calage, marks: [...assembly.calage.marks, mark], preview: null })
}

export function updateCalageMark(assembly, markId, patch) {
  const previous = assembly.calage.marks.find((mark) => mark.id === markId)
  const roleChanged = Boolean(previous) && Object.prototype.hasOwnProperty.call(patch, 'role') && patch.role !== previous.role
  return writeCalage(assembly, {
    ...assembly.calage,
    preview: null,
    marks: assembly.calage.marks.map((mark) => (
      mark.id === markId || roleChanged ? { ...mark, ...((mark.id === markId) ? patch : {}), residual: null } : mark
    )),
    quality: roleChanged ? unevaluatedQuality(assembly.calage.quality) : assembly.calage.quality,
  })
}

export function removeCalageMark(assembly, markId) {
  return writeCalage(assembly, {
    ...assembly.calage,
    preview: null,
    marks: assembly.calage.marks.filter((mark) => mark.id !== markId).map((mark) => ({ ...mark, residual: null })),
    quality: unevaluatedQuality(assembly.calage.quality),
  })
}

function unevaluatedQuality(quality) {
  return {
    ...quality,
    state: 'non_evaluee',
    validated: false,
    demonstrative: false,
    report: null,
  }
}

export function calculateCalage(assembly) {
  const solved = solveCalage(assembly)
  if (!solved.ok) return { assembly, error: solved }
  const calage = assembly.calage
  return {
    assembly: writeCalage(assembly, {
      ...calage,
      preview: {
        kind: calage.mobileKind,
        id: calage.mobileId,
        matrix: solved.matrix,
        report: solved.report,
      },
    }),
    error: null,
  }
}

export function cancelCalagePreview(assembly) {
  if (!assembly.calage?.preview) return assembly
  return writeCalage(assembly, { ...assembly.calage, preview: null })
}

export function applyCalagePreview(assembly) {
  const preview = assembly.calage?.preview
  if (!preview?.matrix || !isStableMatrix(preview.matrix)) return assembly
  if (mobileLocked(assembly)) return assembly
  const written = writeMobileMatrix(assembly, preview.matrix)
  if (!written) return assembly
  const rows = new Map((preview.report?.marks || []).map((row) => [row.id, row]))
  return writeCalage(written, {
    ...assembly.calage,
    preview: null,
    marks: assembly.calage.marks.map((mark) => {
      const row = rows.get(mark.id)
      if (!row) return mark
      return { ...mark, residual: { dx: row.dx, dy: row.dy, distance: row.distance } }
    }),
    quality: {
      state: 'calculee',
      tolerance: assembly.calage.quality?.tolerance ?? null,
      validated: false,
      demonstrative: Boolean(preview.report?.demonstrative),
      report: preview.report,
    },
  })
}

export function validateCalageControl(assembly) {
  const report = assembly.calage?.quality?.report
  const controls = (report?.marks || []).filter((row) => row.role === 'controle' && row.used)
  if (!report || assembly.calage.quality.state === 'obsolete' || assembly.calage.quality.state === 'non_evaluee') {
    return { assembly, error: { ok: false, reason: 'non_calcule' } }
  }
  if (!controls.length) return { assembly, error: { ok: false, reason: 'controle_absent' } }
  return {
    assembly: writeCalage(assembly, {
      ...assembly.calage,
      quality: { ...assembly.calage.quality, state: 'validee_manuellement', validated: true },
    }),
    error: null,
  }
}

export function setCalageTolerance(assembly, tolerance) {
  const value = Number(tolerance)
  return writeCalage(assembly, {
    ...assembly.calage,
    quality: {
      ...assembly.calage.quality,
      tolerance: Number.isFinite(value) && value > 0 ? value : null,
    },
  })
}

export function setMetricCalibration(assembly, input) {
  const graphic = Math.hypot(input.bx - input.ax, input.by - input.ay)
  const realDistance = Number(input.realDistance)
  if (graphic < 1e-6 || !(realDistance > 0)) return { assembly, error: { ok: false, reason: 'distance' } }
  const calibration = {
    ax: input.ax,
    ay: input.ay,
    bx: input.bx,
    by: input.by,
    graphicDistance: graphic,
    realDistance,
    origin: String(input.origin || '').trim(),
    factor: realDistance / graphic,
    reliable: true,
    directionalCaution: hasDirectionalCaution(assembly),
    check: null,
  }
  return { assembly: writeCalibration(assembly, calibration), error: null }
}

export function checkMetricCalibration(assembly, input) {
  const calibration = assembly.calibration || assembly.calage?.calibration
  if (!calibration?.factor) return { assembly, error: { ok: false, reason: 'non_calibree' } }
  const graphic = Math.hypot(input.dx - input.cx, input.dy - input.cy)
  const predicted = graphic * calibration.factor
  const expected = Number(input.expectedMeters)
  return {
    assembly: writeCalibration(assembly, {
      ...calibration,
      reliable: true,
      directionalCaution: hasDirectionalCaution(assembly),
      check: {
        graphicDistance: graphic,
        predictedMeters: predicted,
        expectedMeters: expected,
        deltaMeters: predicted - expected,
      },
    }),
    error: null,
  }
}

export function metricLength(assembly, graphicDistance) {
  const calibration = assembly.calibration || assembly.calage?.calibration
  if (!calibration?.factor) return null
  return graphicDistance * calibration.factor
}

export function solveCalage(assembly) {
  const calage = assembly.calage
  if (!calage?.mobileId) return { ok: false, reason: 'mobile' }
  if (mobileLocked(assembly)) return { ok: false, reason: 'verrouille' }
  const method = calage.method || 'similitude'
  const minimum = METHODS[method]
  if (!minimum) return { ok: false, reason: 'methode' }
  const active = calage.marks.filter((mark) => mark.active && !mark.obsolete)
  const solving = active.filter((mark) => mark.role !== 'controle')
  const control = active.filter((mark) => mark.role === 'controle')
  if (solving.length < minimum) return { ok: false, reason: 'insuffisant', need: minimum }
  const samples = solving.map((mark) => toSample(assembly, mark)).filter(Boolean)
  if (samples.length < minimum) return { ok: false, reason: 'insuffisant', need: minimum }
  if (method !== 'translation' && !separated(samples)) return { ok: false, reason: 'degenere' }
  if (method === 'affine' && sourceSpread(samples) < 1e-4) return { ok: false, reason: 'degenere' }
  const solved = method === 'translation'
    ? solveTranslation(samples)
    : method === 'rigide'
      ? solveSimilarity(samples, { scale: false })
      : method === 'similitude'
        ? solveSimilarity(samples, { scale: true })
        : solveAffine(samples)
  if (!solved.ok) return solved
  if (!isStableMatrix(solved.matrix)) return { ok: false, reason: 'instable' }
  const placed = matrixForMobile(assembly, solved.matrix)
  if (!placed || !isStableMatrix(placed)) return { ok: false, reason: 'instable' }
  const det = placed.a * placed.d - placed.b * placed.c
  if (det < 0) return { ok: false, reason: 'orientation' }
  const report = buildReport(assembly, placed, solving, control, method, minimum)
  return { ok: true, matrix: placed, report }
}

function toSample(assembly, mark) {
  const layer = assembly.layers.find((item) => item.id === mark.sourceLayerId)
  if (!layer) return null
  if (assembly.calage.mobileKind === 'group') {
    const local = transformPoint(layerMatrix(layer.transform), mark.sourceX, mark.sourceY)
    return { id: mark.id, role: mark.role, x: local.x, y: local.y, tx: Number(mark.targetX) || 0, ty: Number(mark.targetY) || 0 }
  }
  return { id: mark.id, role: mark.role, x: Number(mark.sourceX) || 0, y: Number(mark.sourceY) || 0, tx: Number(mark.targetX) || 0, ty: Number(mark.targetY) || 0 }
}

function matrixForMobile(assembly, solved) {
  if (assembly.calage.mobileKind === 'group') return solved
  const layer = assembly.layers.find((item) => item.id === assembly.calage.mobileId)
  if (!layer) return null
  const group = groupById(assembly, layer.groupId)
  if (!group) return solved
  const inverse = inverseMatrix(layerMatrix(group.transform))
  if (!inverse) return null
  return multiplyMatrix(inverse, solved)
}

function writeMobileMatrix(assembly, matrix) {
  const center = mobileCenter(assembly)
  const encoded = encodeAffine(matrix, center)
  if (!encoded) return null
  if (assembly.calage.mobileKind === 'group') {
    return {
      ...assembly,
      groups: assembly.groups.map((group) => (
        group.id === assembly.calage.mobileId ? { ...group, transform: encoded } : group
      )),
    }
  }
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (
      layer.id === assembly.calage.mobileId ? { ...layer, transform: encoded } : layer
    )),
  }
}

function mobileCenter(assembly) {
  if (assembly.calage.mobileKind === 'group') {
    const group = assembly.groups.find((item) => item.id === assembly.calage.mobileId)
    return { cx: group?.transform.cx || 0, cy: group?.transform.cy || 0 }
  }
  const layer = assembly.layers.find((item) => item.id === assembly.calage.mobileId)
  return { cx: layer?.transform.cx || 0, cy: layer?.transform.cy || 0 }
}

function mobileLocked(assembly) {
  if (assembly.calage.mobileKind === 'group') {
    const group = assembly.groups.find((item) => item.id === assembly.calage.mobileId)
    return isGroupLocked(group)
  }
  const layer = assembly.layers.find((item) => item.id === assembly.calage.mobileId)
  return isLayerLocked(assembly, layer)
}

function separated(samples) {
  for (let i = 0; i < samples.length; i += 1) {
    for (let j = i + 1; j < samples.length; j += 1) {
      const source = Math.hypot(samples[i].x - samples[j].x, samples[i].y - samples[j].y)
      const target = Math.hypot(samples[i].tx - samples[j].tx, samples[i].ty - samples[j].ty)
      if (source > 1e-6 && target > 1e-6) return true
    }
  }
  return false
}

function sourceSpread(samples) {
  const mean = centroid(samples, 'x', 'y')
  let xx = 0
  let yy = 0
  let xy = 0
  for (const sample of samples) {
    const x = sample.x - mean.x
    const y = sample.y - mean.y
    xx += x * x
    yy += y * y
    xy += x * y
  }
  return xx * yy - xy * xy
}

function centroid(samples, xKey, yKey) {
  return {
    x: samples.reduce((sum, sample) => sum + sample[xKey], 0) / samples.length,
    y: samples.reduce((sum, sample) => sum + sample[yKey], 0) / samples.length,
  }
}

function solveTranslation(samples) {
  const e = samples.reduce((sum, sample) => sum + (sample.tx - sample.x), 0) / samples.length
  const f = samples.reduce((sum, sample) => sum + (sample.ty - sample.y), 0) / samples.length
  return { ok: true, matrix: { a: 1, b: 0, c: 0, d: 1, e, f } }
}

function solveSimilarity(samples, { scale }) {
  const source = centroid(samples, 'x', 'y')
  const target = centroid(samples, 'tx', 'ty')
  let moment = 0
  let parallel = 0
  let cross = 0
  for (const sample of samples) {
    const px = sample.x - source.x
    const py = sample.y - source.y
    const qx = sample.tx - target.x
    const qy = sample.ty - target.y
    moment += px * px + py * py
    parallel += px * qx + py * qy
    cross += px * qy - py * qx
  }
  if (moment < 1e-8) return { ok: false, reason: 'degenere' }
  const magnitude = Math.hypot(parallel, cross)
  const factor = scale ? magnitude / moment : 1
  if (!Number.isFinite(factor) || factor < 1e-6 || factor > 1e6) return { ok: false, reason: 'instable' }
  const theta = Math.atan2(cross, parallel)
  const cos = Math.cos(theta)
  const sin = Math.sin(theta)
  const a = factor * cos
  const b = factor * sin
  const c = -factor * sin
  const d = factor * cos
  return {
    ok: true,
    matrix: {
      a,
      b,
      c,
      d,
      e: target.x - a * source.x - c * source.y,
      f: target.y - b * source.x - d * source.y,
    },
  }
}

function solveAffine(samples) {
  const x = normalSolve(samples, 'tx')
  const y = normalSolve(samples, 'ty')
  if (!x || !y) return { ok: false, reason: 'degenere' }
  const matrix = { a: x[0], c: x[1], e: x[2], b: y[0], d: y[1], f: y[2] }
  const det = matrix.a * matrix.d - matrix.b * matrix.c
  if (Math.abs(det) < 1e-8) return { ok: false, reason: 'instable' }
  if (det < 0) return { ok: false, reason: 'orientation' }
  return { ok: true, matrix }
}

function normalSolve(samples, key) {
  const normal = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
  const right = [0, 0, 0]
  for (const sample of samples) {
    const row = [sample.x, sample.y, 1]
    for (let i = 0; i < 3; i += 1) {
      right[i] += row[i] * sample[key]
      for (let j = 0; j < 3; j += 1) normal[i][j] += row[i] * row[j]
    }
  }
  return solveLinear(normal, right)
}

function solveLinear(matrix, vector) {
  const size = vector.length
  const rows = matrix.map((row, index) => [...row, vector[index]])
  for (let col = 0; col < size; col += 1) {
    let pivot = col
    for (let row = col + 1; row < size; row += 1) {
      if (Math.abs(rows[row][col]) > Math.abs(rows[pivot][col])) pivot = row
    }
    if (Math.abs(rows[pivot][col]) < 1e-10) return null
    const current = rows[col]
    rows[col] = rows[pivot]
    rows[pivot] = current
    const divisor = rows[col][col]
    for (let column = col; column <= size; column += 1) rows[col][column] /= divisor
    for (let row = 0; row < size; row += 1) {
      if (row === col) continue
      const factor = rows[row][col]
      for (let column = col; column <= size; column += 1) rows[row][column] -= factor * rows[col][column]
    }
  }
  return rows.map((row) => row[size])
}

function buildReport(assembly, matrix, solving, control, method, minimum) {
  const rows = [...solving, ...control].map((mark) => residualRow(assembly, matrix, mark))
  const calcul = rows.filter((row) => row.role !== 'controle')
  const checks = rows.filter((row) => row.role === 'controle')
  const tolerance = assembly.calage.quality?.tolerance ?? null
  return {
    method,
    used: calcul.length,
    control: checks.length,
    adjustment: calcul.length > minimum ? 'surabondant' : 'minimal',
    demonstrative: calcul.length > minimum,
    rmsCalcul: rms(calcul),
    maxCalcul: maximum(calcul),
    rmsControl: rms(checks),
    maxControl: maximum(checks),
    unit: assembly.referential?.unit || 'px',
    tolerance,
    withinTolerance: tolerance == null ? null : maximum(checks.length ? checks : calcul) <= tolerance,
    note: calcul.length > minimum
      ? ''
      : 'Le résidu obtenu avec le nombre minimal de repères ne démontre pas la précision.',
    warning: method === 'affine' ? 'La transformation affine peut déformer les proportions et les angles du plan.' : '',
    marks: rows,
  }
}

function residualRow(assembly, matrix, mark) {
  const predicted = predictedWorld(assembly, matrix, mark)
  const dx = (Number(mark.targetX) || 0) - predicted.x
  const dy = (Number(mark.targetY) || 0) - predicted.y
  return { id: mark.id, role: mark.role, dx, dy, distance: Math.hypot(dx, dy), used: true }
}

function predictedWorld(assembly, matrix, mark) {
  const layer = assembly.layers.find((item) => item.id === mark.sourceLayerId)
  if (assembly.calage.mobileKind === 'group') {
    const local = transformPoint(layerMatrix(layer.transform), mark.sourceX, mark.sourceY)
    return transformPoint(matrix, local.x, local.y)
  }
  const local = transformPoint(matrix, mark.sourceX, mark.sourceY)
  const group = groupById(assembly, layer?.groupId)
  return group ? transformPoint(layerMatrix(group.transform), local.x, local.y) : local
}

function rms(rows) {
  if (!rows.length) return null
  return Math.sqrt(rows.reduce((sum, row) => sum + row.distance ** 2, 0) / rows.length)
}

function maximum(rows) {
  if (!rows.length) return null
  return rows.reduce((max, row) => Math.max(max, row.distance), 0)
}

export function metricDirectionalCaution(assembly) {
  return hasDirectionalCaution(assembly)
}

function hasDirectionalCaution(assembly) {
  const transforms = [
    ...(assembly.layers || []).map((layer) => layer.transform),
    ...(assembly.groups || []).map((group) => group.transform),
  ]
  return transforms.some((transform) => {
    const axes = transformAxes(transform)
    return Math.abs(axes.sx - axes.sy) >= 1e-6 || Math.abs(axes.shear) >= 1e-6
  })
}
