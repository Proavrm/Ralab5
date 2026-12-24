/**
 * AdminPage.jsx — Administration RaLab (onglets)
 * Utilisateurs · Laboratoires · Rôles & permissions
 */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { adminApi, api } from '@/services/api'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import UserProfileModal from '@/components/admin/UserProfileModal'
import PinSecurityModal, { PinRecoveryModeControl } from '@/components/admin/PinSecurityModal'
import UserAuthorizationsModal from '@/components/admin/UserAuthorizationsModal'
import AuthorizationEditor from '@/components/admin/AuthorizationEditor'
import LaboratoireGeoModal from '@/components/admin/LaboratoireGeoModal'
import OrgAdminPanel from '@/components/admin/OrgAdminPanel'
import { FicheMain, FichePageShell, FicheTopbar } from '@/components/layout/FicheLayout'
import { approvedUserEmailError } from '@/lib/userEmail'

const ADMIN_PANEL_CLASS = 'bg-surface border border-border rounded-xl overflow-hidden flex flex-col flex-1 min-h-0 w-full'
const ROLES = ['admin', 'labo', 'etudes', 'exploitation', 'consult']
const ROLE_LABEL = { admin: 'Administrateur', labo: 'Laboratoire', etudes: 'Études', exploitation: 'Exploitation', consult: 'Consultation' }
const USER_SORT_COLUMNS = [
  { key: 'name', label: 'Nom' },
  { key: 'email', label: 'Email' },
  { key: 'role', label: 'Rôle' },
  { key: 'emploi', label: 'Emploi / niveau' },
  { key: 'service', label: 'Service' },
  { key: 'status', label: 'Statut' },
]

function normalizeSearch(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

function userSortValue(user, key) {
  if (key === 'name') return user.display_name || ''
  if (key === 'email') return user.email || ''
  if (key === 'role') return ROLE_LABEL[user.role_code] || user.role_code || ''
  if (key === 'emploi') return user.employment_level_label || ''
  if (key === 'service') return user.service_code || ''
  if (key === 'status') return user.is_active ? 'Actif' : 'Inactif'
  return ''
}

function Badge({ text }) {
  return <span className="inline-block px-1.5 py-0.5 rounded text-[10px] bg-[#f1efe8] text-[#5f5e5a]">{text}</span>
}

function FG({ label, children, hint }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-xs font-medium text-text-muted">{label}</label>
      {children}
      {hint && <span className="text-[10px] text-text-muted">{hint}</span>}
    </div>
  )
}

function buildUserForm(editUser) {
  if (editUser) {
    return {
      email: editUser.email,
      display_name: editUser.display_name,
      role_code: editUser.role_code,
      service_code: editUser.service_code || '',
      employment_level_code: editUser.employment_level_code || '',
      is_active: editUser.is_active,
    }
  }

  return {
    email: '',
    display_name: '',
    role_code: 'labo',
    service_code: '',
    employment_level_code: '',
    is_active: true,
  }
}

