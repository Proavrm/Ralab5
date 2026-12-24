import { useMemo, useState } from 'react'
import Button from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'

const ORIGIN_LABEL = {
  heritage_poste: 'Poste',
  accorde_individuel: 'Accordé individuellement',
  retire_individuel: 'Retiré individuellement',
  correspondance_historique: 'Correspondance historique',
}

function cellKey(moduleCode, actionCode) {
  return `${moduleCode}:${actionCode}`
}

function labScopeLabel(code, catalog) {
  return (catalog || []).find((item) => item.code === code)?.label || code || 'Non renseigné'
}

export default function AuthorizationEditor({
  mode,
  catalog,
  draft,
  saved,
  canEdit,
  saving,
  dirty: dirtyOverride,
  onDraftChange,
  onCancel,
  onSave,
  profile,
}) {
  const modules = catalog?.modules || []
  const actions = catalog?.actions || []
  const families = catalog?.action_families || []
  const labScopes = catalog?.lab_scopes || []
  const laboratoires = catalog?.laboratoires || []
  const [moduleCode, setModuleCode] = useState(modules.find((item) => item.code === 'laboratoire')?.code || modules[0]?.code || '')
  const [openFamilies, setOpenFamilies] = useState(() => Object.fromEntries(families.map((family, index) => [family.code, index === 0])))
  const [selected, setSelected] = useState([])
  const [panelScope, setPanelScope] = useState(draft?.lab_scope_code || 'none')
  const [panelLabs, setPanelLabs] = useState(draft?.lab_codes || [])

  const actionByCode = useMemo(() => {
    const map = new Map()
    for (const action of actions) map.set(action.code, action)
    return map
  }, [actions])

  const cells = draft?.cells || []
  const moduleCells = cells.filter((cell) => cell.module_code === moduleCode)
  const allowedCount = cells.filter((cell) => cell.allowed).length
  const deniedCount = cells.length - allowedCount
  const customCount = cells.filter((cell) => cell.state && cell.state !== 'herite').length
  const dirty = dirtyOverride ?? (JSON.stringify(draft) !== JSON.stringify(saved))
  const allOpen = families.length > 0 && families.every((family) => openFamilies[family.code])

  function updateDraft(patch) {
    onDraftChange({ ...draft, ...patch })
  }

  function setCell(actionCode, next) {
    const nextCells = cells.map((cell) => {
      if (cell.module_code !== moduleCode || cell.action_code !== actionCode) return cell
      return { ...cell, ...next }
    })
    updateDraft({ cells: nextCells })
  }

  function applyDecision(actionCode, decision) {
    if (mode === 'user' && decision === 'herite') {
      const fromPost = cells.find((cell) => cell.module_code === moduleCode && cell.action_code === actionCode)?.from_post
      setCell(actionCode, {
        state: 'herite',
        override: null,
        allowed: !!fromPost,
        origin: 'heritage_poste',
      })
      return
    }
    const allowed = decision === 'autorise'
    setCell(actionCode, {
      state: allowed ? 'autorise' : 'interdit',
      override: mode === 'user' ? allowed : null,
      allowed,
      origin: mode === 'user' ? (allowed ? 'accorde_individuel' : 'retire_individuel') : 'heritage_poste',
      from_post: mode === 'post' ? allowed : undefined,
    })
  }

  function applyPerimeter() {
    if (!selected.length) return
    const nextScopes = { ...(draft.action_scopes || {}) }
    const nextCells = cells.map((cell) => {
      const key = cellKey(cell.module_code, cell.action_code)
      if (!selected.includes(key)) return cell
      nextScopes[`${cell.module_code}.${cell.action_code}`] = panelScope
      return { ...cell, lab_scope_code: panelScope }
    })
    updateDraft({
      cells: nextCells,
      action_scopes: nextScopes,
      lab_codes: panelScope === 'selected_labs' ? panelLabs : (draft.lab_codes || []),
      lab_scope_code: selected.length === cells.length ? panelScope : draft.lab_scope_code,
    })
  }

  function restoreSelection() {
    if (mode !== 'user' || !selected.length) return
    const nextCells = cells.map((cell) => {
      const key = cellKey(cell.module_code, cell.action_code)
      if (!selected.includes(key)) return cell
      return {
        ...cell,
        state: 'herite',
        override: null,
        allowed: !!cell.from_post,
        origin: 'heritage_poste',
      }
    })
    updateDraft({ cells: nextCells, restore_lab_scope: selected.length === cells.length })
  }

  const visibleKeys = []
  for (const family of families) {
    if (!openFamilies[family.code]) continue
    for (const actionCode of family.actions) {
      if (moduleCells.some((cell) => cell.action_code === actionCode)) {
        visibleKeys.push(cellKey(moduleCode, actionCode))
      }
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="flex flex-wrap items-center gap-4 rounded-xl border border-border bg-surface px-4 py-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-nge text-sm font-semibold text-white">
          {(profile?.initials || 'P').slice(0, 2)}
        </div>
        <div className="min-w-[220px] flex-1">
          <div className="text-sm font-semibold text-text">{profile?.title}</div>
          <div className="text-xs text-text-muted">{profile?.subtitle}</div>
        </div>
        <div className="border-l border-border px-4">
          <div className="text-lg font-semibold">{allowedCount}</div>
          <div className="text-[11px] text-text-muted">Autorisés</div>
        </div>
        <div className="border-l border-border px-4">
          <div className="text-lg font-semibold">{deniedCount}</div>
          <div className="text-[11px] text-text-muted">Interdits</div>
        </div>
        {mode === 'user' ? (
          <div className="border-l border-border px-4">
            <div className="text-lg font-semibold">{customCount}</div>
            <div className="text-[11px] text-text-muted">Personnalisés</div>
          </div>
        ) : null}
      </div>

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-border bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium">Droits d’exécution</span>
              <Select value={moduleCode} onChange={(event) => { setModuleCode(event.target.value); setSelected([]) }}>
                {modules.map((module) => (
                  <option key={module.code} value={module.code}>{module.label}</option>
                ))}
              </Select>
            </div>
            <Button size="sm" onClick={() => setOpenFamilies(Object.fromEntries(families.map((family) => [family.code, !allOpen])))}>
              {allOpen ? 'Tout replier' : 'Tout déplier'}
            </Button>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <div className="grid grid-cols-[22px_minmax(0,1.2fr)_minmax(180px,1fr)_minmax(140px,0.9fr)_minmax(120px,0.8fr)] gap-2 border-b border-border bg-bg px-4 py-2 text-[10px] font-semibold uppercase tracking-wide text-text-muted">
              <input
                type="checkbox"
                checked={visibleKeys.length > 0 && visibleKeys.every((key) => selected.includes(key))}
                onChange={(event) => setSelected(event.target.checked ? visibleKeys : [])}
                aria-label="Sélectionner les actions visibles"
              />
              <span>Action</span>
              <span>Décision</span>
              <span>Périmètre</span>
              <span>Droit effectif</span>
            </div>
            {families.map((family) => (
              <div key={family.code}>
                <button
                  type="button"
                  className="flex w-full items-center justify-between border-t border-border bg-[#edf3fb] px-4 py-2.5 text-left text-sm font-medium text-nge"
                  onClick={() => setOpenFamilies((current) => ({ ...current, [family.code]: !current[family.code] }))}
                >
                  <span>{openFamilies[family.code] ? '⌄' : '›'} {family.label}</span>
                  <span className="text-xs font-normal text-text-muted">{family.actions.length} actions</span>
                </button>
                {openFamilies[family.code] ? family.actions.map((actionCode) => {
                  const action = actionByCode.get(actionCode)
                  const cell = moduleCells.find((item) => item.action_code === actionCode)
                  if (!action || !cell) return null
                  const key = cellKey(moduleCode, actionCode)
                  const decision = mode === 'user' ? (cell.state || 'herite') : (cell.allowed ? 'autorise' : 'interdit')
                  return (
                    <div key={key} className={`grid grid-cols-[22px_minmax(0,1.2fr)_minmax(180px,1fr)_minmax(140px,0.9fr)_minmax(120px,0.8fr)] items-center gap-2 border-t border-border px-4 py-2 text-xs ${selected.includes(key) ? 'bg-[#f2f7ff]' : ''}`}>
                      <input
                        type="checkbox"
                        checked={selected.includes(key)}
                        onChange={() => setSelected((current) => current.includes(key) ? current.filter((item) => item !== key) : [...current, key])}
                        aria-label={action.label}
                      />
                      <div className="font-medium">{action.label}</div>
                      <div className="flex rounded bg-bg p-0.5">
                        {(mode === 'user' ? ['herite', 'autorise', 'interdit'] : ['autorise', 'interdit']).map((value) => (
                          <button
                            key={value}
                            type="button"
                            disabled={!canEdit}
                            onClick={() => applyDecision(actionCode, value)}
                            className={`flex-1 rounded px-1 py-1 ${decision === value ? (value === 'autorise' ? 'bg-[#d7f4e8] font-semibold text-[#006646]' : value === 'interdit' ? 'bg-[#ffe5e5] font-semibold text-[#a52a32]' : 'bg-surface font-semibold text-nge') : 'text-text-muted'}`}
                          >
                            {value === 'herite' ? 'Hérité' : value === 'autorise' ? 'Autorisé' : 'Interdit'}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        className="rounded border border-border px-2 py-1 text-left"
                        onClick={() => {
                          setSelected([key])
                          setPanelScope(cell.lab_scope_code || draft.lab_scope_code || 'none')
                          setPanelLabs(draft.lab_codes || [])
                        }}
                      >
                        {labScopeLabel(cell.lab_scope_code || draft.lab_scope_code, labScopes)}
                      </button>
                      <div>
                        <div className={cell.allowed ? 'font-semibold text-[#087456]' : 'font-semibold text-[#ac343d]'}>
                          {cell.allowed ? 'Autorisé' : 'Interdit'}
                        </div>
                        <div className="text-[10px] text-text-muted">{ORIGIN_LABEL[cell.origin] || (mode === 'user' ? 'Poste' : 'Poste')}</div>
                      </div>
                    </div>
                  )
                }) : null}
              </div>
            ))}
          </div>
        </div>

        <aside className="rounded-xl border border-border bg-surface p-4">
          <div className="inline-flex rounded bg-[#fff3c9] px-2 py-1 text-[11px] font-semibold text-[#775200]">
            {selected.length} action{selected.length === 1 ? '' : 's'} sélectionnée{selected.length === 1 ? '' : 's'}
          </div>
          <h3 className="mt-3 text-sm font-semibold">Périmètre d’action</h3>
          <p className="mt-1 text-xs text-text-muted">
            {selected.length
              ? selected.map((key) => actionByCode.get(key.split(':')[1])?.label).filter(Boolean).join(' · ')
              : 'Cochez les actions à modifier.'}
          </p>
          <label className="mt-3 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">
            Accès au laboratoire
            <Select className="mt-1 w-full" value={panelScope} onChange={(event) => setPanelScope(event.target.value)} disabled={!canEdit}>
              {labScopes.map((scope) => (
                <option key={scope.code} value={scope.code}>{scope.label}</option>
              ))}
            </Select>
          </label>
          {panelScope === 'selected_labs' ? (
            <div className="mt-3 flex flex-col gap-2">
              {laboratoires.map((lab) => (
                <label key={lab.code} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={panelLabs.includes(lab.code)}
                    disabled={!canEdit}
                    onChange={() => setPanelLabs((current) => current.includes(lab.code) ? current.filter((code) => code !== lab.code) : [...current, lab.code])}
                  />
                  <span className="flex-1">{lab.nom || lab.code}</span>
                  <span className="rounded bg-[#eaf1ff] px-1.5 py-0.5 text-[10px] font-semibold text-nge">{lab.code}</span>
                </label>
              ))}
            </div>
          ) : null}
          <Button
            className="mt-3 w-full"
            variant="primary"
            disabled={!canEdit || !selected.length || (panelScope === 'selected_labs' && !panelLabs.length)}
            onClick={applyPerimeter}
          >
            Appliquer le périmètre
          </Button>
          {mode === 'user' ? (
            <Button className="mt-2 w-full" disabled={!canEdit || !selected.length} onClick={restoreSelection}>
              Rétablir l’héritage
            </Button>
          ) : null}
          <div className="mt-4 rounded-lg bg-bg p-3 text-xs leading-relaxed text-text-muted">
            {mode === 'user'
              ? 'Une décision individuelle remplace celle du poste pour cette action.'
              : 'Les utilisateurs héritent de ces droits sauf exception individuelle.'}
            {' '}Les compétences techniques restent contrôlées séparément.
          </div>
        </aside>
      </div>

      <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface px-4 py-3">
        <span className="text-xs text-text-muted">
          {dirty ? 'Modifications en attente' : 'Aucune modification en attente'}
        </span>
        <div className="flex gap-2">
          <Button onClick={onCancel} disabled={!dirty || saving}>Annuler</Button>
          <Button variant="primary" onClick={onSave} disabled={!canEdit || !dirty || saving}>
            {saving ? 'Enregistrement…' : 'Enregistrer'}
          </Button>
        </div>
      </div>
    </div>
  )
}
