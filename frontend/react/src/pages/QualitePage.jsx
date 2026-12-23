/**
 * QualitePage.jsx — trois espaces Qualité.
 * Matériel & Métrologie · Normes & Procédures · QSSE / FNC
 */
import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { api, qualiteApi } from '@/services/api'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { formatDate } from '@/lib/utils'
import TabQSSE from './components/TabQSSE'
import { FichePageShell, FicheTopbar } from '@/components/layout/FicheLayout'
import EquipmentDrawer from '@/components/qualite/EquipmentDrawer'
import EquipmentFormModal from '@/components/qualite/EquipmentFormModal'
import EquipmentTable from '@/components/qualite/EquipmentTable'
import MetrologyDashboard from '@/components/qualite/MetrologyDashboard'
import MetrologyReferencePanel from '@/components/qualite/MetrologyReferencePanel'
import MetrologyCheckTemplates from '@/components/qualite/MetrologyCheckTemplates'
import EquipmentInventoryReprise from '@/components/qualite/EquipmentInventoryReprise'
import MetrologyCheckDialog from '@/components/qualite/MetrologyCheckDialog'
import NormesReferentiel from '@/components/qualite/NormesReferentiel'
import MethodologieAssociations from '@/components/qualite/MethodologieAssociations'

// ── Helpers ────────────────────────────────────────────────────────────────
const DOC_CLS = {
  'En vigueur':'bg-[#eaf3de] text-[#3b6d11]',
  'En révision':'bg-[#faeeda] text-[#854f0b]',
  'Obsolète':'bg-[#f1efe8] text-[#5f5e5a]',
  'Projet':'bg-[#e6f1fb] text-[#185fa5]',
}
function Badge({ s, map }) {
  if (!s) return null
  return <span className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold ${(map||{})[s]||'bg-[#f1efe8] text-[#5f5e5a]'}`}>{s}</span>
}
function useSearch(delay = 250) {
  const [value, setValue] = useState('')
  const [debounced, setDebounced] = useState('')
  const timer = useRef(null)
  function onChange(v) {
    setValue(v)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setDebounced(v), delay)
  }
  return { value, debounced, onChange }
}
function FG({ label, children, full }) {
  return (
    <div className={full ? 'col-span-2 flex flex-col gap-1' : 'flex flex-col gap-1'}>
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}
function TA({ value, onChange, rows = 2 }) {
  return <textarea value={value||''} onChange={e=>onChange(e.target.value)} rows={rows}
    className="w-full px-3 py-2 border border-border rounded text-sm bg-bg outline-none focus:border-nge resize-y"/>
}
function DF({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5 mb-2 last:mb-0">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className={`text-[13px] font-medium ${!value ? 'text-text-muted italic font-normal' : ''}`}>{value||'—'}</span>
    </div>
  )
}
function DetailPanel({ visible, onClose, children }) {
  if (!visible) return null
  return (
    <div className="w-[340px] min-w-[300px] border-l border-border bg-surface flex flex-col overflow-y-auto shrink-0">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border shrink-0">
        <span className="text-xs font-medium text-text-muted uppercase tracking-wide">Détail</span>
        <button onClick={onClose} className="text-text-muted hover:text-text text-lg leading-none">×</button>
      </div>
      <div className="p-4 flex flex-col gap-3 flex-1">
        {children}
      </div>
    </div>
  )
}

function StatsBar({ stats, keys }) {
  if (!stats) return null
  const items = [
    { key: 'equipment_active', n: stats.equipment_active, label: 'Équip. actifs', cls: 'text-[#3b6d11]' },
    { key: 'equipment_hs', n: stats.equipment_hs, label: 'Hors service', cls: 'text-[#a32d2d]' },
    { key: 'metrology_due', n: stats.metrology_due, label: 'Étalonn. à faire', cls: stats.metrology_due > 0 ? 'text-[#854f0b]' : '' },
    { key: 'metrology_result_missing', n: stats.metrology_result_missing, label: 'Résultat non renseigné', cls: stats.metrology_result_missing > 0 ? 'text-[#854f0b]' : '' },
    { key: 'procedures_total', n: stats.procedures_total, label: 'Procédures', cls: '' },
    { key: 'normes_total', n: stats.normes_total, label: 'Normes', cls: '' },
    { key: 'editions_total', n: stats.editions_total, label: 'Éditions', cls: '' },
    { key: 'normes_a_suivre', n: stats.normes_a_suivre, label: 'Cycle de vie à confirmer', cls: stats.normes_a_suivre > 0 ? 'text-[#854f0b]' : '' },
  ].filter((item) => keys.includes(item.key))
  return (
    <div className="flex items-center gap-5 px-6 py-2.5 bg-surface border-b border-border shrink-0 flex-wrap">
      {items.map(({ n, label, cls }) => (
        <div key={label} className="flex items-baseline gap-1.5">
          <span className={`text-[18px] font-bold ${cls}`}>{n ?? 0}</span>
          <span className="text-[11px] text-text-muted">{label}</span>
        </div>
      ))}
    </div>
  )
}

function TabProcedures({ meta }) {
  const qc = useQueryClient()
  const search = useSearch()
  const [family, setFamily] = useState('')
  const [statut, setStatut] = useState('')
  const [selected, setSelected] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [editItem, setEditItem] = useState(null)
  const [form, setForm] = useState({})
  function set(k,v) { setForm(f=>({...f,[k]:v})) }

  const { data: rows = [] } = useQuery({
    queryKey: ['qualite-procedures', search.debounced, family, statut],
    queryFn: () => {
      const p = new URLSearchParams()
      if (search.debounced) p.set('search', search.debounced)
      if (family) p.set('family', family)
      if (statut) p.set('status', statut)
      return api.get('/qualite/procedures?' + p)
    },
  })

  const saveMut = useMutation({
    mutationFn: (data) => editItem ? api.put(`/qualite/procedures/${editItem.uid}`, data) : api.post('/qualite/procedures', data),
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ['qualite-procedures'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
      setModalOpen(false); setSelected(saved)
    },
  })
  const delMut = useMutation({
    mutationFn: (uid) => api.delete(`/qualite/procedures/${uid}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['qualite-procedures'] }); qc.invalidateQueries({ queryKey: ['qualite-stats'] }); setSelected(null) },
  })

  function openCreate() {
    setEditItem(null)
    setForm({ code:'', title:'', technical_family:'', version:'1.0', status:'En vigueur', owner:'', issue_date:'', review_date:'', file_path:'', notes:'' })
    setModalOpen(true)
  }
  function openEdit() { setEditItem(selected); setForm({...selected}); setModalOpen(true) }

  return (
    <div className="flex flex-1 overflow-hidden min-h-0">
      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-2.5 bg-surface border-b border-border shrink-0 flex-wrap">
          <Input value={search.value} onChange={e=>search.onChange(e.target.value)} placeholder="Code, titre, responsable…" className="w-[220px]"/>
          <Select value={family} onChange={e=>setFamily(e.target.value)} className="text-sm">
            <option value="">— Famille —</option>
            {(meta?.proc_families||[]).map(f=><option key={f}>{f}</option>)}
          </Select>
          <Select value={statut} onChange={e=>setStatut(e.target.value)} className="text-sm">
            <option value="">— Statut —</option>
            {(meta?.doc_statuts||[]).map(s=><option key={s}>{s}</option>)}
          </Select>
          <span className="text-xs text-text-muted ml-auto">{rows.length} procédure{rows.length!==1?'s':''}</span>
          <Button size="sm" variant="primary" onClick={openCreate}>+ Ajouter</Button>
        </div>
        <div className="flex-1 overflow-y-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>{['Code','Titre','Famille','Version','Statut','Date émission','Révision','Responsable'].map(h=>(
                <th key={h} className="bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted border-b border-border whitespace-nowrap sticky top-0">{h}</th>
              ))}</tr>
            </thead>
            <tbody>
              {rows.length===0 ? <tr><td colSpan={8} className="text-center py-12 text-text-muted text-xs">Aucune procédure</td></tr>
              : rows.map(r=>(
                <tr key={r.uid} onClick={()=>setSelected(r)}
                  className={`border-b border-border cursor-pointer transition-colors ${selected?.uid===r.uid?'bg-[#eeeffe]':'hover:bg-bg'} ${r.review_due?'border-l-2 border-l-warn':''}`}>
                  <td className="px-3 py-2 font-bold text-nge text-[12px]">{r.code}</td>
                  <td className="px-3 py-2 max-w-[200px] truncate">{r.title}</td>
                  <td className="px-3 py-2 text-xs">{r.technical_family||'—'}</td>
                  <td className="px-3 py-2 text-xs">{r.version}</td>
                  <td className="px-3 py-2"><Badge s={r.status} map={DOC_CLS}/></td>
                  <td className="px-3 py-2 text-xs">{formatDate(r.issue_date)}</td>
                  <td className={`px-3 py-2 text-xs ${r.review_due?'text-warn font-bold':''}`}>{formatDate(r.review_date)}</td>
                  <td className="px-3 py-2 text-xs">{r.owner||'—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <DetailPanel visible={!!selected} onClose={()=>setSelected(null)}>
        {selected && <>
          <div>
            <div className="text-nge font-bold">{selected.code}</div>
            <div className="text-[14px] font-semibold mt-0.5">{selected.title}</div>
            <div className="flex gap-1.5 mt-2"><Badge s={selected.status} map={DOC_CLS}/></div>
          </div>
          <div className="border-t border-border pt-3">
            <DF label="Famille" value={selected.technical_family}/>
            <DF label="Version" value={selected.version}/>
            <DF label="Responsable" value={selected.owner}/>
            <DF label="Date émission" value={formatDate(selected.issue_date)}/>
            <DF label="Date révision" value={formatDate(selected.review_date)}/>
            <DF label="Fichier" value={selected.file_path}/>
            <DF label="Masse à vide M_tare (g)" value={selected.m_tare != null ? `${selected.m_tare} g` : null}/>
            <DF label="Volume (cm³)" value={selected.volume_cm3 != null ? `${selected.volume_cm3} cm³` : null}/>
            {(selected.capacite != null || selected.facteur_k != null) && (
              <div className="mt-2 pt-2 border-t border-border">
                <span className="text-[10px] font-bold uppercase tracking-wide text-text-muted">Anneau / Capteur</span>
                <DF label="Capacité (kN)" value={selected.capacite != null ? `${selected.capacite} kN` : null}/>
                <DF label="Sensibilité (kN/div)" value={selected.sensibilite != null ? String(selected.sensibilite) : null}/>
                <DF label="Facteur k (kN/div)" value={selected.facteur_k != null ? String(selected.facteur_k) : null}/>
              </div>
            )}
            {selected.notes && <DF label="Notes" value={selected.notes}/>}
          </div>
          <div className="flex gap-2 mt-auto pt-3 border-t border-border">
            <Button size="sm" onClick={openEdit}>✏️ Modifier</Button>
            <Button size="sm" variant="danger" onClick={()=>{ if(confirm(`Supprimer ${selected.code}?`)) delMut.mutate(selected.uid) }}>🗑</Button>
          </div>
        </>}
      </DetailPanel>

      <Modal open={modalOpen} onClose={()=>setModalOpen(false)} title={editItem?'Modifier la procédure':'Nouvelle procédure'} size="xl">
        <div className="grid grid-cols-2 gap-3">
          <FG label="Code *"><Input value={form.code||''} onChange={e=>set('code',e.target.value)}/></FG>
          <FG label="Titre *"><Input value={form.title||''} onChange={e=>set('title',e.target.value)}/></FG>
          <FG label="Famille">
            <Select value={form.technical_family||''} onChange={e=>set('technical_family',e.target.value)} className="w-full">
              <option value="">—</option>
              {(meta?.proc_families||[]).map(f=><option key={f}>{f}</option>)}
            </Select>
          </FG>
          <FG label="Version"><Input value={form.version||'1.0'} onChange={e=>set('version',e.target.value)}/></FG>
          <FG label="Statut">
            <Select value={form.status||'En vigueur'} onChange={e=>set('status',e.target.value)} className="w-full">
              {(meta?.doc_statuts||[]).map(s=><option key={s}>{s}</option>)}
            </Select>
          </FG>
          <FG label="Responsable"><Input value={form.owner||''} onChange={e=>set('owner',e.target.value)}/></FG>
          <FG label="Date émission"><Input type="date" value={form.issue_date||''} onChange={e=>set('issue_date',e.target.value)}/></FG>
          <FG label="Date révision"><Input type="date" value={form.review_date||''} onChange={e=>set('review_date',e.target.value)}/></FG>
          <FG label="Chemin fichier" full><Input value={form.file_path||''} onChange={e=>set('file_path',e.target.value)} placeholder="\\serveur\doc\proc\..."/></FG>
          <FG label="Notes" full><TA value={form.notes} onChange={v=>set('notes',v)}/></FG>
        </div>
        <div className="flex justify-end gap-2 pt-3">
          <Button onClick={()=>setModalOpen(false)}>Annuler</Button>
          <Button variant="primary" onClick={()=>saveMut.mutate(form)} disabled={!form.code||!form.title||saveMut.isPending}>
            {saveMut.isPending?'…':'Enregistrer'}
          </Button>
        </div>
      </Modal>
    </div>
  )
}


// ═══════════════════════════════════════════════════════════════════════════
// PAGE PRINCIPALE
// ═══════════════════════════════════════════════════════════════════════════
const SPACES = {
  materiel: {
    title: 'Matériel & Métrologie',
    subtitle: 'Parc matériel et suivi métrologique.',
    tabs: [
      { id: 'equipment', label: 'Matériel' },
      { id: 'metrology', label: 'Métrologie' },
    ],
    statKeys: ['equipment_active', 'equipment_hs', 'metrology_due', 'metrology_result_missing'],
  },
  normes: {
    title: 'Normes & Procédures',
    subtitle: 'Référentiel des normes et des procédures.',
    tabs: [
      { id: 'standards', label: 'Normes' },
      { id: 'procedures', label: 'Procédures' },
      { id: 'associations', label: 'Associations' },
    ],
    statKeys: ['normes_total', 'editions_total', 'normes_a_suivre', 'procedures_total'],
  },
  qsse: {
    title: 'QSSE / FNC',
    subtitle: 'Registres, indicateurs, REX et réunions.',
    tabs: [],
    statKeys: [],
  },
}

export default function QualitePage({ space = 'materiel' }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const spaceConfig = SPACES[space] || SPACES.materiel
  const queryTab = spaceConfig.tabs.some((item) => item.id === searchParams.get('tab'))
    ? searchParams.get('tab')
    : (spaceConfig.tabs[0]?.id || 'qsse')
  const initialMetrologyDays = [30, 60, 90, 180].includes(Number(searchParams.get('days')))
    ? Number(searchParams.get('days'))
    : null
  const queryLabo = String(searchParams.get('labo') || '').trim().toUpperCase()
  const tab = queryTab
  const [metroSection, setMetroSection] = useState('pilotage')
  const [fiche, setFiche] = useState(null)
  const [checkLaunch, setCheckLaunch] = useState(null)
  const [equipmentView, setEquipmentView] = useState('parc')
  const [formTarget, setFormTarget] = useState(undefined)
  const [formHidden, setFormHidden] = useState(0)
  const [bulkNotice, setBulkNotice] = useState('')

  const { data: stats } = useQuery({
    queryKey: ['qualite-stats'],
    queryFn: () => api.get('/qualite/stats'),
    refetchInterval: 30000,
  })

  const { data: meta } = useQuery({
    queryKey: ['qualite-meta'],
    queryFn: () => api.get('/qualite/meta'),
    staleTime: Infinity,
  })

  const saveEquipment = useMutation({
    mutationFn: (payload) => (
      Array.isArray(formTarget)
        ? qualiteApi.equipment.bulkUpdate({ ids: formTarget.map((item) => item.uid), fields: payload })
        : formTarget?.uid
          ? qualiteApi.equipment.update(formTarget.uid, payload)
          : qualiteApi.equipment.create(payload)
    ),
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['equipment-life-sheet'] })
      if (Array.isArray(formTarget)) {
        const count = Number(saved?.updated || 0)
        setBulkNotice(`${count} matériel${count > 1 ? 's' : ''} modifié${count > 1 ? 's' : ''}.`)
        setFormTarget(undefined)
        return
      }
      setBulkNotice('')
      setFormTarget(undefined)
      if (saved?.uid) setFiche({ id: saved.uid, focus: 'identite' })
    },
  })
  return (
    <FichePageShell>
      <FicheTopbar
        backLabel="← Accueil"
        onBack={() => navigate('/dashboard')}
        eyebrow="Qualité"
        title={spaceConfig.title}
        subtitle={spaceConfig.subtitle}
      />

      {spaceConfig.tabs.length > 0 && (
        <div className="flex items-center gap-0 px-6 bg-surface border-b border-border shrink-0 overflow-x-auto">
          {spaceConfig.tabs.map(t => (
            <button key={t.id} onClick={() => {
              const params = new URLSearchParams(searchParams)
              params.set('tab', t.id)
              setSearchParams(params, { replace: true })
            }}
              className={`px-4 py-2.5 text-[13px] font-medium border-b-2 transition-colors whitespace-nowrap ${
                tab === t.id
                  ? 'border-nge text-nge'
                  : 'border-transparent text-text-muted hover:text-text'
              }`}>
              {t.label}
            </button>
          ))}
        </div>
      )}

      {spaceConfig.statKeys.length > 0 && <StatsBar stats={stats} keys={spaceConfig.statKeys} />}

      <div className="flex flex-1 overflow-hidden min-h-0">
        {tab === 'equipment' && (
          equipmentView === 'reprise' ? (
            <EquipmentInventoryReprise onBack={() => setEquipmentView('parc')} />
          ) : (
            <EquipmentTable
              laboCode={queryLabo}
              notice={bulkNotice}
              onOpen={(id) => setFiche({ id, focus: 'identite' })}
              onOpenSelection={(items, hidden) => {
                setFiche({ ids: items.map((item) => item.uid), focus: 'identite', hidden: hidden || 0 })
              }}
              onCreate={() => setFormTarget(null)}
              onReprise={() => setEquipmentView('reprise')}
            />
          )
        )}
        {tab === 'metrology' && (
          <div className="flex flex-1 flex-col overflow-hidden min-h-0">
            <div className="flex items-center gap-2 px-6 py-2 border-b border-border bg-surface shrink-0">
              {[
                ['pilotage', 'Pilotage'],
                ['referentiel', 'Référentiel'],
                ['modeles', 'Modèles'],
              ].map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setMetroSection(id)}
                  className={`px-3 py-1 text-[12px] rounded-full border ${
                    metroSection === id
                      ? 'border-nge bg-nge/10 text-nge'
                      : 'border-border text-text-muted hover:text-text'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            {metroSection === 'referentiel' ? (
              <MetrologyReferencePanel />
            ) : metroSection === 'modeles' ? (
              <MetrologyCheckTemplates />
            ) : (
              <MetrologyDashboard
                initialDays={initialMetrologyDays}
                onOpenEquipment={(id, sessionId) => setFiche({ id, focus: 'metrologie', sessionId: sessionId || null })}
                onRealize={(row) => setCheckLaunch(row)}
              />
            )}
          </div>
        )}
        {tab === 'procedures' && <TabProcedures meta={meta} />}
        {tab === 'standards' && <NormesReferentiel meta={meta} />}
        {tab === 'associations' && <MethodologieAssociations />}
        {space === 'qsse' && <TabQSSE forcedWorkspaceMode="register" analysisHref="/qualite/qsse/analyse" registerHref="/qualite/qsse" />}
      </div>

      {checkLaunch ? (
        <MetrologyCheckDialog
          open
          equipmentId={checkLaunch.equipment_id}
          plan={{
            uid: checkLaunch.plan_id,
            check_template_id: checkLaunch.check_template_id,
            control_type: checkLaunch.control_type,
            mode: checkLaunch.mode,
          }}
          onClose={() => setCheckLaunch(null)}
        />
      ) : null}
      {fiche ? (
        <EquipmentDrawer
          equipmentId={fiche.ids?.length ? null : fiche.id}
          equipmentIds={fiche.ids?.length ? fiche.ids : null}
          hiddenCount={fiche.hidden || 0}
          focus={fiche.focus}
          sessionId={fiche.sessionId || null}
          onClose={() => setFiche(null)}
          onEdit={(equipment) => {
            setFormHidden(Array.isArray(equipment) ? (fiche.hidden || 0) : 0)
            setFormTarget(equipment)
          }}
        />
      ) : null}
      <EquipmentFormModal
        open={formTarget !== undefined}
        equipment={Array.isArray(formTarget) ? null : (formTarget || null)}
        items={Array.isArray(formTarget) ? formTarget : null}
        hiddenCount={formHidden}
        defaultLabo={queryLabo}
        pending={saveEquipment.isPending}
        error={saveEquipment.error?.message || ''}
        onClose={() => { saveEquipment.reset(); setFormTarget(undefined) }}
        onSubmit={(payload) => saveEquipment.mutate(payload)}
      />
    </FichePageShell>
  )
}
