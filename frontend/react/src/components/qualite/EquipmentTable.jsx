import { useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { useResizableColumns } from '@/hooks/useResizableColumns'
import { qualiteApi } from '@/services/api'
import EquipmentQualifyBar from './EquipmentQualifyBar'
import {
  EQUIPMENT_STATUSES,
  MISSING_VALUE,
  USAGE_SCOPES,
  EquipmentStatusBadge,
  SituationBadge,
  formatDue,
  normalizeEquipmentStatus,
  worstStatusRow,
} from './metrologyUi'

function useDebounced(delay = 250) {
  const [value, setValue] = useState('')
  const [debounced, setDebounced] = useState('')
  const timer = useRef(null)
  function onChange(next) {
    setValue(next)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setDebounced(next), delay)
  }
  return { value, debounced, onChange }
}

function isBlank(value) {
  return !String(value || '').trim()
}

const COLUMN_HEADINGS = [
  'Code',
  'Désignation',
  'Type matériel',
  'Usage',
  'Laboratoire',
  'Lieu',
  'N° série',
  'État matériel',
  'Suivi métrologique',
  'Situation métrologique',
  'Prochaine échéance',
]
const COLUMN_WIDTHS = [44, 120, 320, 180, 160, 180, 100, 120, 130, 90, 170, 140]

