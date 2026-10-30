import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Input, { Select } from '@/components/ui/Input'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import { EQUIPMENT_STATUSES, MISSING_VALUE, SituationBadge, foldText, formatDays, formatDue, normalizeEquipmentStatus, sortBySituation } from './metrologyUi'
import { pilotFrequency } from './stagedFrequency'

const COUNTERS = [
  { id: 'Dépassé', label: 'Dépassés' },
  { id: 'Non conforme', label: 'Non conformes' },
  { id: 'À contrôler', label: 'À contrôler ≤ 30 j' },
  { id: 'À échéance', label: 'À échéance 31-90 j' },
  { id: 'Sans contrôle', label: 'Sans contrôle' },
  { id: 'Résultat non renseigné', label: 'Résultat non renseigné' },
  { id: 'Plan à configurer', label: 'Plans à configurer' },
  { id: 'Conforme', label: 'Conformes' },
]

const HORIZONS = [30, 60, 90, 180]

function withinHorizon(row, days) {
  if (days == null) return true
  if (row.metrology_situation === 'Plan à configurer' || row.metrology_situation === 'Sans contrôle' || row.metrology_situation === 'Résultat non renseigné') return true
  if (row.metrology_situation === 'Non conforme' || row.metrology_situation === 'Dépassé') return true
  if (row.days_until_due == null) return row.metrology_situation === 'À contrôler'
  return Number(row.days_until_due) <= Number(days)
}

