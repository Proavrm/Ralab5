import { cloneElement, useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import TablePrintButton from '@/components/print/TablePrintButton'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { useResizableColumns } from '@/hooks/useResizableColumns'
import { qualiteApi } from '@/services/api'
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

const COLUMNS = [
  { id: 'code', label: 'Code', width: 120 },
  { id: 'label', label: 'Désignation', width: 320 },
  { id: 'type', label: 'Type matériel', width: 180 },
  { id: 'usage', label: 'Usage', width: 160 },
  { id: 'labo', label: 'Laboratoire', width: 180 },
  { id: 'lieu', label: 'Lieu', width: 100 },
  { id: 'serial', label: 'N° série', width: 120 },
  { id: 'status', label: 'État matériel', width: 130 },
  { id: 'follow', label: 'Suivi métrologique', width: 90 },
  { id: 'verification', label: 'Vérification', width: 150 },
  { id: 'verificationDue', label: 'Échéance vérification', width: 160 },
  { id: 'calibration', label: 'Étalonnage', width: 150 },
  { id: 'calibrationDue', label: 'Échéance étalonnage', width: 170 },
]
const COLUMN_WIDTHS = [44, ...COLUMNS.map((column) => column.width)]
const COLUMN_STORAGE_KEY = 'ralab5.equipment-table.columns'
const KNOWN_COLUMN_IDS = new Set(COLUMNS.map((column) => column.id))

function readVisibleColumnIds() {
  try {
    const raw = window.localStorage.getItem(COLUMN_STORAGE_KEY)
    if (!raw) return COLUMNS.map((column) => column.id)
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return COLUMNS.map((column) => column.id)
    return parsed.filter((id) => KNOWN_COLUMN_IDS.has(id))
  } catch {
    return COLUMNS.map((column) => column.id)
  }
}

function controlStatus(rows, controlType) {
  return worstStatusRow((rows || []).filter((row) => row.control_type === controlType))
}

export default function EquipmentTable({ laboCode = '', onOpen, onOpenSelection, onCreate, onReprise, notice = '' }) {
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
  const [visibleColumnIds, setVisibleColumnIds] = useState(readVisibleColumnIds)
  const [columnsOpen, setColumnsOpen] = useState(false)
  const columnsRef = useRef(null)
  const { getColProps } = useResizableColumns(COLUMN_WIDTHS)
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

  const applyMut = useMutation({
    mutationFn: (ids) => qualiteApi.equipment.applyTypeSuggestions(ids),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-suggestions'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment-type-catalog'] })
    },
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
  const selectedVisible = visible.filter((row) => selected.has(row.uid))
  const hiddenSelected = [...selected].filter((id) => !visibleIds.includes(id)).length

  function openSelectedFiche() {
    if (selectedVisible.length === 1) onOpen?.(selectedVisible[0].uid)
    else if (selectedVisible.length > 1) onOpenSelection?.(selectedVisible, hiddenSelected)
  }
  const allVisibleSelected = visibleIds.length > 0 && visibleIds.every((id) => selected.has(id))
  const visibleColumns = COLUMNS.filter((column) => visibleColumnIds.includes(column.id))
  const printModel = useMemo(() => {
    const filters = []
    if (search.debounced.trim()) filters.push({ label: 'Recherche', value: search.debounced.trim() })
    if (labo === MISSING_VALUE) filters.push({ label: 'Laboratoire', value: 'Laboratoire non renseigné' })
    else if (labo) filters.push({ label: 'Laboratoire', value: labLine(labo) })
    if (lieu === MISSING_VALUE) filters.push({ label: 'Lieu', value: 'Lieu non renseigné' })
    else if (lieu) filters.push({ label: 'Lieu', value: lieu })
    if (equipmentType === MISSING_VALUE) filters.push({ label: 'Type', value: 'Type non renseigné' })
    else if (equipmentType) filters.push({ label: 'Type', value: equipmentType })
    if (usage) filters.push({ label: 'Usage', value: usage })
    if (status) filters.push({ label: 'État', value: status })
    if (followUp === 'oui') filters.push({ label: 'Suivi', value: 'Oui' })
    if (followUp === 'non') filters.push({ label: 'Suivi', value: 'Non' })
    if (situation) filters.push({ label: 'Situation', value: situation })
    const text = (value) => {
      const raw = String(value ?? '').trim()
      return raw || '—'
    }
    const values = {
      code: (row) => text(row.code),
      label: (row) => text(row.label),
      type: (row) => (isBlank(row.equipment_type) ? 'Type à qualifier' : text(row.equipment_type)),
      usage: (row) => text(row.usage_scope),
      labo: (row) => (isBlank(row.labo_code) ? 'Laboratoire à renseigner' : text(labLine(row.labo_code))),
      lieu: (row) => text(row.lieu),
      serial: (row) => text(row.serial_number),
      status: (row) => text(normalizeEquipmentStatus(row.status) || row.status),
      follow: (row) => (row.metrology_required ? 'Oui' : 'Non'),
      verification: (row) => text(controlStatus(byEquipment.get(row.uid) || [], 'Vérification')?.metrology_situation),
      verificationDue: (row) => formatDue(controlStatus(byEquipment.get(row.uid) || [], 'Vérification')?.last_valid_until),
      calibration: (row) => text(controlStatus(byEquipment.get(row.uid) || [], 'Étalonnage')?.metrology_situation),
      calibrationDue: (row) => formatDue(controlStatus(byEquipment.get(row.uid) || [], 'Étalonnage')?.last_valid_until),
    }
    const selectedRows = visible.filter((row) => selected.has(row.uid))
    return {
      title: 'Liste du matériel',
      rows: visible,
      columns: visibleColumns.map((column) => ({ id: column.id, label: column.label, value: values[column.id] })),
      activeFilters: filters,
      context: labo && labo !== MISSING_VALUE ? labLine(labo) : '',
      defaultOrientation: 'landscape',
      selectedRows,
      formatCount: (count) => `${count} matériel${count !== 1 ? 's' : ''}`,
      loadedCount: visible.length,
      totalCount: visible.length,
    }
  }, [search.debounced, labo, lieu, equipmentType, usage, status, followUp, situation, visible, visibleColumns, byEquipment, selected, labLine])
  const columnCount = 1 + visibleColumns.length

  useEffect(() => {
    if (!columnsOpen) return undefined
    function onPointer(event) {
      if (!columnsRef.current?.contains(event.target)) setColumnsOpen(false)
    }
    function onKey(event) {
      if (event.key === 'Escape') setColumnsOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [columnsOpen])

  function toggleColumn(id) {
    setVisibleColumnIds((current) => {
      const next = current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
      try {
        window.localStorage.setItem(COLUMN_STORAGE_KEY, JSON.stringify(next))
      } catch {
        // A escolha fica na sessão se o browser recusar a escrita.
      }
      return next
    })
  }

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
        <div className="ml-auto flex items-center gap-2">
        <div ref={columnsRef} className="relative">
          <Button size="sm" aria-expanded={columnsOpen} aria-haspopup="true" onClick={() => setColumnsOpen((open) => !open)}>
            Colonnes
          </Button>
          {columnsOpen ? (
            <div className="absolute right-0 top-full z-30 mt-1 w-64 rounded border border-border bg-surface p-2 shadow-lg">
              {COLUMNS.map((column) => (
                <label key={column.id} className="flex items-center gap-2 px-2 py-1 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={visibleColumnIds.includes(column.id)}
                    onChange={() => toggleColumn(column.id)}
                  />
                  {column.label}
                </label>
              ))}
            </div>
          ) : null}
        </div>
        <TablePrintButton model={printModel} />
        </div>
        <span className="text-xs text-text-muted">{visible.length} matériel{visible.length !== 1 ? 's' : ''}</span>
        {notice && selected.size === 0 ? <span className="text-xs">{notice}</span> : null}
        {onReprise ? <Button size="sm" onClick={onReprise}>Reprise inventaire</Button> : null}
        <Button size="sm" variant="primary" onClick={onCreate}>+ Ajouter</Button>
      </div>
      {selected.size > 0 ? (
        <div className="flex items-center gap-2 px-4 py-2 border-b border-border bg-[#f7f6f2] shrink-0">
          <span className="text-xs font-semibold">{selected.size} sélectionné{selected.size > 1 ? 's' : ''}</span>
          <Button size="sm" disabled={!selectedVisible.length} onClick={openSelectedFiche}>Ouvrir la fiche</Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>Annuler la sélection</Button>
          {hiddenSelected > 0 ? (
            <span className="text-xs text-text-muted">{hiddenSelected} masqué{hiddenSelected > 1 ? 's' : ''}, exclu{hiddenSelected > 1 ? 's' : ''}</span>
          ) : null}
          {notice ? <span className="text-xs">{notice}</span> : null}
        </div>
      ) : null}
      <div className="flex-1 overflow-auto">
        <table
          className="border-collapse text-sm [&_td]:overflow-hidden [&_td]:text-ellipsis [&_td]:whitespace-nowrap"
          style={{ width: 'max-content', tableLayout: 'fixed' }}
        >
          <colgroup>
            <col style={getColProps(0).style} />
            {visibleColumns.map((column) => (
              <col key={column.id} style={getColProps(COLUMNS.indexOf(column) + 1).style} />
            ))}
          </colgroup>
          <thead>
            <tr>
              <th className="relative bg-bg px-3 py-2 border-b border-border sticky top-0 z-10" style={getColProps(0).style}>
                <input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible} aria-label="Sélectionner les matériels affichés" />
                <span {...getColProps(0).resizerProps} role="separator" aria-orientation="vertical" aria-label="Largeur de la sélection" />
              </th>
              {visibleColumns.map((column) => {
                const { style, resizerProps } = getColProps(COLUMNS.indexOf(column) + 1)
                return (
                  <th key={column.id} style={style} className="relative bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted border-b border-border whitespace-nowrap sticky top-0 z-10">
                    {column.label}
                    <span {...resizerProps} role="separator" aria-orientation="vertical" aria-label={`Largeur ${column.label}`} />
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              <tr><td colSpan={columnCount} className="text-center py-12 text-text-muted text-xs">Chargement…</td></tr>
            ) : visible.length === 0 ? (
              <tr><td colSpan={columnCount} className="text-center py-12 text-text-muted text-xs">Aucun matériel</td></tr>
            ) : visible.map((row) => {
              const rules = byEquipment.get(row.uid) || []
              const verification = controlStatus(rules, 'Vérification')
              const calibration = controlStatus(rules, 'Étalonnage')
              const suggestion = suggestionById.get(Number(row.uid))
              const cells = {
                code: <td className="px-3 py-2 font-mono text-[12px] text-nge font-bold whitespace-nowrap">{row.code}</td>,
                label: <td className="px-3 py-2" title={row.label || ''}>{row.label}</td>,
                type: (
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
                ),
                usage: <td className="px-3 py-2 text-xs">{row.usage_scope || '—'}</td>,
                labo: (
                  <td className="px-3 py-2 text-xs whitespace-nowrap">
                    {isBlank(row.labo_code)
                      ? <span className="font-medium text-[#854f0b]">Laboratoire à renseigner</span>
                      : labLine(row.labo_code)}
                  </td>
                ),
                lieu: <td className="px-3 py-2 text-xs">{row.lieu || '—'}</td>,
                serial: <td className="px-3 py-2 text-xs">{row.serial_number || '—'}</td>,
                status: <td className="px-3 py-2"><EquipmentStatusBadge status={row.status} /></td>,
                follow: <td className="px-3 py-2 text-xs">{row.metrology_required ? 'Oui' : 'Non'}</td>,
                verification: <td className="px-3 py-2"><SituationBadge situation={verification?.metrology_situation} /></td>,
                verificationDue: <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDue(verification?.last_valid_until)}</td>,
                calibration: <td className="px-3 py-2"><SituationBadge situation={calibration?.metrology_situation} /></td>,
                calibrationDue: <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDue(calibration?.last_valid_until)}</td>,
              }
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
                  {visibleColumns.map((column) => cloneElement(cells[column.id], { key: column.id }))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
