import { useEffect, useMemo, useRef, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import { SourceChip } from '@/lib/tracedValue'
import { collectBlockingGaps, gapFieldsForLayer } from '@/lib/alizeMissingInputs'
import {
  PROPERTY_FIELDS,
  catalogForCode,
  collectReferences,
  pickApplied,
  selectedKind,
  formatOption,
  optionLabel,
  baseMaterialCode,
  preferredReference,
  materialSourceForLayer,
  layerFtpAvailable,
  ftpReferenceOf,
  formatNumber,
  derivedE10Record,
  derivedEThetaRecord,
  isBituminousFamily,
  isQualifiedNormative,
  resolveLayerMaterial,
  materialOriginOf,
  isFtpMaterial,
  moduleProvenanceMatches,
  alignLayerToSheet,
  appliedSheet,
} from '@/lib/materialPropertyPicker'

const LAYER_COLORS = ['#003170', '#1d4f91', '#4a7db5', '#7aa0c8', '#ffcc00', '#e6b900', '#64748b']
const INTERFACE_COLORS = {
  collé: '#22c55e',
  'semi-collé': '#f59e0b',
  glissant: '#ef4444',
  aucune: '#94a3b8',
  géotextile: '#0ea5e9',
  unknown: '#64748b',
}
const INTERFACE_BOUND = ['unknown', 'collé', 'semi-collé', 'glissant', 'géotextile']
const INTERFACE_UNBOUND = ['unknown', 'aucune', 'géotextile']

function toNum(value) {
  if (value === '' || value == null) return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function pf2PlusFamily(value) {
  const key = String(value || '').toUpperCase().replace(/\s+/g, '').replace('PLUS', '+')
  if (key === 'PF2+' || key === 'PF2PLUS') return 'PF2+'
  if (key === 'PF2QS') return 'PF2QS'
  return ''
}

function isPfLayer(layer) {
  return String(layer?.materiau || '').toUpperCase().startsWith('PF')
    || ['plateforme', 'arase'].includes(String(layer?.fonction || '').toLowerCase())
    || String(layer?.famille || '').toLowerCase().includes('plateforme')
    || String(layer?.famille || '').toLowerCase().includes('arase')
}

/** GNT / sols non liés — pas d’interface collé/semi/glissant entre eux. */
function isUnboundLayer(layer) {
  if (!layer || isPfLayer(layer)) return false
  const blob = `${layer.materiau || ''} ${layer.fonction || ''} ${layer.famille || ''}`.toLowerCase()
  if (blob.includes('machefer') || blob.includes('mâchefer')) return true
  const fam = String(layer.famille || '').toLowerCase()
  const code = String(layer.materiau || '').toUpperCase()
  if (fam.includes('stlh') || fam.includes('mtlh')) return false
  if (fam.includes('gnt') || fam === 'gnt/sols' || fam.includes('sol')) return true
  if (code.startsWith('GNT') || code.startsWith('SOL')) return true
  return false
}

function interfaceOptionsForPair(upper, lower) {
  if (upper && lower && isUnboundLayer(upper) && isUnboundLayer(lower)) {
    return INTERFACE_UNBOUND
  }
  // granulaire sur PF : aucune / géotextile
  if (upper && isUnboundLayer(upper) && (isPfLayer(lower) || !lower)) {
    return INTERFACE_UNBOUND
  }
  return INTERFACE_BOUND
}

function normalizeInterfaceValue(value, upper, lower) {
  const opts = interfaceOptionsForPair(upper, lower)
  if (value == null || String(value).trim() === '') return 'unknown'
  const raw = String(value).trim()
  if (opts.includes(raw)) return raw
  return 'unknown'
}

/** Origine matériau : FTP / bibliothèque / saisie manuelle. */
function materialOrigin(layer, materials) {
  return materialOriginOf(resolveLayerMaterial(materials, layer))
}

function ftpSheet(layer, materials) {
  const mat = resolveLayerMaterial(materials, layer)
  return isFtpMaterial(mat) ? mat : null
}

function materialOptionKey(mat) {
  return String(mat?.id || `${mat?.source || 'x'}::${mat?.code || ''}`)
}

function findMaterial(materials, keyOrCode) {
  const key = String(keyOrCode || '')
  if (!key) return null
  return materials.find((m) => materialOptionKey(m) === key)
    || materials.find((m) => String(m.code) === key)
    || materials.find((m) => String(m.label) === key)
    || null
}

function OriginBadge({ origin, onLight = false }) {
  if (origin === 'ftp') {
    return (
      <span className={`rounded px-1 py-0.5 text-[9px] font-black uppercase tracking-wide ${
        onLight ? 'bg-cyan-100 text-cyan-900' : 'bg-[#0e7490] text-white'
      }`}
      >
        FTP
      </span>
    )
  }
  if (origin === 'biblio') {
    return (
      <span className={`rounded px-1 py-0.5 text-[9px] font-black uppercase tracking-wide ${
        onLight ? 'bg-[#e8eef6] text-[#003170]' : 'bg-white/25 text-white'
      }`}
      >
        Biblio
      </span>
    )
  }
  return (
    <span className="rounded bg-amber-400 px-1 py-0.5 text-[9px] font-black uppercase tracking-wide text-amber-950">
      Manuel
    </span>
  )
}

const MISSING_INPUT = 'border-red-500 bg-red-50 ring-1 ring-red-400'

function Field({ label, children, hint, warn, missing }) {
  return (
    <label className={`block ${missing ? 'rounded border border-red-400 bg-red-50 p-2' : ''}`}>
      <span className={`mb-1 block text-[11px] font-semibold uppercase tracking-wide ${missing ? 'text-red-800' : 'text-text-muted'}`}>
        {label}{missing ? ' — manquant' : ''}
      </span>
      {children}
      {missing ? <span className="mt-0.5 block text-[11px] font-bold text-red-700">À renseigner ici pour pouvoir calculer.</span> : null}
      {hint ? <span className="mt-0.5 block text-[10px] text-text-muted">{hint}</span> : null}
      {warn ? <span className="mt-0.5 block text-[10px] font-medium text-amber-700">{warn}</span> : null}
    </label>
  )
}

function FtpStatusBanner({ ftpAvailable, ftpRef, materialCode, sourceStatus }) {
  const base = baseMaterialCode(materialCode)
  if (ftpAvailable) {
    return (
      <div className="rounded border border-teal-400 bg-teal-50 px-3 py-2">
        {base ? <div className="text-[11px] text-teal-900">Matériau : {base}{ftpRef ? ` · FTP : ${ftpRef}` : ''}</div> : null}
        <div className="text-[13px] font-black tracking-wide text-teal-950">FTP DISPONIBLE</div>
        {ftpRef ? <div className="text-[13px] font-semibold text-teal-800">{ftpRef}</div> : null}
      </div>
    )
  }
  const normativeUsed = sourceStatus === 'no_ftp_normative_fallback'
  return (
    <div className="rounded border-2 border-amber-500 bg-amber-50 px-3 py-2">
      {base ? <div className="text-[11px] text-amber-950">Matériau : {base}</div> : null}
      <div className="text-[13px] font-black tracking-wide text-amber-950">AUCUNE FTP</div>
      {normativeUsed ? (
        <>
          <div className="text-[12px] font-bold text-amber-900">Valeurs normatives utilisées</div>
          <p className="mt-1 text-[11px] text-amber-800">
            Aucune FTP disponible pour ce matériau. Les valeurs normatives qualifiées sont utilisées par défaut.
          </p>
        </>
      ) : (
        <>
          <div className="text-[12px] font-bold text-amber-900">Aucune valeur normative qualifiée</div>
          <p className="mt-1 text-[11px] text-amber-800">
            Le catalogue à confirmer est proposé, mais n’est pas appliqué automatiquement.
          </p>
        </>
      )}
    </div>
  )
}

function PropertyPicker({ field, layer, refs, readOnly, onKind, onCustom, onReset, missing = false }) {
  const base = baseMaterialCode(layer?.materiau)
  const value = layer?.[field.id]
  const empty = value == null || value === ''
  const appliedSrc = layer?.meta?.[field.id]?.entry_mode || layer?.meta?.[field.id]?.source_type
  const manual = appliedSrc === 'manual_user_entry' || appliedSrc === 'user_input'
  const kind = manual ? 'custom' : selectedKind(value, refs)
  const hasFtp = refs?.ftp?.value != null
  const hasNormative = refs?.normative?.value != null
  const hasCat = refs?.catalog?.value != null
  const hasRule = refs?.rule?.value != null
  const origin = kind === 'ftp'
    ? optionLabel('ftp', refs.ftp, base)
    : kind === 'rule'
      ? optionLabel('rule', refs.rule, base)
      : kind === 'normative'
      ? optionLabel('normative', refs.normative || refs.catalog, base)
      : kind === 'catalog'
      ? optionLabel('catalog', refs.catalog, base)
      : empty
        ? (missing ? 'MANQUANT' : 'NON RENSEIGNÉ')
        : 'Manuel'
  const unit = field.id === 'eps6' ? ' µdef' : (field.id === 'module' || field.id === 'e10' || field.id === 'e_theta' || field.id === 'e15' ? ' MPa' : '')
  return (
    <div className={missing ? 'rounded border border-red-400 bg-red-50 p-2' : 'block'}>
      <span className={`mb-1 block text-[11px] font-semibold uppercase tracking-wide ${missing ? 'text-red-800' : 'text-text-muted'}`}>
        {field.label}{missing ? ' — manquant' : ''}
      </span>
      <Select
        className={`w-full ${missing ? MISSING_INPUT : ''}`}
        value={kind || (empty ? '' : 'custom')}
        disabled={readOnly}
        onChange={(e) => onKind(e.target.value)}
      >
        {empty ? <option value="">{missing ? '— MANQUANT' : '— NON RENSEIGNÉ'}</option> : null}
        {hasFtp ? (
          <optgroup label="FTP (prioritaire)">
            <option value="ftp">{formatOption('ftp', refs.ftp, base, field.id)}</option>
          </optgroup>
        ) : null}
        {hasRule ? (
          <optgroup label="Règle explicite">
            <option value="rule">{formatOption('rule', refs.rule, base, field.id)}</option>
          </optgroup>
        ) : null}
        {hasNormative ? (
          <optgroup label="Repli réglementaire">
            <option value="normative">{formatOption('normative', refs.normative, base, field.id)}</option>
          </optgroup>
        ) : null}
        {hasCat ? (
          <optgroup label="Catalogue — à confirmer">
            <option value="catalog">{formatOption('catalog', refs.catalog, base, field.id)}</option>
          </optgroup>
        ) : null}
        <optgroup label="Override ingénieur">
          <option value="custom">valeur personnalisée...</option>
        </optgroup>
      </Select>
      {missing || empty || kind === 'custom' ? (
        <Input
          className={`mt-1 ${missing ? MISSING_INPUT : ''}`}
          value={empty ? '' : value}
          disabled={readOnly}
          placeholder={missing ? 'Saisir la valeur manquante' : '—'}
          onChange={(e) => onCustom(e.target.value)}
        />
      ) : null}
      <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px] text-text-muted">
        {empty ? (
          <span className={`font-semibold uppercase tracking-wide ${missing ? 'text-red-700' : 'text-slate-500'}`}>
            {missing ? 'MANQUANT' : 'NON RENSEIGNÉ'}
          </span>
        ) : (
          <>
            <span className="font-semibold text-[#172033]">
              {field.id === 'module' ? 'E mécanique' : field.id === 'e15' ? 'E15' : field.id === 'eps6' ? 'ε6' : field.id === 'poisson' ? 'ν' : field.id === 'e10' ? 'E10' : field.id === 'e_theta' ? 'Eθ' : field.id === 'ratio_E10_E15' ? 'ratio E10/E15' : field.id === 'sn' ? 'SN' : field.id}
              {' = '}
              {formatNumber(value, field.id)}{unit}
            </span>
            <SourceChip
              type={kind === 'ftp' ? 'ftp' : kind === 'rule' ? 'calculated' : kind === 'normative' ? 'normative' : kind === 'catalog' ? 'to_confirm' : 'user_input'}
              title={origin}
            />
            <span>{origin}</span>
          </>
        )}
        <span className="ml-auto flex flex-wrap gap-1">
          {hasFtp ? (
            <Button size="sm" disabled={readOnly} onClick={() => onReset('ftp')}>Réinitialiser à la FTP</Button>
          ) : null}
          {hasNormative ? (
            <Button size="sm" disabled={readOnly} onClick={() => onReset('normative')}>Réinitialiser au normatif</Button>
          ) : null}
          {hasCat ? (
            <Button size="sm" disabled={readOnly} onClick={() => onReset('catalog')}>Appliquer le catalogue — à confirmer</Button>
          ) : null}
        </span>
      </div>
      {field.hint ? <span className="mt-0.5 block text-[10px] text-text-muted">{field.hint}</span> : null}
    </div>
  )
}

/**
 * Éditeur de structure style Alizé2 (doc utilisateur §3.2.1) :
 * schéma cliquable, drag d'épaisseur, interfaces, bibliothèque, assise, T°/Hz.
 */
export default function AlizeStructureEditor({
  layers = [],
  platform = {},
  params = {},
  traffic = {},
  catalogs = null,
  onChangeLayers,
  onChangePlatform,
  onChangeParams,
  readOnly = false,
}) {
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [dragIndex, setDragIndex] = useState(null)
  const dragStartY = useRef(0)
  const dragStartEp = useRef(0)
  const stackRef = useRef(null)

  const materials = catalogs?.materials || []
  const families = catalogs?.material_families || []
  const bibliotheques = catalogs?.bibliotheques || []
  const plateformes = catalogs?.plateformes || []
  const defaults = catalogs?.defaults || {}

  const finiteLayers = useMemo(
    () => layers.map((l, i) => ({ ...l, _index: i })).filter((l) => !isPfLayer(l)),
    [layers],
  )
  const totalEp = finiteLayers.reduce((acc, l) => acc + (toNum(l.epaisseur) || 0), 0) || 1
  const selected = layers[selectedIndex] || null
  const selectedIsPf = selected ? isPfLayer(selected) : false
  const gaps = useMemo(
    () => collectBlockingGaps({ layers, traffic, platform, params }),
    [layers, traffic, platform, params],
  )
  const selectedGapFields = gapFieldsForLayer(gaps, selected)
  const selectedMissing = (field) => selectedGapFields.some((item) => item.field === field)
  const platformMissing = (field) => gaps.platformFields.some((item) => item.field === field)

  const layersRef = useRef(layers)
  layersRef.current = layers

  useEffect(() => {
    if (selectedIndex >= layers.length) setSelectedIndex(Math.max(0, layers.length - 1))
  }, [layers.length, selectedIndex])

  useEffect(() => {
    if (dragIndex == null) return undefined
    function onMove(e) {
      const dy = e.clientY - dragStartY.current
      const deltaCm = Math.round((dy / 3) * 10) / 10
      const nextEp = Math.max(0.1, Math.round((dragStartEp.current + deltaCm) * 10) / 10)
      const current = layersRef.current
      const next = current.map((layer, i) => (
        i === dragIndex ? { ...layer, epaisseur: nextEp, modified_manually: true } : layer
      ))
      onChangeLayers?.(next.map((layer, index) => ({ ...layer, ordre: index + 1 })))
    }
    function onUp() {
      setDragIndex(null)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
    return () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
  }, [dragIndex, onChangeLayers])

  function emitLayers(next) {
    onChangeLayers?.(next.map((layer, index) => ({ ...layer, ordre: index + 1 })))
  }

  function patchLayer(index, patch) {
    const next = layers.map((layer, i) => (i === index ? { ...layer, ...patch } : layer))
    emitLayers(next)
  }

  function startDrag(index, e) {
    if (readOnly) return
    e.preventDefault()
    e.stopPropagation()
    const ep = toNum(layers[index]?.epaisseur)
    if (ep == null) return
    dragStartY.current = e.clientY
    dragStartEp.current = ep
    setDragIndex(index)
    setSelectedIndex(index)
  }

  function cycleInterface(index, e) {
    e?.stopPropagation()
    if (readOnly) return
    const upper = layers[index]
    const lower = layers[index + 1] || { famille: 'plateforme', materiau: 'PF' }
    const opts = interfaceOptionsForPair(upper, lower)
    const current = normalizeInterfaceValue(upper?.interface_inf, upper, lower)
    const pos = opts.indexOf(current)
    const next = opts[(pos + 1) % opts.length]
    patchLayer(index, { interface_inf: next })
  }

  function addLayerBelow(index) {
    if (readOnly) return
    const insertAt = index + 1
    const above = layers[index]
    const granular = isUnboundLayer(above)
    const blank = {
      ordre: insertAt + 1,
      fonction: granular ? 'Forme' : 'Assise',
      materiau: '',
      famille: granular ? 'GNT/Sols' : 'bitumineux',
      classe: '',
      formulation: '',
      epaisseur: granular ? 20 : 8,
      unite: 'cm',
      module: null,
      poisson: defaults.poisson ?? null,
      temperature_calcul: defaults.temperature ?? null,
      frequence: defaults.frequence ?? null,
      bibliotheque: defaults.bibliotheque || 'NF P98-086 2019',
      assise: !granular,
      interface_sup: '',
      interface_inf: granular ? 'aucune' : 'collé',
      lie: false,
      from_library: false,
      modified_manually: false,
      justification: '',
      commentaire: '',
    }
    const next = [...layers]
    next.splice(insertAt, 0, blank)
    // Interface sous la couche au-dessus : adaptée au type de contact
    if (above) {
      const iface = normalizeInterfaceValue(above.interface_inf, above, blank)
      next[index] = { ...next[index], interface_inf: iface }
    }
    emitLayers(next)
    setSelectedIndex(insertAt)
  }

  function addSurfaceLayer() {
    if (readOnly) return
    const blank = {
      ordre: 1,
      fonction: 'Roulement',
      materiau: '',
      famille: 'bitumineux',
      classe: '',
      formulation: '',
      epaisseur: 4,
      unite: 'cm',
      module: null,
      poisson: defaults.poisson ?? null,
      temperature_calcul: defaults.temperature ?? null,
      frequence: defaults.frequence ?? null,
      bibliotheque: defaults.bibliotheque || 'NF P98-086 2019',
      assise: false,
      interface_sup: '',
      interface_inf: 'collé',
      lie: false,
      from_library: false,
      modified_manually: false,
      justification: '',
      commentaire: '',
    }
    emitLayers([blank, ...layers])
    setSelectedIndex(0)
  }

  function removeLayer(index) {
    if (readOnly) return
    // Alizé : minimum 2 couches (dont plateforme éventuelle)
    if (layers.length <= 2) {
      window.alert('Alizé impose au minimum deux couches (la couche inférieure reste d’épaisseur infinie).')
      return
    }
    const next = layers.filter((_, i) => i !== index)
    emitLayers(next)
    setSelectedIndex(Math.min(index, next.length - 1))
  }

  function moveLayer(index, dir) {
    if (readOnly) return
    const j = index + dir
    if (j < 0 || j >= layers.length) return
    const next = [...layers]
    const tmp = next[index]
    next[index] = next[j]
    next[j] = tmp
    emitLayers(next)
    setSelectedIndex(j)
  }

  function applyMaterial(index, materialKey) {
    const mat = findMaterial(materials, materialKey)
    const layer = layers[index] || {}
    const source = String(mat?.source || 'biblio').toLowerCase()
    const fromFtp = source.includes('ftp') || source === 'labo'
    const displayCode = mat?.code || materialKey
    const catalog = catalogForCode(catalogs, displayCode) || (!fromFtp ? mat : null)
    const patch = {
      materiau: displayCode,
      material_id: mat?.id || '',
      from_library: true,
      modified_manually: false,
      source: fromFtp ? (source.includes('ftp') ? 'ftp' : 'labo') : (source.includes('biblio') || source.includes('catalogue') || source.includes('excel') || source.includes('catalog') ? source : 'biblio'),
      ftp_url: fromFtp ? (mat?.ftp_url || layer.ftp_url || '') : '',
    }
    const meta = { ...(layer.meta || {}) }
    const ftpMat = fromFtp ? mat : null
    const fieldIds = PROPERTY_FIELDS.map((f) => f.id)
    if (mat) {
      patch.famille = mat.famille || layer.famille || 'bitumineux'
      fieldIds.forEach((field) => {
        const refs = collectReferences(field, {
          ftpMat,
          catalog,
          layer,
          existing: (layer.meta || {})[field]?.references,
        })
        let picked = pickApplied(refs, field)
        if (!picked.rec && field === 'module' && !fromFtp && mat.module != null && mat.module !== '') {
          const rec = {
            value: Number(mat.module),
            unit: 'MPa',
            source_type: 'catalog',
            source_reference: String(displayCode || mat.code || ''),
            source_version: '',
            entry_mode: 'applied_from_catalog',
            status: 'to_confirm',
          }
          if (Number.isFinite(rec.value)) {
            refs.catalog = refs.catalog || rec
            picked = { kind: 'catalog', rec }
          }
        }
        if (picked.rec) {
          patch[field] = picked.rec.value
          meta[field] = { ...picked.rec, references: refs }
        } else {
          patch[field] = null
          meta[field] = { value: null, status: 'missing', references: refs }
        }
      })
      const nextForDerive = { ...layer, ...patch, meta }
      const derivedE10 = derivedE10Record(nextForDerive)
      if (
        derivedE10
        && isQualifiedNormative(meta.e15)
        && isQualifiedNormative(meta.ratio_E10_E15)
        && meta.e10?.entry_mode !== 'applied_from_ftp'
        && meta.e10?.entry_mode !== 'manual_user_entry'
      ) {
        patch.e10 = derivedE10.value
        meta.e10 = { ...derivedE10, references: { ...((meta.e10 || {}).references || {}), rule: derivedE10 } }
      }
      patch.meta = meta
      if (mat.epaisseur_typique != null && (layer.epaisseur == null || layer.epaisseur === '')) {
        patch.epaisseur = Math.round(Number(mat.epaisseur_typique) * 10) / 10
      }
      if (String(mat.famille || '').includes('plateforme') || String(displayCode || '').toUpperCase().startsWith('PF')) {
        patch.fonction = 'Arase'
        patch.classe = displayCode
        patch.epaisseur = null
        patch.assise = false
        patch.famille = 'arase'
        onChangePlatform?.({
          ...platform,
          plateforme: {
            ...(platform.plateforme || {}),
            classe_plateforme_visee: displayCode,
          },
        })
      } else if (!layer.fonction) {
        patch.fonction = index === 0 ? 'Roulement' : 'Assise'
      }
      if (fromFtp) {
        patch.justification = `FTP${mat.label ? ` · ${mat.label}` : ''}${mat.module != null ? ` · E=${Math.round(Number(mat.module))}` : ''}${mat.eps6 != null ? ` · ε6=${mat.eps6}` : ''}`
      } else {
        patch.justification = `Bibliothèque ${layer.bibliotheque || defaults.bibliotheque || 'Alizé'}`
      }
      if (onChangeParams) {
        const key = String(displayCode || mat.code || '')
        if (key) {
          const materiaux = { ...(params?.materiaux || {}) }
          const prev = { ...(materiaux[key] || {}) }
          const sources = { ...(prev._sources || {}) }
          const references = { ...(prev._references || {}) }
          fieldIds.forEach((field) => {
            const rec = meta[field]
            if (!rec) return
            const storeKey = field === 'module' ? 'e' : field
            if (rec.value != null) {
              prev[storeKey] = rec.value
              sources[storeKey] = {
                source_type: rec.source_type,
                source_reference: rec.source_reference,
                source_version: rec.source_version,
                entry_mode: rec.entry_mode,
                status: rec.status,
              }
            }
            if (rec.references) references[storeKey] = rec.references
          })
          prev._sources = sources
          prev._references = references
          prev._orphaned = false
          Object.assign(prev, materialSourceForLayer({ ...layer, ...patch }, ftpMat))
          materiaux[key] = prev
          onChangeParams({ ...params, materiaux })
        }
      }
    }
    Object.assign(patch, materialSourceForLayer({ ...layer, ...patch }, ftpMat))
    patchLayer(index, patch)
  }

  function layerPropertyRefs(layer, field) {
    const ftpMat = ftpSheet(layer, materials)
    const catalog = catalogForCode(catalogs, layer?.materiau)
    return collectReferences(field, {
      ftpMat,
      catalog,
      layer,
      existing: (layer?.meta || {})[field]?.references || params?.materiaux?.[layer?.materiau]?._references?.[field === 'module' ? 'e' : field],
    })
  }

  function stampProperty(field, rec, refs, { manual = false } = {}) {
    if (readOnly || selectedIndex == null) return
    const layer = layers[selectedIndex] || {}
    const key = String(layer.materiau || '')
    const pref = preferredReference(refs)
    const applied = rec ? {
      ...rec,
      source_type: manual ? 'user_input' : rec.source_type,
      entry_mode: manual ? 'manual_user_entry' : rec.entry_mode,
      status: manual ? 'user_input' : rec.status,
      source_reference: manual ? '' : rec.source_reference,
      selected_value: rec.value,
      reference_value: pref?.value ?? null,
      reference_source_type: pref?.source_type || '',
      reference_source_reference: pref?.source_reference || '',
      references: refs,
    } : {
      value: null,
      source_type: '',
      entry_mode: '',
      status: 'missing',
      references: refs,
    }
    const nextMeta = {
      ...(layer.meta || {}),
      [field]: applied,
    }
    const ftpMat = ftpSheet(layer, materials)
    const nextLayer = {
      ...layer,
      [field]: applied.value,
      modified_manually: manual || layer.modified_manually,
      meta: nextMeta,
    }
    const extra = {}
    if ((field === 'e15' || field === 'ratio_E10_E15') && nextMeta.e10?.entry_mode !== 'applied_from_ftp' && nextMeta.e10?.source_type !== 'user_input') {
      const derived = derivedE10Record(nextLayer)
      if (derived) {
        extra.e10 = derived.value
        nextMeta.e10 = { ...derived, references: { ...(nextMeta.e10?.references || {}), rule: derived } }
      }
    }
    if (field === 'e15') {
      const et = nextMeta.e_theta
      if (et?.entry_mode === 'applied_rule' && et?.rule === 'Eθ = E15 lorsque θeq = 15 °C') {
        const derivedEt = derivedEThetaRecord({ ...nextLayer, ...extra, meta: nextMeta })
        if (derivedEt) {
          extra.e_theta = derivedEt.value
          nextMeta.e_theta = { ...derivedEt, references: { ...(et.references || {}), rule: derivedEt } }
        }
      }
    }
    const src = materialSourceForLayer({ ...nextLayer, ...extra }, ftpMat)
    patchLayer(selectedIndex, {
      [field]: applied.value,
      ...extra,
      modified_manually: manual || layer.modified_manually,
      meta: nextMeta,
      ...src,
    })
    if (!onChangeParams || !key) return
    const storeKey = field === 'module' ? 'e' : field
    const materiaux = { ...(params?.materiaux || {}) }
    const prev = { ...(materiaux[key] || {}) }
    prev[storeKey] = applied.value
    prev._sources = {
      ...(prev._sources || {}),
      [storeKey]: {
        source_type: applied.source_type,
        source_reference: applied.source_reference,
        entry_mode: applied.entry_mode,
        status: applied.status,
        selected_value: applied.selected_value,
        reference_value: applied.reference_value,
        reference_source_type: applied.reference_source_type,
        reference_source_reference: applied.reference_source_reference,
      },
    }
    prev._references = {
      ...(prev._references || {}),
      [storeKey]: refs,
    }
    Object.assign(prev, src)
    materiaux[key] = prev
    onChangeParams({ ...params, materiaux })
  }

  function applyPropertyKind(field, kind) {
    const refs = layerPropertyRefs(selected, field)
    if (kind === 'custom') {
      const current = selected?.[field]
      stampProperty(field, {
        value: current === '' || current == null ? null : Number(current),
        unit: field === 'eps6' ? 'µdef' : (field === 'b' || field === 'kc' || field === 'sn' || field === 'poisson' || field === 'ratio_E10_E15' ? '1' : 'MPa'),
      }, refs, { manual: true })
      return
    }
    const rec = refs[kind]
    if (!rec || rec.value == null) return
    stampProperty(field, rec, refs)
  }

  function patchFatigueInput(field, raw) {
    const refs = layerPropertyRefs(selected, field)
    const value = raw === '' || raw == null ? null : Number(raw)
    stampProperty(field, {
      value: Number.isFinite(value) ? value : null,
      unit: field === 'eps6' ? 'µdef' : (field === 'b' || field === 'kc' || field === 'sn' || field === 'poisson' || field === 'ratio_E10_E15' ? '1' : 'MPa'),
    }, refs, { manual: true })
  }

  function resetKind(kind) {
    if (readOnly || selectedIndex == null || !selected) return
    const layer = selected
    const key = String(layer.materiau || '')
    const meta = { ...(layer.meta || {}) }
    const patch = {}
    PROPERTY_FIELDS.forEach((field) => {
      const refs = layerPropertyRefs(layer, field.id)
      if ((kind === 'catalog' || kind === 'normative') && refs.ftp?.value != null) return
      const rec = refs[kind]
      if (!rec || rec.value == null) return
      patch[field.id] = rec.value
      meta[field.id] = { ...rec, references: refs }
    })
    const nextLayer = { ...layer, ...patch, meta }
    if (kind === 'catalog' || kind === 'normative') {
      const derived = derivedE10Record(nextLayer)
      if (derived && meta.e10?.entry_mode !== 'applied_from_ftp' && meta.e10?.source_type !== 'user_input') {
        patch.e10 = derived.value
        meta.e10 = { ...derived, references: { ...(meta.e10?.references || {}), rule: derived } }
      }
    }
    if (!Object.keys(patch).length) return
    patch.meta = meta
    const ftpMat = ftpSheet({ ...layer, ...patch }, materials)
    Object.assign(patch, materialSourceForLayer({ ...layer, ...patch }, ftpMat))
    patchLayer(selectedIndex, patch)
    if (!onChangeParams || !key) return
    const materiaux = { ...(params?.materiaux || {}) }
    const prev = { ...(materiaux[key] || {}) }
    const sources = { ...(prev._sources || {}) }
    const references = { ...(prev._references || {}) }
    PROPERTY_FIELDS.forEach((field) => {
      if (!(field.id in patch)) return
      const rec = meta[field.id]
      const storeKey = field.id === 'module' ? 'e' : field.id
      prev[storeKey] = rec.value
      sources[storeKey] = {
        source_type: rec.source_type,
        source_reference: rec.source_reference,
        source_version: rec.source_version,
        entry_mode: rec.entry_mode,
        status: rec.status,
      }
      if (rec.references) references[storeKey] = rec.references
    })
    prev._sources = sources
    prev._references = references
    Object.assign(prev, {
      material_source_status: patch.material_source_status,
      ftp_available: patch.ftp_available,
      ftp_reference: patch.ftp_reference,
      principal_source: patch.principal_source,
    })
    materiaux[key] = prev
    onChangeParams({ ...params, materiaux })
  }

  function switchBibliotheque(index, biblioId) {
    const layer = layers[index] || {}
    if (biblioId === 'autre' && layer.materiau && !String(layer.materiau).endsWith(' mod')) {
      patchLayer(index, {
        bibliotheque: biblioId,
        materiau: `${layer.materiau} mod`,
        from_library: false,
        modified_manually: true,
        source: 'manuel',
      })
      return
    }
    patchLayer(index, { bibliotheque: biblioId, from_library: biblioId !== 'autre' })
  }

  function toggleAssise(index) {
    if (readOnly || isPfLayer(layers[index])) return
    patchLayer(index, { assise: !layers[index].assise })
  }

  const materialsForSelected = useMemo(() => {
    if (!selected) return materials
    const fam = selected.famille
    if (!fam || fam === 'autre') return materials
    const filtered = materials.filter((m) => {
      const mf = String(m.famille || '').toLowerCase()
      const code = String(m.code || m.label || '').toUpperCase()
      if (fam === 'bitumineux') {
        return mf.includes('bitum') || /^(BB|GB|EME|BBTM|BBME)/.test(code)
      }
      if (fam === 'GNT/Sols') return mf.includes('gnt') || mf.includes('sol') || code.startsWith('GNT')
      if (fam === 'plateforme') return mf.includes('plateforme') || code.startsWith('PF')
      return mf === String(fam).toLowerCase() || mf.includes(String(fam).toLowerCase())
    })
    return filtered.length ? filtered : materials
  }, [materials, selected])

  const selectedMaterialKey = useMemo(() => {
    const mat = resolveLayerMaterial(materials, selected)
    return mat ? materialOptionKey(mat) : ''
  }, [selected, materials])

  const alignedSheet = useRef('')
  useEffect(() => {
    if (readOnly || !materials?.length) return
    const index = layers.findIndex((layer) => {
      const mat = resolveLayerMaterial(materials, layer)
      return mat && !moduleProvenanceMatches(layer, mat)
    })
    if (index < 0) return
    const mat = resolveLayerMaterial(materials, layers[index])
    const signature = `${index}:${mat?.id}:${layers[index]?.meta?.module?.source_type}:${layers[index]?.meta?.module?.source_reference}`
    if (alignedSheet.current === signature) return
    alignedSheet.current = signature
    emitLayers(layers.map((layer, i) => (i === index ? alignLayerToSheet(layer, mat) : layer)))
  }, [layers, materials, readOnly])

  useEffect(() => {
    if (readOnly || !onChangeParams) return
    const materiaux = { ...(params?.materiaux || {}) }
    let changed = false
    layers.forEach((layer) => {
      const key = String(layer.materiau || '').trim()
      if (!key) return
      const sheet = appliedSheet(layer)
      const prev = materiaux[key] || {}
      const nextPrincipal = sheet.ftpAvailable
        ? `FTP ${sheet.ftpRef}`.trim()
        : (String(prev.principal_source || '').startsWith('FTP') ? 'Catalogue — à confirmer' : (prev.principal_source || ''))
      const nextStatus = sheet.ftpAvailable
        ? 'ftp_available'
        : (prev.material_source_status === 'ftp_available' ? 'catalog_to_confirm' : prev.material_source_status)
      if (
        Boolean(prev.ftp_available) === sheet.ftpAvailable
        && String(prev.ftp_reference || '') === sheet.ftpRef
        && String(prev.principal_source || '') === nextPrincipal
        && prev.material_source_status === nextStatus
      ) return
      changed = true
      materiaux[key] = {
        ...prev,
        ftp_available: sheet.ftpAvailable,
        ftp_reference: sheet.ftpRef,
        principal_source: nextPrincipal,
        material_source_status: nextStatus || prev.material_source_status,
      }
    })
    if (changed) onChangeParams({ ...params, materiaux })
  }, [layers, params, onChangeParams, readOnly])

  const catalogModule = useMemo(() => {
    const mat = findMaterial(materials, selectedMaterialKey)
    return mat?.module != null ? Math.round(Number(mat.module)) : null
  }, [materials, selectedMaterialKey])

  const moduleMismatch = useMemo(() => {
    if (catalogModule == null || selected?.module == null || selected.module === '') return false
    return Math.round(Number(selected.module)) !== catalogModule
  }, [catalogModule, selected])

  const temp = toNum(selected?.temperature_calcul)
  const freq = toNum(selected?.frequence)
  const tempWarn = temp != null && temp !== 15 ? 'Valeur hors standard Alizé (15 °C)' : ''
  const freqWarn = freq != null && freq !== 10 ? 'Valeur hors standard Alizé (10 Hz)' : ''

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 gap-2 md:grid-cols-[1fr_auto] md:items-end">
        <Field label="Titre de la structure">
          <Input
            value={params.structure_titre ?? ''}
            disabled={readOnly}
            placeholder="Ex. Voirie PL — structure bitumineuse épaisse"
            onChange={(e) => onChangeParams?.({ ...params, structure_titre: e.target.value })}
          />
        </Field>
        <div className="flex flex-wrap gap-1 pb-0.5">
          {!readOnly ? (
            <Button size="sm" onClick={addSurfaceLayer}>+ Surface</Button>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-[minmax(240px,300px)_minmax(0,1fr)]">
        {/* Schéma interactif */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <div className="text-[11px] font-black uppercase tracking-wide text-[#003170]">Schéma</div>
            <span className="text-[10px] text-text-muted">× sur chaque couche</span>
          </div>
        <div ref={stackRef} className="overflow-hidden rounded-xl border border-[#dbe1ea] bg-[#f8fafc] select-none">
          {layers.map((layer, index) => {
            const ep = toNum(layer.epaisseur)
            const pf = isPfLayer(layer)
            const layerMissing = gapFieldsForLayer(gaps, layer)
            const origin = materialOrigin(layer, materials)
            const h = pf || ep == null
              ? 36
              : Math.max(28, Math.round((ep / totalEp) * 160))
            const color = LAYER_COLORS[index % LAYER_COLORS.length]
            const selectedStyle = selectedIndex === index ? 'ring-2 ring-[#ffcc00] ring-inset' : ''
            const originRing = origin === 'manuel'
              ? 'ring-2 ring-inset ring-amber-400'
              : origin === 'ftp'
                ? 'ring-2 ring-inset ring-cyan-300'
                : ''
            const lower = layers[index + 1] || { famille: 'plateforme', materiau: 'PF' }
            const iface = normalizeInterfaceValue(layer.interface_inf, layer, lower)
            const ifaceColor = INTERFACE_COLORS[iface] || '#94a3b8'
            const unboundPair = isUnboundLayer(layer) && isUnboundLayer(lower)
            return (
              <div key={layer.id || `stack-${index}`}>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => setSelectedIndex(index)}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setSelectedIndex(index) }}
                  style={{
                    height: Math.max(h, 40),
                    background: origin === 'manuel'
                      ? `linear-gradient(90deg, #f59e0b 0 4px, ${color} 4px)`
                      : color,
                  }}
                  className={`relative flex cursor-pointer flex-col justify-center px-2 text-[10px] font-semibold text-white ${selectedStyle} ${originRing} ${layerMissing.length ? 'ring-2 ring-inset ring-red-500' : ''}`}
                  title={
                    origin === 'manuel'
                      ? 'Matériau saisi manuellement (hors FTP / bibliothèque)'
                      : origin === 'ftp'
                        ? 'Matériau issu d’une FTP'
                        : 'Matériau issu de la bibliothèque'
                  }
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="min-w-0 truncate">{layer.materiau || layer.fonction || `Couche ${index + 1}`}</span>
                    <span className="flex shrink-0 items-center gap-1">
                      <OriginBadge origin={origin} />
                      <span className="opacity-90">{pf || ep == null ? '∞' : `${ep} cm`}</span>
                      {!readOnly ? (
                        <span className="ml-0.5 flex items-center gap-0.5">
                          <button
                            type="button"
                            className="flex h-5 w-5 items-center justify-center rounded bg-black/25 text-[10px] font-bold hover:bg-black/40"
                            title="Monter la couche"
                            disabled={index <= 0}
                            onClick={(e) => {
                              e.stopPropagation()
                              moveLayer(index, -1)
                            }}
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            className="flex h-5 w-5 items-center justify-center rounded bg-black/25 text-[10px] font-bold hover:bg-black/40"
                            title="Descendre la couche"
                            disabled={index >= layers.length - 1}
                            onClick={(e) => {
                              e.stopPropagation()
                              moveLayer(index, 1)
                            }}
                          >
                            ↓
                          </button>
                          <button
                            type="button"
                            className="flex h-5 w-5 items-center justify-center rounded bg-red-600/90 text-[11px] font-black hover:bg-red-500"
                            title="Retirer cette couche"
                            onClick={(e) => {
                              e.stopPropagation()
                              removeLayer(index)
                            }}
                          >
                            ×
                          </button>
                        </span>
                      ) : null}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center justify-between gap-1 text-[10px] font-normal opacity-90">
                    <span>
                      E={layer.module ?? '—'} MPa · ν={layer.poisson ?? '—'}
                      {layer.meta?.module?.source_type ? ` · ${
                        layer.meta.module.source_type === 'ftp'
                          ? (isFtpMaterial(resolveLayerMaterial(materials, layer)) ? 'FTP' : 'autre fiche')
                          : layer.meta.module.source_type === 'normative' ? 'Normatif'
                          : layer.meta.module.source_type === 'catalog' ? 'Catalogue'
                            : layer.meta.module.source_type === 'user_input' ? 'Manuel'
                              : layer.meta.module.source_type
                      }` : ''}
                    </span>
                    {layerMissing.length ? (
                      <span className="shrink-0 rounded bg-red-600 px-1 py-0.5 text-[9px] font-black uppercase tracking-wide text-white">
                        {layerMissing.map((item) => item.label).join(' · ')}
                      </span>
                    ) : layer.assise ? <span className="rounded bg-white/20 px-1">Assise</span> : null}
                  </div>
                  {!readOnly && !pf && ep != null ? (
                    <div
                      className={`absolute bottom-0 left-0 right-0 h-2 cursor-ns-resize ${dragIndex === index ? 'bg-white/50' : 'bg-white/0 hover:bg-white/30'}`}
                      onPointerDown={(e) => startDrag(index, e)}
                      title="Glisser pour modifier l’épaisseur"
                    />
                  ) : null}
                </div>
                {/* Interface sous la couche (sauf dernière) */}
                {index < layers.length - 1 ? (
                  <div className="flex items-center gap-1 bg-[#eef2f7] px-1 py-0.5">
                    {!readOnly ? (
                      <button
                        type="button"
                        className="flex h-5 w-5 items-center justify-center rounded bg-emerald-600 text-[12px] font-bold text-white"
                        title={isUnboundLayer(layer)
                          ? 'Ajouter une couche GNT/sol sous cette interface'
                          : 'Ajouter une couche sous cette interface'}
                        onClick={() => addLayerBelow(index)}
                      >
                        +
                      </button>
                    ) : null}
                    <button
                      type="button"
                      disabled={readOnly}
                      onClick={(e) => cycleInterface(index, e)}
                      className={`flex flex-1 items-center justify-center gap-2 rounded px-2 py-0.5 text-[10px] font-semibold text-white ${layerMissing.some((item) => item.field === 'interface_inf') ? 'ring-2 ring-red-600 ring-offset-1' : ''}`}
                      style={{ background: ifaceColor }}
                      title={unboundPair
                        ? 'Entre granulaires : aucune → géotextile'
                        : 'Cliquer pour changer l’interface (collé → semi → glissant → géotextile)'}
                    >
                      {unboundPair ? `Contact : ${iface}` : `Interface : ${iface}`}
                      {layerMissing.some((item) => item.field === 'interface_inf') ? ' — manquante' : ''}
                    </button>
                  </div>
                ) : null}
              </div>
            )
          })}
          {(platform.classe_visee || platform.plateforme?.classe_plateforme_visee || platform.arase || platform.module_pf) && !layers.some(isPfLayer) ? (
            <div
              className={`flex h-9 cursor-pointer items-center justify-between px-2 text-[10px] font-semibold text-white ${gaps.platformFields.length ? 'bg-red-700 ring-2 ring-inset ring-red-300' : 'bg-[#64748b]'}`}
              onClick={() => {
                setSelectedIndex(-1)
              }}
            >
              <span>Arase {platform.arase?.E || platform.module_pf || platform.arase?.module ? `${platform.arase?.E || platform.module_pf || platform.arase?.module} MPa` : '∞'}</span>
              <span>
                {gaps.platformFields.length
                  ? gaps.platformFields.map((item) => item.label).join(' · ')
                  : (platform.classe_visee || platform.plateforme?.classe_plateforme_visee ? `PF visée ${platform.classe_visee || platform.plateforme?.classe_plateforme_visee}` : '')}
              </span>
            </div>
          ) : null}
        </div>
        <div className="text-[11px] text-text-muted">
          Σ épaisseurs finies : <strong className="text-text">{Math.round(totalEp * 10) / 10} cm</strong>
          {' · '}
          Assise : {layers.filter((l) => l.assise && !isPfLayer(l)).map((l) => l.materiau || '?').join(' + ') || '—'}
        </div>
        <div className="flex flex-wrap gap-2 text-[10px] text-text-muted">
          {Object.entries(INTERFACE_COLORS).map(([k, c]) => (
            <span key={k} className="inline-flex items-center gap-1">
              <span className="inline-block h-2 w-3 rounded" style={{ background: c }} /> {k}
            </span>
          ))}
          <span className="inline-flex items-center gap-1"><OriginBadge origin="biblio" onLight /> biblio</span>
          <span className="inline-flex items-center gap-1"><OriginBadge origin="ftp" onLight /> FTP</span>
          <span className="inline-flex items-center gap-1"><OriginBadge origin="manuel" onLight /> manuel</span>
        </div>
      </div>

      {/* Panneau propriétés */}
      <div className="min-w-0 rounded-lg border border-[#dbe1ea] bg-white p-2.5">
        {selectedIndex < 0 ? (
          <div className="space-y-2">
            <div className="text-[11px] font-black uppercase tracking-wide text-[#003170]">Plateforme</div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Classe PF visée" hint="Tête de plateforme — n'écrase pas E arase, n'alimente pas ks">
                <Select
                  className="w-full"
                  value={platform.plateforme?.classe_plateforme_visee || platform.plateforme?.classe_visee || platform.classe_visee || ''}
                  disabled={readOnly}
                  onChange={(e) => {
                    const value = e.target.value
                    const family = pf2PlusFamily(value)
                    const plateforme = {
                      ...(platform.plateforme || {}),
                      classe_plateforme_visee: value,
                    }
                    if (family && !platform.plateforme?.classe_plateforme) {
                      plateforme.classe_plateforme = family
                    }
                    onChangePlatform?.({
                      ...platform,
                      plateforme,
                    })
                  }}
                >
                  <option value="">Choisir…</option>
                  {plateformes.map((pf) => (
                    <option key={pf.classe} value={pf.classe}>
                      {pf.classe}{pf.module != null ? ` · E conv. ${Math.round(Number(pf.module))} MPa` : ''}
                    </option>
                  ))}
                </Select>
                {!readOnly ? (() => {
                  const key = platform.plateforme?.classe_plateforme_visee || platform.plateforme?.classe_visee || platform.classe_visee
                  const pf = plateformes.find((p) => p.classe === key)
                  if (pf?.module == null) return null
                  const proposed = Math.round(Number(pf.module))
                  const current = Number(platform.plateforme?.module_plateforme_calcul)
                  if (Number.isFinite(current) && current === proposed) return null
                  return (
                    <Button
                      size="sm"
                      className="mt-1"
                      onClick={() => onChangePlatform?.({
                        ...platform,
                        plateforme: {
                          ...(platform.plateforme || {}),
                          classe_plateforme: key,
                          module_plateforme_calcul: proposed,
                        },
                      })}
                    >
                      Retenir {key} pour ks (E conv. {proposed} MPa) — sans toucher l'arase
                    </Button>
                  )
                })() : null}
                {pf2PlusFamily(platform.plateforme?.classe_plateforme || platform.plateforme?.classe_plateforme_visee || platform.classe_visee) ? (
                  <p className="mt-1 text-[10px] leading-snug text-text-muted">
                    Défaut PF2+ / PF2QS : E = 80 MPa, ks = 1/1,065. Une autre valeur saisie remplace ce défaut et reste tracée. La classe n'est pas renommée en PF2.
                  </p>
                ) : null}
              </Field>
              <Field label="Module E arase (MPa)" hint="Young — calcul Burmister (≠ EV2)" missing={platformMissing('arase_e')}>
                <Input
                  className={platformMissing('arase_e') ? MISSING_INPUT : ''}
                  value={platform.arase?.E ?? platform.module_pf ?? platform.arase?.module ?? ''}
                  disabled={readOnly}
                  onChange={(e) => onChangePlatform?.({
                    ...platform,
                    module_source: 'explicit',
                    arase: { ...(platform.arase || {}), E: e.target.value, module: e.target.value, module_source: 'explicit' },
                  })}
                />
              </Field>
              <Field label="EV2 objectif (MPa)" hint="Objectif de réception — pas un module d'arase">
                <Input
                  value={platform.plateforme?.EV2_objectif ?? platform.plateforme?.ev2_objectif ?? ''}
                  disabled={readOnly}
                  onChange={(e) => onChangePlatform?.({
                    ...platform,
                    plateforme: { ...(platform.plateforme || {}), EV2_objectif: e.target.value },
                  })}
                />
              </Field>
              <Field label="EV2 plateforme mesurée (MPa)" hint="Plaque / réception — n'alimente pas E tant que vous ne l'appliquez pas" missing={platformMissing('ev2')}>
                <Input
                  className={platformMissing('ev2') ? MISSING_INPUT : ''}
                  value={platform.plateforme?.EV2_plateforme_mesure ?? platform.ev2 ?? ''}
                  disabled={readOnly}
                  onChange={(e) => onChangePlatform?.({
                    ...platform,
                    ev2: e.target.value,
                    plateforme: { ...(platform.plateforme || {}), EV2_plateforme_mesure: e.target.value, EV2_plateforme: e.target.value },
                  })}
                />
                {!readOnly ? (
                  <Button
                    size="sm"
                    className="mt-1"
                    disabled={!Number(platform.plateforme?.EV2_plateforme_mesure ?? platform.ev2)}
                    onClick={() => {
                      const n = Number(platform.plateforme?.EV2_plateforme_mesure ?? platform.ev2)
                      if (!Number.isFinite(n) || n <= 0) return
                      onChangePlatform?.({
                        ...platform,
                        module_source: 'from_ev2',
                        ev2_to_e_factor: 2,
                        arase: { ...(platform.arase || {}), E: Math.round(n * 2), module: Math.round(n * 2), module_source: 'from_ev2' },
                      })
                    }}
                  >
                    Appliquer E = 2×EV2 à l'arase
                  </Button>
                ) : null}
              </Field>
              <Field label="Module PF de calcul (MPa)" hint="Seul ce module (ou la classe PF de calcul) alimente ks" missing={platformMissing('module_plateforme_calcul')}>
                <Input
                  className={platformMissing('module_plateforme_calcul') ? MISSING_INPUT : ''}
                  value={platform.plateforme?.module_plateforme_calcul ?? ''}
                  disabled={readOnly}
                  onChange={(e) => onChangePlatform?.({
                    ...platform,
                    plateforme: { ...(platform.plateforme || {}), module_plateforme_calcul: e.target.value || null },
                  })}
                />
              </Field>
              <Field label="Poisson" missing={platformMissing('poisson')}>
                <Input
                  className={platformMissing('poisson') ? MISSING_INPUT : ''}
                  value={platform.poisson ?? ''}
                  disabled={readOnly}
                  onChange={(e) => onChangePlatform?.({ ...platform, poisson: e.target.value })}
                />
              </Field>
            </div>
            <p className="text-[12px] text-text-muted">
              L'arase (E Young du demi-espace) n'est pas la classe PF visée en tête de forme.
              ks n'utilise que classe_plateforme ou module_plateforme_calcul — jamais arase.E, EV2 ou la classe visée.
            </p>
          </div>
        ) : selected ? (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-black uppercase tracking-wide text-[#003170]">
                <span>
                  Couche {selected.ordre || selectedIndex + 1}
                  {selectedIsPf ? ' · Plateforme' : ''}
                  {selected.materiau ? ` · ${selected.materiau}` : ''}
                </span>
                <OriginBadge origin={materialOrigin(selected, materials)} onLight />
              </div>
              {!readOnly && !selectedIsPf ? (
                <label className="inline-flex items-center gap-2 text-[12px]">
                  <input
                    type="checkbox"
                    checked={!!selected.assise}
                    onChange={() => toggleAssise(selectedIndex)}
                  />
                  Appartient à l’assise
                </label>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Bibliothèque" hint="Catalogue 1998 / NF 2011 / NF 2019 / Autre">
                <Select
                  className="w-full"
                  value={selected.bibliotheque || 'NF P98-086 2019'}
                  disabled={readOnly}
                  onChange={(e) => switchBibliotheque(selectedIndex, e.target.value)}
                >
                  {bibliotheques.map((b) => (
                    <option key={b.id} value={b.id}>{b.label}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Famille">
                <Select
                  className="w-full"
                  value={selected.famille || ''}
                  disabled={readOnly}
                  onChange={(e) => {
                    const famille = e.target.value
                    const nextLayer = { ...selected, famille }
                    const lower = layers[selectedIndex + 1] || { famille: 'plateforme', materiau: 'PF' }
                    const iface = normalizeInterfaceValue(
                      isUnboundLayer(nextLayer) ? 'aucune' : (selected.interface_inf || 'unknown'),
                      nextLayer,
                      lower,
                    )
                    patchLayer(selectedIndex, { famille, interface_inf: iface })
                  }}
                >
                  <option value="">Toutes…</option>
                  {families.map((f) => (
                    <option key={f.id} value={f.id}>{f.label}</option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Matériau (bibliothèque / FTP)"
                hint="Origine indiquée dans la liste · Manuel = saisie libre"
                warn={moduleMismatch ? `Module E ≠ catalogue (${catalogModule} MPa)` : ''}
              >
                <div className="flex items-center gap-2">
                  <Select
                    className="w-full"
                    value={selectedMaterialKey}
                    disabled={readOnly}
                    onChange={(e) => applyMaterial(selectedIndex, e.target.value)}
                  >
                    <option value="">Choisir…</option>
                    {materialsForSelected.map((mat) => {
                      const src = String(mat.source || '').toLowerCase()
                      const tag = src.includes('ftp') || src === 'labo' ? 'FTP' : 'Biblio'
                      return (
                        <option key={materialOptionKey(mat)} value={materialOptionKey(mat)}>
                          [{tag}] {mat.label || mat.code}
                          {mat.module != null ? ` · E=${Math.round(Number(mat.module))}` : ''}
                          {mat.eps6 != null ? ` · ε6=${mat.eps6}` : ''}
                          {mat.centrale ? ` · ${mat.centrale}` : ''}
                        </option>
                      )
                    })}
                  </Select>
                  <OriginBadge origin={materialOrigin(selected, materials)} onLight />
                </div>
                <div className="mt-1 flex flex-wrap gap-1">
                  <Button size="sm" disabled={readOnly} onClick={() => resetKind('ftp')}>Réinitialiser à la FTP</Button>
                  <Button size="sm" disabled={readOnly} onClick={() => resetKind('normative')}>Réinitialiser au normatif</Button>
                  <Button size="sm" disabled={readOnly} onClick={() => resetKind('catalog')}>Appliquer le catalogue — à confirmer</Button>
                </div>
              </Field>
              {!selectedIsPf ? (
              <div className="sm:col-span-2">
                <FtpStatusBanner
                  ftpAvailable={layerFtpAvailable(selected, ftpSheet(selected, materials))}
                  ftpRef={ftpReferenceOf(ftpSheet(selected, materials))}
                  materialCode={selected.materiau}
                  sourceStatus={materialSourceForLayer(selected, ftpSheet(selected, materials)).material_source_status}
                />
              </div>
              ) : null}
              <Field label="Matériau (libre)" hint="Hors FTP / bibliothèque → marque Manuel">
                <Input
                  value={selected.materiau ?? ''}
                  disabled={readOnly}
                  onChange={(e) => {
                    const materiau = e.target.value
                    const sameMaterial = baseMaterialCode(materiau) === baseMaterialCode(selected.materiau)
                    const meta = { ...(selected.meta || {}) }
                    const patch = {
                      materiau,
                      modified_manually: true,
                      from_library: false,
                      source: 'manuel',
                      ftp_url: '',
                      material_id: sameMaterial ? selected.material_id : '',
                      ftp_reference: sameMaterial ? selected.ftp_reference : '',
                      ftp_available: false,
                    }
                    if (!sameMaterial) {
                      PROPERTY_FIELDS.forEach((field) => {
                        const rec = meta[field.id]
                        if (!rec) return
                        const fromFtp = rec.source_type === 'ftp' || rec.entry_mode === 'applied_from_ftp'
                        const refs = { ...(rec.references || {}) }
                        delete refs.ftp
                        if (!fromFtp) {
                          meta[field.id] = { ...rec, references: refs }
                          return
                        }
                        meta[field.id] = { value: null, status: 'missing', references: refs }
                        patch[field.id] = null
                      })
                      patch.meta = meta
                    }
                    patchLayer(selectedIndex, patch)
                  }}
                />
              </Field>
              <Field label="Fonction">
                <Select
                  className="w-full"
                  value={selected.fonction || ''}
                  disabled={readOnly}
                  onChange={(e) => patchLayer(selectedIndex, { fonction: e.target.value })}
                >
                  <option value="">—</option>
                  <option value="Roulement">Roulement</option>
                  <option value="Liaison">Liaison</option>
                  <option value="Assise">Assise</option>
                  <option value="Fondation">Fondation</option>
                  <option value="Forme">Forme</option>
                  <option value="Arase">Arase</option>
                  <option value="Plateforme">Plateforme</option>
                </Select>
              </Field>
              <Field label="Fonction structurale" hint="Critère εt : assise / couche unique">
                <Select
                  className="w-full"
                  value={selected.fonction_structurale || ''}
                  disabled={readOnly}
                  onChange={(e) => patchLayer(selectedIndex, { fonction_structurale: e.target.value })}
                >
                  <option value="">(déduite de la fonction)</option>
                  <option value="roulement">roulement</option>
                  <option value="liaison">liaison</option>
                  <option value="assise">assise</option>
                  <option value="fondation">fondation</option>
                  <option value="couche_unique">couche_unique</option>
                  <option value="autre">autre</option>
                  <option value="non_structural">non_structural</option>
                </Select>
              </Field>
              <Field label="Épaisseur" hint="Pas ±1 cm · précision mm au clavier" missing={selectedMissing('epaisseur')}>
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    className={`min-w-[6rem] flex-1 ${selectedMissing('epaisseur') ? MISSING_INPUT : ''}`}
                    value={selected.epaisseur ?? ''}
                    disabled={readOnly || selectedIsPf}
                    placeholder={selectedIsPf ? '∞' : 'ex. 5'}
                    onChange={(e) => {
                      const raw = e.target.value
                      if (raw === '' || raw === '.') {
                        patchLayer(selectedIndex, { epaisseur: raw, modified_manually: true })
                        return
                      }
                      const n = Number(raw)
                      if (!Number.isFinite(n)) return
                      patchLayer(selectedIndex, {
                        epaisseur: Math.max(0, n),
                        modified_manually: true,
                      })
                    }}
                  />
                  <span className="shrink-0 text-[12px] font-semibold text-text-muted">cm</span>
                  <Button
                    size="sm"
                    disabled={readOnly || selectedIsPf}
                    onClick={() => patchLayer(selectedIndex, {
                      epaisseur: Math.max(0.1, Math.round(((toNum(selected.epaisseur) || 0) - 1) * 10) / 10),
                      modified_manually: true,
                    })}
                  >
                    −1 cm
                  </Button>
                  <Button
                    size="sm"
                    disabled={readOnly || selectedIsPf}
                    onClick={() => patchLayer(selectedIndex, {
                      epaisseur: Math.round(((toNum(selected.epaisseur) || 0) + 1) * 10) / 10,
                      modified_manually: true,
                    })}
                  >
                    +1 cm
                  </Button>
                </div>
              </Field>
              {PROPERTY_FIELDS.filter((field) => !field.bituminous || isBituminousFamily(selected, catalogForCode(catalogs, selected.materiau))).map((field) => (
                <PropertyPicker
                  key={field.id}
                  field={field}
                  layer={selected}
                  refs={layerPropertyRefs(selected, field.id)}
                  readOnly={readOnly}
                  missing={selectedMissing(field.id)}
                  onKind={(kind) => applyPropertyKind(field.id, kind)}
                  onCustom={(raw) => patchFatigueInput(field.id, raw)}
                  onReset={(kind) => applyPropertyKind(field.id, kind)}
                />
              ))}
              {isBituminousFamily(selected, catalogForCode(catalogs, selected.materiau)) ? (
                <Field
                  label="θeq (°C)"
                  hint="Température équivalente du projet. Si θeq = 15 °C, Eθ peut être pris égal à E15 via une règle explicite."
                >
                  <Input
                    value={selected.theta_eq ?? ''}
                    disabled={readOnly}
                    placeholder="—"
                    onChange={(e) => {
                      const raw = e.target.value
                      const theta = raw === '' ? null : Number(raw)
                      const patch = { theta_eq: Number.isFinite(theta) ? theta : null }
                      const et = selected.meta?.e_theta
                      if (et?.entry_mode === 'applied_rule' && et?.rule === 'Eθ = E15 lorsque θeq = 15 °C' && theta !== 15) {
                        patch.e_theta = null
                        patch.meta = {
                          ...(selected.meta || {}),
                          e_theta: { ...et, value: null, status: 'missing' },
                        }
                      }
                      patchLayer(selectedIndex, patch)
                    }}
                  />
                </Field>
              ) : null}
              <Field
                label="Température (°C)"
                hint="Valeur informative — non utilisée dans le calcul actuel"
                warn={tempWarn}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    className="min-w-[5rem] flex-1"
                    value={selected.temperature_calcul ?? ''}
                    disabled={readOnly}
                    onChange={(e) => patchLayer(selectedIndex, { temperature_calcul: e.target.value })}
                  />
                  <Button
                    size="sm"
                    disabled={readOnly}
                    onClick={() => patchLayer(selectedIndex, {
                      temperature_calcul: Math.max(-15, (toNum(selected.temperature_calcul) ?? 15) - 1),
                    })}
                  >
                    −1 °C
                  </Button>
                  <Button
                    size="sm"
                    disabled={readOnly}
                    onClick={() => patchLayer(selectedIndex, {
                      temperature_calcul: Math.min(60, (toNum(selected.temperature_calcul) ?? 15) + 1),
                    })}
                  >
                    +1 °C
                  </Button>
                </div>
              </Field>
              <Field
                label="Fréquence (Hz)"
                hint="Valeur informative — non utilisée dans le calcul actuel"
                warn={freqWarn}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    className="min-w-[5rem] flex-1"
                    value={selected.frequence ?? ''}
                    disabled={readOnly}
                    onChange={(e) => patchLayer(selectedIndex, { frequence: e.target.value })}
                  />
                  <Button
                    size="sm"
                    disabled={readOnly}
                    onClick={() => patchLayer(selectedIndex, {
                      frequence: Math.max(2, (toNum(selected.frequence) ?? 10) - 1),
                    })}
                  >
                    −1 Hz
                  </Button>
                  <Button
                    size="sm"
                    disabled={readOnly}
                    onClick={() => patchLayer(selectedIndex, {
                      frequence: Math.min(30, (toNum(selected.frequence) ?? 10) + 1),
                    })}
                  >
                    +1 Hz
                  </Button>
                </div>
              </Field>
              <Field
                label="Interface inférieure"
                  hint={
                    selected && isUnboundLayer(selected) && isUnboundLayer(layers[selectedIndex + 1] || {})
                      ? 'Entre GNT/sols : unknown / aucune / géotextile'
                      : 'unknown / collé / semi / glissant / géotextile — jamais collé par défaut'
                  }
                missing={selectedMissing('interface_inf')}
              >
                <Select
                  className={`w-full ${selectedMissing('interface_inf') ? MISSING_INPUT : ''}`}
                  value={normalizeInterfaceValue(
                    selected.interface_inf,
                    selected,
                    layers[selectedIndex + 1] || { famille: 'plateforme', materiau: 'PF' },
                  )}
                  disabled={readOnly}
                  onChange={(e) => patchLayer(selectedIndex, { interface_inf: e.target.value })}
                >
                  {interfaceOptionsForPair(
                    selected,
                    layers[selectedIndex + 1] || { famille: 'plateforme', materiau: 'PF' },
                  ).map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Classe / formulation">
                <Input
                  value={selected.classe ?? ''}
                  disabled={readOnly}
                  onChange={(e) => patchLayer(selectedIndex, { classe: e.target.value })}
                />
              </Field>
              <Field label="Formulation">
                <Input
                  value={selected.formulation ?? ''}
                  disabled={readOnly}
                  onChange={(e) => patchLayer(selectedIndex, { formulation: e.target.value })}
                />
              </Field>
            </div>
            <Field label="Commentaire / justification">
              <Textarea
                rows={2}
                value={selected.commentaire || selected.justification || ''}
                disabled={readOnly}
                onChange={(e) => patchLayer(selectedIndex, {
                  commentaire: e.target.value,
                  justification: e.target.value,
                })}
              />
            </Field>
          </div>
        ) : (
          <p className="text-[12px] text-text-muted">Sélectionnez une couche sur le schéma.</p>
        )}
      </div>
      </div>
    </div>
  )
}