// ── User Modal ─────────────────────────────────────────────────────────────────
function UserModal({ open, onClose, editUser, employmentLevels }) {
  const qc = useQueryClient()
  const isEdit = !!editUser
  const [form, setForm] = useState(() => buildUserForm(editUser))

  useEffect(() => {
    if (open) setForm(buildUserForm(editUser))
  }, [editUser, open])

  const mutation = useMutation({
    mutationFn: (data) => {
      const emailError = approvedUserEmailError(data.email)
      if (emailError) throw new Error(emailError)
      return isEdit
        ? api.put(`/admin/users/${encodeURIComponent(editUser.email)}`, data)
        : api.post('/admin/users', data)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-users'] }); onClose() },
  })

  function set(k, v) { setForm(f => ({ ...f, [k]: v })) }

  return (
    <Modal open={open} onClose={onClose} title={isEdit ? 'Modifier l\'utilisateur' : 'Nouvel utilisateur'} size="sm">
      <div className="flex flex-col gap-3">
        <FG label="Email *" hint="Domaines acceptés : nge.fr, guintoli.fr et nge-routes.fr.">
          <Input type="email" value={form.email} onChange={e => set('email', e.target.value)}
            readOnly={isEdit} className={isEdit ? 'text-text-muted' : ''}
            placeholder="prenom.nom@nge.fr" />
        </FG>
        <FG label="Nom affiché *">
          <Input value={form.display_name} onChange={e => set('display_name', e.target.value)}
            placeholder="Prénom Nom" />
        </FG>
        <FG label="Rôle">
          <Select value={form.role_code} onChange={e => set('role_code', e.target.value)} className="w-full">
            {ROLES.map(r => <option key={r} value={r}>{ROLE_LABEL[r] || r}</option>)}
          </Select>
        </FG>
        <FG label="Service / Code labo" hint="Code depuis Administration → Laboratoires (région, agence ou labo).">
          <Input value={form.service_code} onChange={e => set('service_code', e.target.value)}
            placeholder="SP, PDC, SVV, ARS…" />
        </FG>
        <FG label="Emploi / niveau" hint="Patamar professionnel utilisé para tri e futura ficha de compétences">
          <Select value={form.employment_level_code} onChange={e => set('employment_level_code', e.target.value)} className="w-full">
            <option value="">Non renseigné</option>
            {employmentLevels.map(level => (
              <option key={level.employment_level_code} value={level.employment_level_code}>{level.label}</option>
            ))}
          </Select>
        </FG>
        {isEdit && (
          <FG label="Statut">
            <Select value={String(form.is_active)} onChange={e => set('is_active', e.target.value === 'true')} className="w-full">
              <option value="true">Actif</option>
              <option value="false">Inactif</option>
            </Select>
          </FG>
        )}
        {mutation.error && (
          <p className="text-danger text-xs bg-red-50 border border-red-200 rounded px-3 py-2">{mutation.error.message}</p>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button onClick={onClose} variant="secondary">Annuler</Button>
          <Button onClick={() => mutation.mutate(form)} variant="primary"
            disabled={mutation.isPending || !form.email || !form.display_name}>
            {mutation.isPending ? 'Enregistrement…' : 'Enregistrer'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

// ── Main ───────────────────────────────────────────────────────────────────────
const ADMIN_TABS = [
  ['users', '👤 Utilisateurs'],
  ['labs', '🏭 Laboratoires'],
  ['roles', '🔑 Autorisations par poste'],
]

export default function AdminPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialTab = ADMIN_TABS.some(([key]) => key === searchParams.get('tab'))
    ? searchParams.get('tab')
    : 'users'
  const [tab, setTab] = useState(initialTab)
  const [userModalOpen, setUserModalOpen] = useState(false)
  const [profileUserEmail, setProfileUserEmail] = useState('')
  const [authorizationEmail, setAuthorizationEmail] = useState('')
  const [pinSecurityEmail, setPinSecurityEmail] = useState('')
  const [selectedLab, setSelectedLab] = useState(null)
  const [userSearch, setUserSearch] = useState('')
  const [userSort, setUserSort] = useState({ key: 'name', direction: 'asc' })
  const [heldProfileUser, setHeldProfileUser] = useState(null)

  const { data: users = [], isLoading: usersLoading } = useQuery({
    queryKey: ['admin-users'],
    queryFn: () => adminApi.users.list(),
  })

  const { data: authorizationAccess } = useQuery({
    queryKey: ['authorization-access'],
    queryFn: () => adminApi.authorizations.access(),
  })
  const canEditAuthorizations = !!authorizationAccess?.can_edit

  const visibleUsers = useMemo(() => {
    const query = normalizeSearch(userSearch)
    const filtered = users.filter((user) => {
      if (!query) return true
      const haystack = normalizeSearch([
        user.display_name,
        user.email,
        ROLE_LABEL[user.role_code] || user.role_code,
        user.employment_level_label,
        user.service_code,
        user.is_active ? 'actif' : 'inactif',
      ].filter(Boolean).join(' '))
      return haystack.includes(query)
    })
    const direction = userSort.direction === 'desc' ? -1 : 1
    return [...filtered].sort((left, right) => {
      const result = userSortValue(left, userSort.key).localeCompare(
        userSortValue(right, userSort.key),
        'fr',
        { sensitivity: 'base' },
      )
      return result * direction
    })
  }, [userSearch, userSort, users])

  function toggleUserSort(key) {
    setUserSort((current) => (
      current.key === key
        ? { key, direction: current.direction === 'asc' ? 'desc' : 'asc' }
        : { key, direction: 'asc' }
    ))
  }

  const { data: employmentLevels = [] } = useQuery({
    queryKey: ['admin-employment-levels'],
    queryFn: () => adminApi.employmentLevels.list(),
  })

  const { data: perms = [] } = useQuery({
    queryKey: ['admin-perms'],
    queryFn: () => api.get('/admin/permissions'),
  })

  const { data: postMatrix, isLoading: postMatrixLoading } = useQuery({
    queryKey: ['authorization-matrix'],
    queryFn: () => adminApi.authorizations.matrix(),
    enabled: tab === 'roles',
  })
  const [postDraft, setPostDraft] = useState(null)
  const [selectedPostCode, setSelectedPostCode] = useState('')

  useEffect(() => {
    if (postMatrix?.posts) {
      setPostDraft(postMatrix)
      setSelectedPostCode((current) => current || postMatrix.posts[0]?.code || '')
    }
  }, [postMatrix])

  const savePostMatrixMutation = useMutation({
    mutationFn: (posts) => adminApi.authorizations.updateMatrix(posts),
    onSuccess: (data) => {
      qc.setQueryData(['authorization-matrix'], data)
      qc.invalidateQueries({ queryKey: ['user-authorizations'] })
      qc.invalidateQueries({ queryKey: ['my-authorizations'] })
    },
  })

  const resetPostMatrixMutation = useMutation({
    mutationFn: () => adminApi.authorizations.resetMatrix(),
    onSuccess: (data) => {
      qc.setQueryData(['authorization-matrix'], data)
      qc.invalidateQueries({ queryKey: ['user-authorizations'] })
      qc.invalidateQueries({ queryKey: ['my-authorizations'] })
    },
  })

  function postMatrixPayload(matrix) {
    return (matrix?.posts || []).map((post) => ({
      code: post.code,
      scope_code: post.scope_code,
      grants: post.grants || {},
      lab_scope_code: post.lab_scope_code || '',
      lab_codes: post.lab_codes || [],
      action_scopes: post.action_scopes || {},
    }))
  }

  function postEditorDraft(matrix, postCode) {
    const post = (matrix?.posts || []).find((item) => item.code === postCode)
    if (!post) return null
    const cells = []
    for (const module of matrix.modules || []) {
      for (const action of matrix.actions || []) {
        const allowed = (post.grants?.[module.code] || []).includes(action.code)
        cells.push({
          module_code: module.code,
          action_code: action.code,
          allowed,
          from_post: allowed,
          state: allowed ? 'autorise' : 'interdit',
          origin: 'heritage_poste',
          lab_scope_code: post.action_scopes?.[`${module.code}.${action.code}`] || post.lab_scope_code || 'none',
        })
      }
    }
    return {
      lab_scope_code: post.lab_scope_code || 'none',
      lab_codes: post.lab_codes || [],
      action_scopes: post.action_scopes || {},
      cells,
    }
  }

  function applyPostEditorDraft(matrix, postCode, draft) {
    if (!matrix?.posts || !draft) return matrix
    return {
      ...matrix,
      posts: matrix.posts.map((post) => {
        if (post.code !== postCode) return post
        const grants = {}
        for (const cell of draft.cells || []) {
          if (!cell.allowed) continue
          grants[cell.module_code] = [...(grants[cell.module_code] || []), cell.action_code]
        }
        return {
          ...post,
          grants,
          lab_scope_code: draft.lab_scope_code,
          lab_codes: draft.lab_codes || [],
          action_scopes: draft.action_scopes || {},
        }
      }),
    }
  }

  const postMatrixDirty = Boolean(postDraft) && JSON.stringify(postMatrixPayload(postDraft)) !== JSON.stringify(postMatrixPayload(postMatrix))

  const { data: labsPayload, isLoading: labsLoading } = useQuery({
    queryKey: ['admin-labs'],
    queryFn: () => adminApi.labs.list(),
    enabled: tab === 'labs',
  })
  const labs = labsPayload?.laboratoires ?? []

  const toggleActiveMutation = useMutation({
    mutationFn: ({ email, active }) => adminApi.users.toggleActive(email, active),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-users'] }),
  })

  const listedProfileUser = users.find((candidate) => candidate.email === profileUserEmail) || null
  const selectedUser = useMemo(() => {
    if (listedProfileUser) return listedProfileUser
    if (profileUserEmail && heldProfileUser) return { ...heldProfileUser, email: profileUserEmail }
    return null
  }, [heldProfileUser, listedProfileUser, profileUserEmail])

  useEffect(() => {
    if (listedProfileUser) setHeldProfileUser(listedProfileUser)
  }, [listedProfileUser])

  useEffect(() => {
    const requested = searchParams.get('tab')
    if (requested && ADMIN_TABS.some(([key]) => key === requested) && requested !== tab) {
      setTab(requested)
    }
  }, [searchParams, tab])

  function selectTab(nextTab) {
    setTab(nextTab)
    setSearchParams(nextTab === 'users' ? {} : { tab: nextTab }, { replace: true })
  }

  function openCreate() { setUserModalOpen(true) }
  function openEdit(u) { setProfileUserEmail(u.email) }

  const permLabel = (code) => {
    const p = perms.find(p => p.permission_code === code)
    return p?.label || code
  }

  return (
    <FichePageShell className="overflow-hidden">
      <FicheTopbar
        backLabel="← Accueil"
        onBack={() => navigate('/dashboard')}
        eyebrow="Administration"
        title="Administration"
        subtitle="Référentiels et droits — utilisateurs, laboratoires RST, permissions."
      >
        {tab === 'users' && (
          <Button variant="primary" size="sm" onClick={openCreate}>+ Nouvel utilisateur</Button>
        )}
      </FicheTopbar>

      <FicheMain className="flex-1 min-h-0 overflow-hidden">
      <div className="flex h-full min-h-0 w-full flex-col gap-5">

      {/* Onglets */}
      <div className="flex gap-0 border-b border-border shrink-0">
        {ADMIN_TABS.map(([key, label]) => (
          <button key={key} onClick={() => selectTab(key)}
            className={`px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
              tab === key ? 'border-nge text-nge' : 'border-transparent text-text-muted hover:text-text'
            }`}>
            {label}
          </button>
        ))}
      </div>

      {/* Tab: Utilisateurs */}
      {tab === 'users' && (
        <div className={ADMIN_PANEL_CLASS}>
          <div className="border-b border-border px-4 py-3 shrink-0">
            <Input
              value={userSearch}
              onChange={(event) => setUserSearch(event.target.value)}
              placeholder="Rechercher un nom, un email, un rôle, un poste ou un service"
            />
            {canEditAuthorizations ? <PinRecoveryModeControl /> : null}
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                {USER_SORT_COLUMNS.map((column) => {
                  const active = userSort.key === column.key
                  const mark = active ? (userSort.direction === 'asc' ? ' ↑' : ' ↓') : ''
                  return (
                    <th key={column.key} className="sticky top-0 z-10 bg-bg px-4 py-2.5 text-left text-[11px] font-medium text-text-muted border-b border-border">
                      <button
                        type="button"
                        onClick={() => toggleUserSort(column.key)}
                        className="inline-flex items-center gap-1 hover:text-text"
                      >
                        {column.label}{mark}
                      </button>
                    </th>
                  )
                })}
                <th className="sticky top-0 z-10 bg-bg px-4 py-2.5 text-left text-[11px] font-medium text-text-muted border-b border-border">Permissions</th>
                <th className="sticky top-0 z-10 bg-bg px-4 py-2.5 text-left text-[11px] font-medium text-text-muted border-b border-border">Actions</th>
              </tr>
            </thead>
            <tbody>
              {usersLoading ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-xs text-text-muted">Chargement…</td></tr>
              ) : visibleUsers.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-xs text-text-muted">{userSearch ? 'Aucun utilisateur pour cette recherche.' : 'Aucun utilisateur'}</td></tr>
              ) : visibleUsers.map(u => (
                <tr key={u.email} className="border-b border-border hover:bg-bg transition-colors">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-full bg-gradient-to-br from-nge to-purple-500 flex items-center justify-center text-white text-[10px] font-bold shrink-0">
                        {(u.display_name || '?').split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2)}
                      </div>
                      <span className="text-[13px] font-medium">{u.display_name}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-text-muted">{u.email}</td>
                  <td className="px-4 py-3 text-xs">{ROLE_LABEL[u.role_code] || u.role_code}</td>
                  <td className="px-4 py-3 text-xs">{u.employment_level_label || '—'}</td>
                  <td className="px-4 py-3 text-xs">{u.service_code || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      u.is_active ? 'bg-[#eaf3de] text-[#3b6d11]' : 'bg-[#f1efe8] text-[#5f5e5a]'
                    }`}>
                      {u.is_active ? 'Actif' : 'Inactif'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {(u.permissions || []).slice(0, 3).map(p => <Badge key={p} text={permLabel(p)} />)}
                      {(u.permissions || []).length > 3 && <Badge text={`+${u.permissions.length - 3}`} />}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1.5">
                      {canEditAuthorizations ? (
                        <>
                          <Button size="sm" onClick={() => setAuthorizationEmail(u.email)} title="Autorisations">Droits</Button>
                          <Button size="sm" onClick={() => setPinSecurityEmail(u.email)} title="Sécurité du PIN">PIN</Button>
                        </>
                      ) : null}
                      <Button size="sm" onClick={() => openEdit(u)}>✏️</Button>
                      <Button size="sm"
                        onClick={() => toggleActiveMutation.mutate({ email: u.email, active: !u.is_active })}>
                        {u.is_active ? '🚫' : '✅'}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      )}

      {tab === 'labs' && (
        <div className={ADMIN_PANEL_CLASS}>
          <div className="border-b border-border px-4 py-3 flex flex-wrap items-center justify-between gap-3 shrink-0">
            <div className="text-[12px] leading-relaxed text-text-muted">
              Référentiel central des laboratoires — lu par toute l&apos;application (demandes, planning, rapports…).
            </div>
            <Button size="sm" variant="primary" onClick={() => setSelectedLab({ isNew: true })}>
              + Créer laboratoire
            </Button>
          </div>
          <div className="shrink-0 max-h-64 overflow-auto">
            <OrgAdminPanel />
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                {['Code', 'Nom', 'Région', 'Agence', 'Équipe', 'Équip.', 'Coords', 'Statut', ''].map((heading) => (
                  <th key={heading || 'actions'} className="sticky top-0 z-10 bg-bg px-4 py-2.5 text-left text-[11px] font-medium text-text-muted border-b border-border">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {labsLoading ? (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-xs text-text-muted">Chargement…</td></tr>
              ) : labs.length === 0 ? (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-xs text-text-muted">Aucun laboratoire</td></tr>
              ) : labs.map((lab) => (
                <tr key={lab.code} className="border-b border-border hover:bg-bg transition-colors">
                  <td className="px-4 py-3 text-xs font-semibold">{lab.code}</td>
                  <td className="px-4 py-3 text-xs">{lab.name}</td>
                  <td className="px-4 py-3 text-xs">{lab.region_label || lab.region || '—'}</td>
                  <td className="px-4 py-3 text-xs">{lab.agence_label || lab.agence_code || '—'}</td>
                  <td className="px-4 py-3 text-xs">
                    {lab.staff_active_count ?? 0} actif{(lab.staff_active_count ?? 0) > 1 ? 's' : ''}
                    {lab.responsable_email ? (
                      <div className="text-[10px] text-text-muted truncate max-w-[140px]" title={lab.responsable_email}>
                        Resp. {lab.responsable?.display_name || lab.responsable_email}
                      </div>
                    ) : null}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {lab.equipment?.linked ? (lab.equipment.total ?? 0) : '—'}
                  </td>
                  <td className="px-4 py-3 text-xs font-mono">
                    {lab.has_coords ? `${lab.lat}, ${lab.lon}` : '—'}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      lab.is_active ? 'bg-[#eaf3de] text-[#3b6d11]' : 'bg-[#f1efe8] text-[#5f5e5a]'
                    }`}>
                      {lab.is_active ? 'Actif' : 'Inactif'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <Button size="sm" onClick={() => setSelectedLab(lab)}>✏️</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      )}

      {tab === 'roles' && (
        <div className={`${ADMIN_PANEL_CLASS} p-4`}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="text-[12px] leading-relaxed text-text-muted max-w-[820px]">
              Un poste donne la base. Une exception individuelle reste dans Droits, sur la fiche utilisateur.
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Select value={selectedPostCode} onChange={(event) => setSelectedPostCode(event.target.value)}>
                {((postDraft || postMatrix)?.posts || []).map((post) => (
                  <option key={post.code} value={post.code}>{post.label}</option>
                ))}
              </Select>
              {canEditAuthorizations ? (
                <Button
                  size="sm"
                  onClick={() => resetPostMatrixMutation.mutate()}
                  disabled={resetPostMatrixMutation.isPending || savePostMatrixMutation.isPending || !postMatrix?.customized}
                >
                  Modèle initial
                </Button>
              ) : null}
            </div>
          </div>
          {(savePostMatrixMutation.error || resetPostMatrixMutation.error) ? (
            <p className="mb-2 text-xs text-danger">
              {(savePostMatrixMutation.error || resetPostMatrixMutation.error).message}
            </p>
          ) : null}
          {postMatrixLoading || !postDraft ? (
            <p className="px-4 py-8 text-center text-xs text-text-muted">Chargement…</p>
          ) : (
            <AuthorizationEditor
              mode="post"
              catalog={postDraft}
              draft={postEditorDraft(postDraft, selectedPostCode)}
              saved={postEditorDraft(postMatrix, selectedPostCode)}
              canEdit={canEditAuthorizations}
              saving={savePostMatrixMutation.isPending}
              dirty={postMatrixDirty}
              onDraftChange={(draft) => setPostDraft((current) => applyPostEditorDraft(current, selectedPostCode, draft))}
              onCancel={() => setPostDraft(postMatrix)}
              onSave={() => savePostMatrixMutation.mutate(postMatrixPayload(postDraft))}
              profile={{
                initials: 'P',
                title: ((postDraft.posts || []).find((post) => post.code === selectedPostCode) || {}).label || 'Poste',
                subtitle: ((postDraft.posts || []).find((post) => post.code === selectedPostCode) || {}).scope_label || '',
              }}
            />
          )}
        </div>
      )}

      </div>
      </FicheMain>

      <UserModal
        open={userModalOpen}
        onClose={() => setUserModalOpen(false)}
        editUser={null}
        employmentLevels={employmentLevels}
      />

      <UserProfileModal
        open={Boolean(profileUserEmail)}
        onClose={() => setProfileUserEmail('')}
        user={selectedUser}
        onEmailChange={setProfileUserEmail}
        employmentLevels={employmentLevels}
      />

      <UserAuthorizationsModal
        open={Boolean(authorizationEmail)}
        email={authorizationEmail}
        onClose={() => setAuthorizationEmail('')}
      />

      <PinSecurityModal
        open={Boolean(pinSecurityEmail)}
        email={pinSecurityEmail}
        onClose={() => setPinSecurityEmail('')}
      />

      <LaboratoireGeoModal
        open={Boolean(selectedLab)}
        onClose={() => setSelectedLab(null)}
        lab={selectedLab}
        onOpenUser={(email) => {
          setSelectedLab(null)
          selectTab('users')
          setProfileUserEmail(email)
        }}
      />
    </FichePageShell>
  )
}
