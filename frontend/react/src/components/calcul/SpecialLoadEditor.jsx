import { useEffect, useRef, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import SpecialLoadFatigue from '@/components/calcul/SpecialLoadFatigue'
import SpecialLoadPlot from '@/components/calcul/SpecialLoadPlot'

const IFACES = [
  ['a_definir', 'à définir'],
  ['collé', 'collée'],
  ['semi-collé', 'semi-collée'],
  ['glissant', 'glissante'],
  ['géotextile', 'géotextile'],
]

const MODULE_STATUTS = [
  ['', '—'],
  ['dossier', 'dossier'],
  ['hypothese', 'hypothèse'],
  ['mesure', 'mesuré'],
  ['a_confirmer', 'à confirmer'],
]

const GB_OPTIONS = [8, 9, 10, 11, 12]
const GNT_OPTIONS = [6, 8, 10]

function num(value) {
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function isGnt(layer) {
  return `${layer?.materiau || ''} ${layer?.famille || ''}`.toLowerCase().includes('gnt')
}

function axisCount(min, max, step) {
  const a = num(min)
  const b = num(max)
  const s = num(step)
  if (a == null || b == null || !(s > 0) || b < a) return null
  return Math.round((b - a) / s) + 1
}

function parseVariantLines(text) {
  return String(text || '')
    .split(/\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => line.split(/[+;/,\s]+/).map((item) => Number(item.replace(',', '.'))).filter((item) => Number.isFinite(item) && item > 0))
    .filter((row) => row.length)
}

function emptyWheel(index) {
  return { id: `R${index}`, x_m: '', y_m: '', force_kn: '', pressure_mpa: '', radius_m: '' }
}

export default function SpecialLoadEditor({
  params,
  layers,
  results,
  presets = [],
  gridSuggestions = {},
  busy = false,
  highlightMissing = false,
  onChangeParams,
  onChangeLayers,
  onCalculate,
  onMatrix,
  onApplyLoire,
}) {
  const fileRef = useRef(null)
  const [gbPick, setGbPick] = useState(GB_OPTIONS)
  const [gntPick, setGntPick] = useState(GNT_OPTIONS)
  const preparedVariants = params?.matrix_prepared?.variant_text || ''
  const [variantText, setVariantText] = useState(preparedVariants)
  const variantsSeeded = useRef(Boolean(preparedVariants))
  useEffect(() => {
    if (variantsSeeded.current || !preparedVariants) return
    variantsSeeded.current = true
    setVariantText(preparedVariants)
  }, [preparedVariants])
  const variantRows = parseVariantLines(variantText)
  const load = params.special_load || {}
  const wheels = Array.isArray(load.wheels) ? load.wheels : []
  const grid = params.special_grid || {}
  const previewStep = gridSuggestions.preview_step_m ?? 0.2
  const finalStep = gridSuggestions.final_step_m ?? 0.1
  const refineStep = gridSuggestions.refine_step_m ?? 0.025
  const refineSpan = gridSuggestions.refine_span_m ?? 0.2

  function patchLoad(partial) {
    onChangeParams({ ...params, special_load: { ...load, ...partial } })
  }

  function patchWheels(next) {
    patchLoad({ wheels: next })
  }

  function patchGrid(partial) {
    onChangeParams({ ...params, special_grid: { ...grid, ...partial } })
  }

  function patchWheel(index, key, value) {
    patchWheels(wheels.map((wheel, i) => (i === index ? { ...wheel, [key]: value } : wheel)))
  }

  function patchLayer(index, partial) {
    onChangeLayers(layers.map((layer, i) => (i === index ? { ...layer, ...partial } : layer)))
  }

  const totalKn = wheels.reduce((sum, wheel) => sum + (num(wheel.force_kn) || 0), 0)
  const nx = axisCount(grid.x_min, grid.x_max, grid.step_x)
  const ny = axisCount(grid.y_min, grid.y_max, grid.step_y)
  const nPoints = nx && ny ? nx * ny : null
  const calls = nPoints ? nPoints * wheels.length : null

  function boundsAroundWheels() {
    const ready = wheels.filter((wheel) => num(wheel.x_m) != null && num(wheel.y_m) != null)
    if (!ready.length) return null
    const margin = gridSuggestions.auto_margin_m ?? 0.5
    const pad = margin + Math.max(...ready.map((wheel) => num(wheel.radius_m) || 0))
    return {
      x_min: Math.min(...ready.map((wheel) => num(wheel.x_m))) - pad,
      x_max: Math.max(...ready.map((wheel) => num(wheel.x_m))) + pad,
      y_min: Math.min(...ready.map((wheel) => num(wheel.y_m))) - pad,
      y_max: Math.max(...ready.map((wheel) => num(wheel.y_m))) + pad,
    }
  }

  function radiusFromForce(force, pressure) {
    const f = num(force)
    const p = num(pressure)
    if (!(f > 0) || !(p > 0)) return null
    return Math.sqrt((f * 1000) / (Math.PI * p * 1e6))
  }

  function fillRadii() {
    patchWheels(wheels.map((wheel) => {
      const radius = radiusFromForce(wheel.force_kn, wheel.pressure_mpa)
      return radius == null ? wheel : { ...wheel, radius_m: Number(radius.toFixed(4)) }
    }))
  }

  function centerLoad() {
    const ready = wheels.filter((wheel) => num(wheel.x_m) != null && num(wheel.y_m) != null)
    if (!ready.length) return
    const mx = ready.reduce((sum, wheel) => sum + num(wheel.x_m), 0) / ready.length
    const my = ready.reduce((sum, wheel) => sum + num(wheel.y_m), 0) / ready.length
    patchWheels(wheels.map((wheel) => (
      num(wheel.x_m) == null ? wheel : { ...wheel, x_m: num(wheel.x_m) - mx, y_m: num(wheel.y_m) - my }
    )))
  }

  function exportScenario() {
    const blob = new Blob([JSON.stringify({
      label: load.scenario_label || 'charge spéciale',
      status: 'valeurs_projet_a_confirmer',
      wheels,
    }, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'charge-speciale.json'
    link.click()
    URL.revokeObjectURL(url)
  }

  function importScenario(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      try {
        const data = JSON.parse(String(reader.result || '{}'))
        const imported = Array.isArray(data.wheels) ? data.wheels : Array.isArray(data) ? data : null
        if (!imported) return
        patchLoad({
          wheels: imported,
          scenario_label: data.label || load.scenario_label || 'import',
          scenario_note: data.note || '',
          status: data.status || 'valeurs_projet_a_confirmer',
        })
      } catch {
        // Le message d'erreur est porté par l'absence de mise à jour.
      }
    }
    reader.readAsText(file)
  }

  const groups = [...new Set(presets.map((item) => item.group))]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => onApplyLoire?.(12, 8, { skeleton: true })}>Pré-remplir structure Loire 12+12 / GNT 8</Button>
        {GB_OPTIONS.map((value) => (
          <Button key={value} size="sm" onClick={() => onApplyLoire?.(value, num(layers.find(isGnt)?.epaisseur) || 8)}>
            {value}+{value} cm
          </Button>
        ))}
        {GNT_OPTIONS.map((value) => (
          <Button key={`gnt-${value}`} size="sm" onClick={() => onApplyLoire?.(num(layers.find((layer) => !isGnt(layer))?.epaisseur) || 12, value)}>
            GNT {value} cm
          </Button>
        ))}
      </div>

      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-text-muted">Scénario de saisie</p>
        <Select
          className="w-full"
          value={load.scenario_id || ''}
          onChange={(event) => {
            const preset = presets.find((item) => item.id === event.target.value)
            if (!preset) return
            patchLoad({
              scenario_id: preset.id,
              scenario_label: preset.label,
              scenario_note: preset.note,
              status: preset.status,
              wheels: preset.wheels.map((wheel) => ({ ...wheel })),
            })
          }}
        >
          <option value="">Choisir un scénario…</option>
          {groups.map((group) => (
            <optgroup key={group} label={group}>
              {presets.filter((item) => item.group === group).map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </optgroup>
          ))}
        </Select>
        {load.status && load.status !== 'valeurs_projet_a_confirmer' ? (
          <p className="mt-1 text-[12px] font-semibold text-[#003170]">{String(load.status).replaceAll('_', ' ')}</p>
        ) : (
          <p className="mt-1 text-[12px] font-semibold text-amber-950">Valeurs projet / à confirmer</p>
        )}
        {load.scenario_note ? <p className="text-[12px] text-text-muted">{load.scenario_note}</p> : null}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-[12px]">
          <thead className="bg-[#f1f5f9] text-[10px] uppercase tracking-wide text-text-muted">
            <tr>
              {['ID', 'X m', 'Y m', 'F kN', 'p MPa', 'rayon m', ''].map((label) => (
                <th key={label} className="px-1 py-1">{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {wheels.length ? null : highlightMissing ? (
              <tr>
                <td colSpan={7} className="bg-red-50 px-2 py-2 text-[12px] font-bold text-red-800">
                  Aucune roue — à renseigner ici pour pouvoir calculer.
                </td>
              </tr>
            ) : null}
            {wheels.map((wheel, index) => (
              <tr key={`${wheel.id}-${index}`} className="border-t border-[#e5e9f0]">
                {['id', 'x_m', 'y_m', 'force_kn', 'pressure_mpa', 'radius_m'].map((key) => {
                  const required = key === 'x_m' || key === 'y_m' || key === 'force_kn' || key === 'pressure_mpa'
                  const empty = wheel[key] == null || wheel[key] === ''
                  const missing = highlightMissing && required && empty
                  return (
                  <td key={key} className="px-1 py-1">
                    <Input
                      className={missing ? 'border-red-500 bg-red-50 ring-1 ring-red-400' : ''}
                      value={wheel[key] ?? ''}
                      onChange={(event) => patchWheel(index, key, event.target.value)}
                    />
                  </td>
                  )
                })}
                <td className="px-1 py-1 whitespace-nowrap">
                  <Button size="sm" onClick={() => patchWheels(wheels.filter((_, i) => i !== index))}>Supprimer</Button>
                  <Button
                    size="sm"
                    onClick={() => {
                      const copy = [...wheels]
                      copy.splice(index + 1, 0, { ...wheel, id: `${wheel.id || 'R'}-b` })
                      patchWheels(copy)
                    }}
                  >
                    Dupliquer
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => patchWheels([...wheels, emptyWheel(wheels.length + 1)])}>+ Ajouter roue</Button>
        <Button size="sm" onClick={fillRadii}>Calculer rayon F/p</Button>
        <Button size="sm" onClick={centerLoad}>Centrer le chargement</Button>
        <Button size="sm" onClick={() => fileRef.current?.click()}>Importer scénario</Button>
        <Button size="sm" onClick={exportScenario}>Exporter scénario</Button>
        <input ref={fileRef} type="file" accept="application/json" className="hidden" onChange={importScenario} />
      </div>
      <p className="text-[13px]">
        Poids total = {totalKn.toLocaleString('fr-FR', { maximumFractionDigits: 1 })} kN
        {' · '}
        { (totalKn / 9.81).toLocaleString('fr-FR', { maximumFractionDigits: 2 }) } t (somme des forces / 9,81)
      </p>

      <SpecialLoadPlot
        wheels={wheels}
        grid={grid}
        peakT={results?.special_load?.eps_t}
        peakZ={results?.special_load?.eps_z}
        fatigue={null}
      />

      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-text-muted">Interfaces</p>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          {layers.map((layer, index) => (
            <label key={`${layer.ordre}-${index}`} className="block text-[12px]">
              <span className="mb-1 block text-text-muted">Sous {layer.materiau || `couche ${layer.ordre || index + 1}`}</span>
              <Select
                className="w-full"
                value={layer.interface_inf || 'a_definir'}
                onChange={(event) => patchLayer(index, { interface_inf: event.target.value })}
              >
                {IFACES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </Select>
            </label>
          ))}
        </div>
        {params.interface_hypothese?.note ? (
          <p className="mt-1 text-[12px] text-[#003170]">{params.interface_hypothese.note}</p>
        ) : null}
        <p className="mt-1 text-[12px] text-text-muted">
          semi-collée / glissante sont actuellement représentées par un intercalaire numérique mince et non par une discontinuité exacte du noyau.
          « à définir » bloque le calcul.
        </p>
      </div>

      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-text-muted">GNT 0/20 de réglage</p>
        {layers.map((layer, index) => isGnt(layer) ? (
          <div key={`gnt-${index}`} className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <label className="text-[12px]">h cm
              <Input value={layer.epaisseur ?? ''} onChange={(event) => patchLayer(index, { epaisseur: event.target.value })} />
            </label>
            <label className="text-[12px]">Module GNT 0/20 [MPa]
              <Input value={layer.module ?? ''} onChange={(event) => patchLayer(index, { module: event.target.value })} />
            </label>
            <label className="text-[12px]">ν
              <Input value={layer.poisson ?? ''} onChange={(event) => patchLayer(index, { poisson: event.target.value })} />
            </label>
            <label className="text-[12px]">Statut
              <Select
                className="w-full"
                value={layer.meta?.module_statut || ''}
                onChange={(event) => patchLayer(index, { meta: { ...(layer.meta || {}), module_statut: event.target.value } })}
              >
                {MODULE_STATUTS.map(([id, label]) => <option key={id || 'vide'} value={id}>{label}</option>)}
              </Select>
            </label>
            {layer.commentaire ? <p className="col-span-full text-[12px] text-text-muted">{layer.commentaire}</p> : null}
          </div>
        ) : null)}
        {!layers.some(isGnt) ? <p className="text-[12px] text-text-muted">Aucune couche GNT dans la structure.</p> : null}
        <p className="mt-1 text-[12px] text-text-muted">E et ν absents : calcul bloqué. Le module de la PF n&apos;est pas recopié.</p>
      </div>

      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-text-muted">Grille</p>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
          {[
            ['x_min', 'X min'],
            ['x_max', 'X max'],
            ['y_min', 'Y min'],
            ['y_max', 'Y max'],
            ['step_x', 'pas X'],
            ['step_y', 'pas Y'],
          ].map(([key, label]) => (
            <label key={key} className="text-[12px]">{label}
              <Input value={grid[key] ?? ''} onChange={(event) => patchGrid({ [key]: event.target.value })} />
            </label>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button size="sm" onClick={() => patchGrid({ ...(boundsAroundWheels() || {}), step_x: num(grid.step_x) || previewStep, step_y: num(grid.step_y) || previewStep })}>AUTO autour du chargement</Button>
          <Button size="sm" onClick={() => patchGrid({ ...(boundsAroundWheels() || {}), step_x: previewStep, step_y: previewStep, refine: false })}>PREVIEW</Button>
          <Button size="sm" onClick={() => patchGrid({ step_x: finalStep, step_y: finalStep, refine: true, refine_span_m: refineSpan, refine_step_m: refineStep })}>FINAL</Button>
        </div>
        <p className="mt-1 text-[12px] text-text-muted">
          {nPoints ? `${nPoints} points · ${wheels.length} roues · ${calls} appels noyau estimés avant raffinement.` : 'Grille incomplète.'}
          {' '}Le pas de 0,025 m est réservé au raffinement local, pas au premier balayage.
        </p>
        <label className="mt-1 flex items-center gap-2 text-[12px]">
          <input
            type="checkbox"
            checked={Boolean(grid.refine)}
            onChange={(event) => patchGrid({ refine: event.target.checked, refine_span_m: grid.refine_span_m || refineSpan, refine_step_m: grid.refine_step_m || refineStep })}
          />
          Raffinement local autour du maximum
        </label>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button variant="primary" size="sm" disabled={busy} onClick={onCalculate}>
          {busy ? 'Calcul en cours…' : 'Calculer la charge spéciale'}
        </Button>
      </div>

      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-text-muted">Matrice de sensibilité</p>
        {params.matrix_prepared?.statut ? (
          <p className="mb-1 text-[12px] font-semibold text-[#003170]">
            {String(params.matrix_prepared.statut).replaceAll('_', ' ')}
            {params.matrix_prepared.launched === false ? ' — matrice non lancée' : ''}
          </p>
        ) : null}
        <label className="mb-2 block text-[12px]">
          Variantes libres — une ligne par structure, épaisseurs des couches finies en cm séparées par +
          <textarea
            className="mt-1 w-full rounded border border-[#dbe1ea] px-2 py-1 font-mono text-[12px]"
            rows={3}
            placeholder={'6+14\n7+13+8\n5+9+12+6'}
            value={variantText}
            onChange={(event) => setVariantText(event.target.value)}
          />
        </label>
        <p className="mb-1 text-[11px] text-text-muted">Raccourci de saisie : deux couches liées de même épaisseur et une couche non liée. Ce n&apos;est pas une limite du calcul.</p>
        <div className="flex flex-wrap gap-3 text-[12px]">
          <span>Liées</span>
          {GB_OPTIONS.map((value) => (
            <label key={value} className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={gbPick.includes(value)}
                onChange={(event) => setGbPick((prev) => (event.target.checked ? [...prev, value].sort((a, b) => a - b) : prev.filter((item) => item !== value)))}
              />
              {value}+{value}
            </label>
          ))}
          <span>GNT</span>
          {GNT_OPTIONS.map((value) => (
            <label key={value} className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={gntPick.includes(value)}
                onChange={(event) => setGntPick((prev) => (event.target.checked ? [...prev, value].sort((a, b) => a - b) : prev.filter((item) => item !== value)))}
              />
              {value} cm
            </label>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button size="sm" disabled={busy || (!variantRows.length && (!gbPick.length || !gntPick.length))} onClick={() => onMatrix?.(gbPick, gntPick, variantRows)}>
            {busy ? 'Calcul en cours…' : 'Calculer la matrice mécanique'}
          </Button>
        </div>
        <p className="mt-1 text-[12px] text-text-muted">Le dommage Reach Stacker du dossier est le résultat alize_mobile_damage. Cette fiche ne relance pas l&apos;ancien moteur de fatigue.</p>
      </div>

      <SpecialLoadFatigue
        params={params}
        presets={presets}
        onChangeParams={onChangeParams}
      />
    </div>
  )
}