export default function MetrologyDashboard({ initialDays = 60, onOpenEquipment, onRealize }) {
  const [days, setDays] = useState(initialDays || null)
  const [labo, setLabo] = useState('')
  const [equipmentType, setEquipmentType] = useState('')
  const [controlType, setControlType] = useState('')
  const [equipmentStatus, setEquipmentStatus] = useState('')
  const [situation, setSituation] = useState('')
  const [readyOnly, setReadyOnly] = useState(false)
  const [templateName, setTemplateName] = useState('')
  const [frequency, setFrequency] = useState('')
  const [sortKey, setSortKey] = useState('type')
  const [search, setSearch] = useState('')
  const { activeLabs, labLine } = useLaboratoireCatalog()

  const filters = {
    labo_code: labo && labo !== MISSING_VALUE ? labo : '',
    equipment_type: equipmentType && equipmentType !== MISSING_VALUE ? equipmentType : '',
    control_type: controlType,
    include_inactive: true,
    include_not_applicable: false,
  }
  const { data: allRows = [], isLoading } = useQuery({
    queryKey: ['qualite-metrology-status', 'dashboard', 'parc', labo, equipmentType, controlType],
    queryFn: () => qualiteApi.metrology.status(filters),
  })
  const { data: openChecks = [] } = useQuery({
    queryKey: ['metrology-checks-open'],
    queryFn: () => qualiteApi.metrologyChecks.open(),
  })

  function matchesScope(row) {
    if (equipmentType === MISSING_VALUE && String(row.equipment_type || '').trim()) return false
    if (labo === MISSING_VALUE && String(row.labo_code || '').trim()) return false
    if (equipmentStatus && normalizeEquipmentStatus(row.equipment_status) !== equipmentStatus) return false
    if (templateName && row.template_name !== templateName) return false
    if (frequency && pilotFrequency(row).cadence !== frequency) return false
    return true
  }

  const searched = useMemo(() => {
    const needle = foldText(search)
    const source = allRows.filter(matchesScope).filter((row) => withinHorizon(row, situation ? null : days))
    if (!needle) return source
    return source.filter((row) => foldText([
      row.equipment_code,
      row.equipment_label,
      row.equipment_type,
      row.control_type,
      row.labo_code,
    ].join(' ')).includes(needle))
  }, [allRows, search, situation, days, equipmentType, labo, equipmentStatus, templateName, frequency])

  const counts = useMemo(() => {
    const tally = Object.fromEntries(COUNTERS.map((item) => [item.id, 0]))
    const needle = foldText(search)
    const scoped = allRows.filter(matchesScope)
    const source = needle
      ? scoped.filter((row) => foldText([
        row.equipment_code,
        row.equipment_label,
        row.equipment_type,
        row.control_type,
        row.labo_code,
      ].join(' ')).includes(needle))
      : scoped
    for (const row of source) {
      if (tally[row.metrology_situation] != null) tally[row.metrology_situation] += 1
    }
    return tally
  }, [allRows, search, equipmentType, labo, equipmentStatus, templateName, frequency])

  const typeOptions = useMemo(() => {
    const values = new Set(allRows.map((row) => String(row.equipment_type || '').trim()).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [allRows])
  const controlOptions = useMemo(() => {
    const values = new Set(allRows.map((row) => String(row.control_type || '').trim()).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [allRows])

  const readyCount = useMemo(() => {
    const needle = foldText(search)
    return allRows.filter(matchesScope).filter((row) => {
      if (!row.verification_to_perform) return false
      if (!needle) return true
      return foldText([
        row.equipment_code,
        row.equipment_label,
        row.equipment_type,
        row.template_name,
        row.labo_code,
      ].join(' ')).includes(needle)
    }).length
  }, [allRows, search, equipmentType, labo, equipmentStatus, templateName, frequency])
  const templateOptions = useMemo(() => {
    const values = new Set(allRows.map((row) => String(row.template_name || '').trim()).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [allRows])
  const frequencyOptions = useMemo(() => {
    const values = new Set(allRows.map((row) => pilotFrequency(row).cadence).filter(Boolean))
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [allRows])

  const visible = useMemo(() => {
    const base = readyOnly
      ? searched.filter((row) => row.verification_to_perform)
      : (situation ? searched.filter((row) => row.metrology_situation === situation) : searched)
    if (!readyOnly) return sortBySituation(base)
    const valueOf = (row) => {
      if (sortKey === 'modele') return row.template_name || ''
      if (sortKey === 'laboratoire') return row.labo_code || ''
      if (sortKey === 'etat') return normalizeEquipmentStatus(row.equipment_status) || ''
      if (sortKey === 'situation') return row.metrology_situation || ''
      if (sortKey === 'frequence') return pilotFrequency(row).cadence
      return row.equipment_type || ''
    }
    return [...base].sort((left, right) => (
      valueOf(left).localeCompare(valueOf(right), 'fr')
      || String(left.equipment_code || '').localeCompare(String(right.equipment_code || ''), 'fr')
    ))
  }, [searched, readyOnly, situation, sortKey])

  return (
    <div className="flex-1 flex flex-col overflow-hidden min-h-0">
      <div className="px-4 py-1 bg-surface border-b border-border flex items-center gap-1 shrink-0 overflow-x-auto">
        {COUNTERS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              setReadyOnly(false)
              setSituation((current) => (current === item.id ? '' : item.id))
            }}
            className={`inline-flex items-baseline gap-1 rounded border px-2 py-0.5 shrink-0 ${situation === item.id ? 'border-nge bg-[#eeeffe]' : 'border-border bg-bg'}`}
          >
            <span className="text-[13px] font-bold leading-none">{counts[item.id] || 0}</span>
            <span className="text-[10px] text-text-muted whitespace-nowrap">{item.label}</span>
          </button>
        ))}
        <button
          type="button"
          onClick={() => {
            setReadyOnly((current) => !current)
            setSituation('')
          }}
          className={`inline-flex items-baseline gap-1 rounded border px-2 py-0.5 shrink-0 ${readyOnly ? 'border-nge bg-[#eeeffe]' : 'border-border bg-bg'}`}
        >
          <span className="text-[13px] font-bold leading-none">{readyCount}</span>
          <span className="text-[10px] text-text-muted whitespace-nowrap">Vérifications à réaliser</span>
        </button>
      </div>
      {openChecks.length > 0 ? (
        <div className="px-4 py-1 bg-surface border-b border-border flex items-center gap-3 overflow-x-auto">
          <span className="text-[10px] font-medium text-text-muted shrink-0">Vérifications en cours</span>
          {openChecks.map((item) => (
            <button
              key={item.uid}
              type="button"
              className="text-left text-[11px] hover:underline shrink-0"
              onClick={() => onOpenEquipment(item.equipment_id, item.uid)}
            >
              {item.equipment_code} — {item.template_name || 'Vérification'} · {item.status === 'draft' ? 'Brouillon' : 'En cours'}
            </button>
          ))}
        </div>
      ) : null}
      <p className="px-4 py-1 text-[10px] text-text-muted bg-surface border-b border-border leading-tight">
        Une règle active, tout état matériel. Le filtre Matériel « Sans contrôle » compte les matériels, pas les règles.
      </p>
      <div className="flex items-center gap-2 px-4 py-2.5 border-b border-border bg-surface shrink-0 flex-wrap">
        <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Code, désignation, type" className="w-[220px]" />
        <Select value={labo} onChange={(event) => setLabo(event.target.value)} className="text-sm">
          <option value="">— Laboratoire —</option>
          <option value={MISSING_VALUE}>Laboratoire non renseigné</option>
          {activeLabs.map((lab) => (
            <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{labLine(lab.code)}</option>
          ))}
        </Select>
        <Select value={equipmentType} onChange={(event) => setEquipmentType(event.target.value)} className="text-sm">
          <option value="">— Type matériel —</option>
          <option value={MISSING_VALUE}>Type non renseigné</option>
          {typeOptions.map((type) => <option key={type}>{type}</option>)}
        </Select>
        <Select value={equipmentStatus} onChange={(event) => setEquipmentStatus(event.target.value)} className="text-sm">
          <option value="">— État matériel —</option>
          {EQUIPMENT_STATUSES.map((item) => <option key={item}>{item}</option>)}
          <option>Déplacé</option>
        </Select>
        <Select value={controlType} onChange={(event) => setControlType(event.target.value)} className="text-sm">
          <option value="">— Type contrôle —</option>
          {controlOptions.map((type) => <option key={type}>{type}</option>)}
        </Select>
        <Select value={templateName} onChange={(event) => setTemplateName(event.target.value)} className="text-sm">
          <option value="">— Modèle —</option>
          {templateOptions.map((name) => <option key={name}>{name}</option>)}
        </Select>
        <Select value={frequency} onChange={(event) => setFrequency(event.target.value)} className="text-sm">
          <option value="">— Fréquence —</option>
          {frequencyOptions.map((name) => <option key={name}>{name}</option>)}
        </Select>
        {readyOnly ? (
          <Select value={sortKey} onChange={(event) => setSortKey(event.target.value)} className="text-sm">
            <option value="type">Tri : type</option>
            <option value="modele">Tri : modèle</option>
            <option value="laboratoire">Tri : laboratoire</option>
            <option value="etat">Tri : état</option>
            <option value="situation">Tri : situation</option>
            <option value="frequence">Tri : fréquence</option>
          </Select>
        ) : null}
        <span className="text-[11px] text-text-muted">Horizon</span>
        <button
          type="button"
          onClick={() => { setDays(null); setSituation('') }}
          className={`px-2.5 py-1 rounded text-xs border ${days == null ? 'bg-nge text-white border-nge' : 'bg-bg border-border'}`}
        >
          Tout
        </button>
        {HORIZONS.map((horizon) => (
          <button
            key={horizon}
            type="button"
            onClick={() => { setDays(horizon); setSituation('') }}
            className={`px-2.5 py-1 rounded text-xs border ${days === horizon ? 'bg-nge text-white border-nge' : 'bg-bg border-border'}`}
          >
            {horizon} j
          </button>
        ))}
        <span className="ml-auto text-xs text-text-muted">{visible.length} ligne{visible.length !== 1 ? 's' : ''}</span>
      </div>
      <div className="flex-1 overflow-auto">
        <table className="w-full min-w-[1100px] border-collapse text-sm">
          <thead>
            <tr>
              {(readyOnly
                ? ['Code', 'Désignation', 'Type', 'Laboratoire', 'État matériel', 'Modèle', 'Fréquence', 'Phase', 'Dernière vérification', 'Prochaine échéance', 'Situation', 'Utilisabilité', 'Action']
                : ['Code', 'Désignation', 'Type matériel', 'Laboratoire', 'État matériel', 'Type contrôle', 'Mode', 'Dernier contrôle', 'Prochaine échéance', 'Jours', 'Situation', 'Action']
              ).map((heading) => (
                <th key={heading} className="bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted border-b border-border whitespace-nowrap sticky top-0">{heading}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              <tr><td colSpan={12} className="text-center py-12 text-xs text-text-muted">Chargement…</td></tr>
            ) : visible.length === 0 ? (
              <tr><td colSpan={12} className="text-center py-12 text-xs text-text-muted">Aucune ligne de pilotage</td></tr>
            ) : visible.map((row) => {
              const frequencyLine = pilotFrequency(row)
              const realizable = Boolean(row.verification_to_perform && row.check_template_id)
              return (
              <tr
                key={`${row.equipment_id}-${row.plan_id || row.metrology_situation}`}
                onClick={() => onOpenEquipment(row.equipment_id)}
                className="border-b border-border cursor-pointer hover:bg-bg"
              >
                <td className="px-3 py-2 font-mono text-[12px] text-nge font-bold whitespace-nowrap">{row.equipment_code}</td>
                <td className="px-3 py-2 max-w-[200px] truncate">{row.equipment_label}</td>
                <td className="px-3 py-2 text-xs">{row.equipment_type || 'Type à qualifier'}</td>
                <td className="px-3 py-2 text-xs whitespace-nowrap">{row.labo_code ? labLine(row.labo_code) : 'Laboratoire à renseigner'}</td>
                <td className="px-3 py-2 text-xs whitespace-nowrap">{normalizeEquipmentStatus(row.equipment_status) || '—'}</td>
                {readyOnly ? (
                  <>
                    <td className="px-3 py-2 text-xs whitespace-nowrap">{row.template_name ? `${row.template_name}${row.template_version ? ` - Version ${row.template_version}` : ''}` : '—'}</td>
                    <td className="px-3 py-2 text-xs whitespace-nowrap">
                      <div>{frequencyLine.cadence || '—'}</div>
                      {frequencyLine.source ? <div className="text-[10px] text-text-muted">{frequencyLine.source}</div> : null}
                    </td>
                    <td className="px-3 py-2 text-xs whitespace-nowrap">{frequencyLine.phase || '—'}</td>
                  </>
                ) : (
                  <>
                    <td className="px-3 py-2 text-xs">{row.control_type || '—'}</td>
                    <td className="px-3 py-2 text-xs">{row.mode || '—'}</td>
                  </>
                )}
                <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDue(row.last_performed_on)}</td>
                <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDue(row.last_valid_until)}</td>
                {readyOnly ? null : (
                  <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDays(row.days_until_due)}</td>
                )}
                <td className="px-3 py-2">
                  <SituationBadge situation={row.metrology_situation} />
                  {row.verification_to_perform ? <div className="text-[10px] font-medium text-[#854f0b] mt-0.5">Vérification à réaliser</div> : null}
                </td>
                {readyOnly ? (
                  <td className="px-3 py-2 text-xs whitespace-nowrap">{row.usability_verdict || '—'}</td>
                ) : null}
                <td className="px-3 py-2">
                  <button
                    type="button"
                    className="text-xs text-nge hover:underline whitespace-nowrap"
                    onClick={(event) => {
                      event.stopPropagation()
                      if (realizable && onRealize) onRealize(row)
                      else onOpenEquipment(row.equipment_id)
                    }}
                  >
                    {realizable ? 'Réaliser la vérification' : 'Traiter'}
                  </button>
                </td>
              </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