export default function EquipmentTable({ laboCode = '', onOpen, onCreate, onReprise }) {
  const qc = useQueryClient()
  const search = useDebounced()
  const [labo, setLabo] = useState(laboCode || '')
  const [lieu, setLieu] = useState('')
  const [equipmentType, setEquipmentType] = useState('')
  const [usage, setUsage] = useState('')
  const [status, setStatus] = useState('')
  const [followUp, setFollowUp] = useState('')
  const [situation, setSituation] = useState('')
  const [selected, setSelected] = useState(() => new Set())
  const [qualifyError, setQualifyError] = useState('')
  const { widths, getColProps } = useResizableColumns(COLUMN_WIDTHS)
  const { activeLabs, labLine } = useLaboratoireCatalog()

  const { data: rows = [], isLoading } = useQuery({
    queryKey: ['qualite-equipment', search.debounced, labo === MISSING_VALUE ? '' : labo],
    queryFn: () => qualiteApi.equipment.list({
      search: search.debounced,
      labo_code: labo && labo !== MISSING_VALUE ? labo : '',
    }),
  })
  const { data: statusRows = [] } = useQuery({
    queryKey: ['qualite-metrology-status', 'park'],
    queryFn: () => qualiteApi.metrology.status({ include_inactive: true, include_not_applicable: true }),
  })
  const { data: suggestions = [] } = useQuery({
    queryKey: ['qualite-equipment-type-suggestions'],
    queryFn: () => qualiteApi.equipment.typeSuggestions(),
    staleTime: 60_000,
  })
  const suggestionById = useMemo(() => {
    const map = new Map()
    for (const item of suggestions) map.set(Number(item.equipment_id), item.suggested_type)
    return map
  }, [suggestions])

  const qualifyMut = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.qualify({ ids: [...selected], ...payload }),
    onSuccess: () => {
      setQualifyError('')
      setSelected(new Set())
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-suggestions'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-catalog'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
    },
    onError: (error) => setQualifyError(error.message || 'Qualification impossible'),
  })
  const applyMut = useMutation({
    mutationFn: (ids) => qualiteApi.equipment.applyTypeSuggestions(ids),
    onSuccess: () => {
      setQualifyError('')
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-suggestions'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-catalog'] })
    },
    onError: (error) => setQualifyError(error.message || 'Application impossible'),
  })

  const byEquipment = useMemo(() => {
    const grouped = new Map()
    for (const row of statusRows) {
      const list = grouped.get(row.equipment_id) || []
      list.push(row)
      grouped.set(row.equipment_id, list)
    }
    return grouped
  }, [statusRows])

  const typeOptions = useMemo(() => {
    const values = new Set(rows.map((row) => String(row.equipment_type || '').trim()).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [rows])

  const lieuOptions = useMemo(() => {
    const values = new Set(rows.map((row) => String(row.lieu || '').trim()).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [rows])

  const situationOptions = useMemo(() => {
    const values = new Set()
    for (const row of statusRows) {
      if (row.metrology_situation) values.add(row.metrology_situation)
    }
    return [...values]
  }, [statusRows])

  const statusOptions = useMemo(() => {
    const extra = new Set()
    for (const row of rows) {
      const normalized = normalizeEquipmentStatus(row.status)
      if (normalized && !EQUIPMENT_STATUSES.includes(normalized)) extra.add(normalized)
    }
    return [...EQUIPMENT_STATUSES, ...extra]
  }, [rows])

  const visible = rows.filter((row) => {
    if (equipmentType === MISSING_VALUE && !isBlank(row.equipment_type)) return false
    if (equipmentType && equipmentType !== MISSING_VALUE && String(row.equipment_type || '') !== equipmentType) return false
    if (labo === MISSING_VALUE && !isBlank(row.labo_code)) return false
    if (lieu === MISSING_VALUE && !isBlank(row.lieu)) return false
    if (lieu && lieu !== MISSING_VALUE && String(row.lieu || '').trim() !== lieu) return false
    if (usage && String(row.usage_scope || '') !== usage) return false
    if (status && normalizeEquipmentStatus(row.status) !== status) return false
    if (followUp === 'oui' && !row.metrology_required) return false
    if (followUp === 'non' && row.metrology_required) return false
    if (situation) {
      const current = worstStatusRow(byEquipment.get(row.uid) || [])
      if (current?.metrology_situation !== situation) return false
    }
    return true
  })

  const visibleIds = visible.map((row) => row.uid)
  const allVisibleSelected = visibleIds.length > 0 && visibleIds.every((id) => selected.has(id))

  function toggle(id) {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function toggleVisible() {
    setSelected((current) => {
      const next = new Set(current)
      if (allVisibleSelected) visibleIds.forEach((id) => next.delete(id))
      else visibleIds.forEach((id) => next.add(id))
      return next
    })
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden min-h-0">
      <div className="flex items-center gap-2 px-4 py-2.5 bg-surface border-b border-border shrink-0 flex-wrap">
        <Input
          value={search.value}
          onChange={(event) => search.onChange(event.target.value)}
          placeholder="Code, désignation, n° série, type"
          className="w-[240px]"
        />
        <Select value={labo} onChange={(event) => setLabo(event.target.value)} className="text-sm">
          <option value="">— Laboratoire —</option>
          <option value={MISSING_VALUE}>Laboratoire non renseigné</option>
          {activeLabs.map((lab) => (
            <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{labLine(lab.code)}</option>
          ))}
        </Select>
        <Select value={lieu} onChange={(event) => setLieu(event.target.value)} className="text-sm">
          <option value="">— Lieu —</option>
          <option value={MISSING_VALUE}>Lieu non renseigné</option>
          {lieuOptions.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <Select value={equipmentType} onChange={(event) => setEquipmentType(event.target.value)} className="text-sm">
          <option value="">— Type matériel —</option>
          <option value={MISSING_VALUE}>Type non renseigné</option>
          {typeOptions.map((type) => <option key={type}>{type}</option>)}
        </Select>
        <Select value={usage} onChange={(event) => setUsage(event.target.value)} className="text-sm">
          <option value="">— Usage —</option>
          {USAGE_SCOPES.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <Select value={status} onChange={(event) => setStatus(event.target.value)} className="text-sm">
          <option value="">— État matériel —</option>
          {statusOptions.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <Select value={followUp} onChange={(event) => setFollowUp(event.target.value)} className="text-sm">
          <option value="">— Suivi métrologique —</option>
          <option value="oui">Oui</option>
          <option value="non">Non</option>
        </Select>
        <Select value={situation} onChange={(event) => setSituation(event.target.value)} className="text-sm">
          <option value="">— Situation métrologique —</option>
          {situationOptions.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <span className="text-xs text-text-muted ml-auto">{visible.length} matériel{visible.length !== 1 ? 's' : ''}</span>
        {onReprise ? <Button size="sm" onClick={onReprise}>Reprise inventaire</Button> : null}
        <Button size="sm" variant="primary" onClick={onCreate}>+ Ajouter</Button>
      </div>
      {selected.size > 0 && (
        <EquipmentQualifyBar
          count={selected.size}
          pending={qualifyMut.isPending || applyMut.isPending}
          error={qualifyError}
          onQualify={(payload) => qualifyMut.mutate(payload)}
          onApplySuggestions={() => applyMut.mutate([...selected])}
          onClear={() => { setSelected(new Set()); setQualifyError('') }}
        />
      )}
      <div className="flex-1 overflow-auto">
        <table
          className="border-collapse text-sm [&_td]:overflow-hidden [&_td]:text-ellipsis [&_td]:whitespace-nowrap"
          style={{ width: 'max-content', tableLayout: 'fixed' }}
        >
          <colgroup>
            {widths.map((width, index) => (
              <col key={index} style={{ width, minWidth: width, maxWidth: width }} />
            ))}
          </colgroup>
          <thead>
            <tr>
              <th className="relative bg-bg px-3 py-2 border-b border-border sticky top-0 z-10" style={getColProps(0).style}>
                <input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible} aria-label="Sélectionner les matériels affichés" />
                <span {...getColProps(0).resizerProps} role="separator" aria-orientation="vertical" aria-label="Largeur de la sélection" />
              </th>
              {COLUMN_HEADINGS.map((heading, index) => {
                const { style, resizerProps } = getColProps(index + 1)
                return (
                  <th key={heading} style={style} className="relative bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted border-b border-border whitespace-nowrap sticky top-0 z-10">
                    {heading}
                    <span {...resizerProps} role="separator" aria-orientation="vertical" aria-label={`Largeur ${heading}`} />
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              <tr><td colSpan={12} className="text-center py-12 text-text-muted text-xs">Chargement…</td></tr>
            ) : visible.length === 0 ? (
              <tr><td colSpan={12} className="text-center py-12 text-text-muted text-xs">Aucun matériel</td></tr>
            ) : visible.map((row) => {
              const current = worstStatusRow(byEquipment.get(row.uid) || [])
              const suggestion = suggestionById.get(Number(row.uid))
              return (
                <tr key={row.uid} onClick={() => onOpen(row.uid)} className="border-b border-border cursor-pointer hover:bg-bg">
                  <td className="px-3 py-2" onClick={(event) => event.stopPropagation()}>
                    <input
                      type="checkbox"
                      checked={selected.has(row.uid)}
                      onChange={() => toggle(row.uid)}
                      aria-label={`Sélectionner ${row.code}`}
                    />
                  </td>
                  <td className="px-3 py-2 font-mono text-[12px] text-nge font-bold whitespace-nowrap">{row.code}</td>
                  <td className="px-3 py-2" title={row.label || ''}>{row.label}</td>
                  <td className="px-3 py-2 text-xs">
                    {isBlank(row.equipment_type) ? (
                      <div>
                        <div className="text-text-muted">Type à qualifier</div>
                        {suggestion ? (
                          <button
                            type="button"
                            className="text-[11px] text-nge hover:underline"
                            onClick={(event) => {
                              event.stopPropagation()
                              applyMut.mutate([row.uid])
                            }}
                          >
                            Suggestion : {suggestion} — Appliquer
                          </button>
                        ) : null}
                      </div>
                    ) : row.equipment_type}
                  </td>
                  <td className="px-3 py-2 text-xs">{row.usage_scope || '—'}</td>
                  <td className="px-3 py-2 text-xs whitespace-nowrap">
                    {isBlank(row.labo_code)
                      ? <span className="font-medium text-[#854f0b]">Laboratoire à renseigner</span>
                      : labLine(row.labo_code)}
                  </td>
                  <td className="px-3 py-2 text-xs">{row.lieu || '—'}</td>
                  <td className="px-3 py-2 text-xs">{row.serial_number || '—'}</td>
                  <td className="px-3 py-2"><EquipmentStatusBadge status={row.status} /></td>
                  <td className="px-3 py-2 text-xs">{row.metrology_required ? 'Oui' : 'Non'}</td>
                  <td className="px-3 py-2"><SituationBadge situation={current?.metrology_situation} /></td>
                  <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDue(current?.last_valid_until)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
