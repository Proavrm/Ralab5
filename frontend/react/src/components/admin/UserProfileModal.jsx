import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Briefcase, Building2, ClipboardList, PenTool, ShieldCheck, Trash2, Upload, UserRound } from 'lucide-react'
import Modal from '@/components/ui/Modal'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import { adminApi, authApi } from '@/services/api'
import { approvedUserEmailError } from '@/lib/userEmail'
import CompetencyRstCodeEditor from '@/components/admin/CompetencyRstCodeEditor'
import { cn, formatDate } from '@/lib/utils'
import { normalizeLaboCode } from '@/lib/labGeo'
import {
  buildUserOrgAssociation,
  buildLabAgencyLabel,
  isAgenceCode,
  isOrgRegionCode,
  orgRegionLabel,
  agenceLabel,
} from '@/lib/laboratoireOrgCatalog'

const ROLE_OPTIONS = ['admin', 'labo', 'etudes', 'consult']
const ROLE_LABELS = {
  admin: 'Administrateur',
  labo: 'Laboratoire',
  etudes: 'Études',
  consult: 'Consultation',
}

const LEVEL_TONES = {
  N0: 'bg-[#f4f1eb] text-[#6c655e] border-[#ddd5cb]',
  N1: 'bg-[#eef6fd] text-[#185fa5] border-[#cfe4f6]',
  N2: 'bg-[#eef5e6] text-[#3b6d11] border-[#d4e4c1]',
  N3: 'bg-[#fbf1e2] text-[#854f0b] border-[#ecd1a2]',
  N4: 'bg-[#fbe7df] text-[#9f4a13] border-[#efc4aa]',
  N5: 'bg-[#efe8fb] text-[#5f3ca0] border-[#d8c6f1]',
}

function SignaturePinForm({ email }) {
  const [currentPin, setCurrentPin] = useState('')
  const [pin, setPin] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [identity, setIdentity] = useState('')
  const [reset, setReset] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [configured, setConfigured] = useState(false)
  let sessionEmail = ''
  try {
    sessionEmail = String(JSON.parse(window.localStorage.getItem('ralab_user') || 'null')?.email || '').toLowerCase()
  } catch {
    sessionEmail = ''
  }
  const own = sessionEmail && sessionEmail === String(email || '').toLowerCase()

  useEffect(() => {
    if (!own) return undefined
    let cancelled = false
    authApi.signaturePin().then((response) => { if (!cancelled) setConfigured(Boolean(response?.configured)) }).catch(() => {})
    return () => { cancelled = true }
  }, [own])

  if (!own) {
    return <p className="mt-4 text-xs text-text-muted">Seul le titulaire du compte peut définir son code PIN. Un administrateur ne signe pas à sa place.</p>
  }

  async function savePin() {
    setMessage('')
    setError('')
    try {
      await authApi.saveSignaturePin({
        identity_email: identity,
        pin,
        pin_confirmation: confirmation,
        current_pin: currentPin,
        reset,
      })
      setConfigured(true)
      setPin('')
      setConfirmation('')
      setCurrentPin('')
      setMessage('Code PIN enregistré.')
    } catch (err) {
      setError(err?.message || 'Enregistrement du PIN refusé.')
    }
  }

  return (
    <div className="mt-4 rounded-2xl border border-[#d9ddd7] p-3">
      <p className="text-sm font-semibold text-text">Code PIN de signature</p>
      <p className="mt-1 text-xs text-text-muted">{configured ? 'Un PIN est déjà défini. La modification demande le PIN actuel, sauf réinitialisation.' : 'Aucun PIN n’est encore défini.'}</p>
      <div className="mt-3 grid gap-2">
        <Input value={identity} onChange={(event) => setIdentity(event.target.value)} placeholder="Confirmez votre adresse officielle" />
        {configured ? <Input type="password" value={currentPin} onChange={(event) => setCurrentPin(event.target.value)} placeholder="PIN actuel" autoComplete="off" /> : null}
        <Input type="password" value={pin} onChange={(event) => setPin(event.target.value)} placeholder="Nouveau PIN" autoComplete="off" />
        <Input type="password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} placeholder="Confirmation du PIN" autoComplete="off" />
        <label className="flex items-center gap-2 text-xs text-text-muted">
          <input type="checkbox" checked={reset} onChange={(event) => setReset(event.target.checked)} />
          Réinitialiser un PIN oublié
        </label>
        {message ? <p className="text-xs text-[#1d6b3a]">{message}</p> : null}
        {error ? <p className="text-xs text-danger">{error}</p> : null}
        <Button type="button" onClick={() => { void savePin() }}>Enregistrer le PIN</Button>
      </div>
    </div>
  )
}

const TAB_OPTIONS = [
  { key: 'fiche', label: 'Fiche', icon: UserRound },
  { key: 'signatures', label: 'Signatures', icon: PenTool },
  { key: 'competences', label: 'Compétences', icon: ClipboardList },
  { key: 'habilitations', label: 'Habilitations', icon: ShieldCheck },
]

function emptyProfile(email = '') {
  return {
    user_email: email,
    phone: '',
    agency_name: '',
    location_name: '',
    manager_name: '',
    professional_title: '',
    employee_reference: '',
    employment_start_date: '',
    last_reviewed_at: '',
    next_review_due_date: '',
    certifications_notes: '',
    authorizations_notes: '',
    training_notes: '',
    documents_notes: '',
    profile_notes: '',
    signature_display_name: '',
    signature_role_title: '',
    signature_image_data: '',
    signature_notes: '',
    signature_scale_percent: 100,
    signature_offset_x: 0,
    signature_offset_y: 0,
  }
}

function buildBaseForm(user) {
  if (!user) {
    return {
      email: '',
      display_name: '',
      role_code: 'labo',
      service_code: '',
      employment_level_code: '',
      is_active: true,
    }
  }

  return {
    email: user.email || '',
    display_name: user.display_name || '',
    role_code: user.role_code || 'labo',
    service_code: user.service_code || '',
    employment_level_code: user.employment_level_code || '',
    is_active: Boolean(user.is_active),
  }
}

function normalizeDateInput(value) {
  if (!value) return ''
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(value)) return value.slice(0, 10)
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return String(value)
  return parsed.toISOString().slice(0, 10)
}

function buildProfileForm(profile, email = '') {
  const base = emptyProfile(email)
  if (!profile) return base
  return {
    ...base,
    ...profile,
    employment_start_date: normalizeDateInput(profile.employment_start_date),
    last_reviewed_at: normalizeDateInput(profile.last_reviewed_at),
    next_review_due_date: normalizeDateInput(profile.next_review_due_date),
    signature_scale_percent: Number(profile.signature_scale_percent ?? 100),
    signature_offset_x: Number(profile.signature_offset_x ?? 0),
    signature_offset_y: Number(profile.signature_offset_y ?? 0),
  }
}

function buildLabLocationLabel(lab) {
  if (!lab) return ''
  const name = String(lab.name || '').trim()
  const address = String(lab.address || '').trim()
  if (name && address) return `${name} — ${address}`
  return name || address || String(lab.code || '').trim()
}

function buildAssessmentForm() {
  return {
    competency_id: '',
    level_code: 'N1',
    assessed_at: new Date().toISOString().slice(0, 10),
    assessor_name: '',
    source_type: 'manual',
    source_reference: '',
    notes: '',
  }
}

function clampNumber(value, min, max, fallback) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return fallback
  return Math.min(max, Math.max(min, numeric))
}

function readImageFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        resolve(reader.result)
        return
      }
      reject(new Error('Format d’image non pris en charge.'))
    }
    reader.onerror = () => reject(new Error('Impossible de lire le fichier sélectionné.'))
    reader.readAsDataURL(file)
  })
}

function FieldGroup({ label, hint, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-xs font-medium text-text-muted">{label}</label>
      {children}
      {hint ? <span className="text-[10px] text-text-muted">{hint}</span> : null}
    </div>
  )
}

function SectionCard({ title, description, children }) {
  return (
    <section className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-text">{title}</h3>
        {description ? <p className="mt-1 text-xs leading-5 text-text-muted">{description}</p> : null}
      </div>
      {children}
    </section>
  )
}

function SummaryCard({ icon: Icon, title, value, tone = 'default', subtitle }) {
  const tones = {
    default: 'border-[#d9ddd7] bg-white',
    blue: 'border-[#cfe4f6] bg-[#eef6fd]',
    green: 'border-[#d4e4c1] bg-[#eef5e6]',
    amber: 'border-[#ecd1a2] bg-[#fbf1e2]',
  }

  return (
    <div className={cn('rounded-2xl border p-4', tones[tone] || tones.default)}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-text-muted">{title}</p>
          <p className="mt-2 text-lg font-semibold text-text">{value}</p>
          {subtitle ? <p className="mt-1 text-xs text-text-muted">{subtitle}</p> : null}
        </div>
        <div className="rounded-2xl bg-white/80 p-2.5 text-text-muted shadow-sm">
          <Icon size={16} />
        </div>
      </div>
    </div>
  )
}

function LevelBadge({ levelCode, label }) {
  return (
    <span className={cn('inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium', LEVEL_TONES[levelCode] || LEVEL_TONES.N0)}>
      {label || levelCode || '—'}
    </span>
  )
}

function AssociatedLaboratoirePanel({ serviceCode, labs, orgRegions, detail, detailLoading, dirty }) {
  const association = buildUserOrgAssociation(serviceCode, labs, orgRegions)
  const rawCode = String(serviceCode || '').trim()
  const hasSelection = Boolean(rawCode)

  if (!hasSelection || association.kind === 'none') {
    return (
      <SectionCard
        title="Rattachement orga / laboratoire"
        description="Région, agence ou laboratoire — référentiel Administration → Laboratoires."
      >
        <p className="text-xs text-text-muted rounded-xl border border-dashed border-border px-4 py-6 text-center">
          Aucun rattachement. Choisissez une région, une agence ou un laboratoire du référentiel.
        </p>
      </SectionCard>
    )
  }

  if (association.kind === 'unknown') {
    return (
      <SectionCard title="Rattachement orga / laboratoire" description="Référentiel central.">
        <div className="rounded-xl border border-[#ecd1a2] bg-[#fbf1e2] px-4 py-3 text-xs text-[#854f0b]">
          Code <strong>{rawCode.toUpperCase()}</strong> introuvable dans le référentiel orga / laboratoires.
        </div>
      </SectionCard>
    )
  }

  if (association.kind === 'org_region') {
    const isRstArs = association.code === 'ARS'
    return (
      <SectionCard
        title={isRstArs ? 'RST · région ARS' : 'Région associée'}
        description={
          isRstArs
            ? 'Référent Scientifique et Technique — périmètre SP (RA) et PDC (AUV).'
            : 'Le collaborateur est rattaché à toute la région — agences et laboratoires inclus ci-dessous.'
        }
      >
        {dirty ? (
          <div className="mb-3 rounded-lg border border-[#c7d2fe] bg-[#eeeffe] px-3 py-2 text-[11px] text-[#1e3a8a]">
            Aperçu — enregistrez la fiche pour confirmer le rattachement {association.code}.
          </div>
        ) : null}
        <div className="rounded-xl border border-border bg-bg px-4 py-3 mb-3">
          <div className="text-lg font-semibold">{association.code} — {association.label}</div>
          <div className="text-[11px] text-text-muted mt-1">
            {association.laboratoires.length} laboratoire{association.laboratoires.length > 1 ? 's' : ''}
          </div>
        </div>
        <div className="border border-border rounded-lg overflow-hidden">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-bg text-text-muted">
                <th className="text-left px-3 py-2 font-medium">Code</th>
                <th className="text-left px-3 py-2 font-medium">Nom</th>
                <th className="text-left px-3 py-2 font-medium">Agence</th>
                <th className="text-left px-3 py-2 font-medium">Équipe</th>
              </tr>
            </thead>
            <tbody>
              {association.laboratoires.map((lab) => (
                <tr key={lab.code} className="border-t border-border">
                  <td className="px-3 py-2 font-semibold">{lab.code}</td>
                  <td className="px-3 py-2">{lab.name}</td>
                  <td className="px-3 py-2">{lab.agence_label || lab.agence_code || '—'}</td>
                  <td className="px-3 py-2">{lab.staff_active_count ?? 0} actif(s)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>
    )
  }

  if (association.kind === 'agence') {
    return (
      <SectionCard
        title="Agence associée"
        description="Rattachement à une agence — laboratoires de l'agence listés ci-dessous."
      >
        {dirty ? (
          <div className="mb-3 rounded-lg border border-[#c7d2fe] bg-[#eeeffe] px-3 py-2 text-[11px] text-[#1e3a8a]">
            Aperçu — enregistrez pour confirmer l'agence {association.code}.
          </div>
        ) : null}
        <div className="rounded-xl border border-border bg-bg px-4 py-3 mb-3">
          <div className="text-lg font-semibold">{association.code} — {association.label}</div>
          <div className="text-[11px] text-text-muted mt-1">
            Région {association.region_code} · {association.laboratoires.length} labo(s)
          </div>
        </div>
        <div className="border border-border rounded-lg overflow-hidden">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-bg text-text-muted">
                <th className="text-left px-3 py-2 font-medium">Code</th>
                <th className="text-left px-3 py-2 font-medium">Nom</th>
                <th className="text-left px-3 py-2 font-medium">Équipe</th>
              </tr>
            </thead>
            <tbody>
              {association.laboratoires.map((lab) => (
                <tr key={lab.code} className="border-t border-border">
                  <td className="px-3 py-2 font-semibold">{lab.code}</td>
                  <td className="px-3 py-2">{lab.name}</td>
                  <td className="px-3 py-2">{lab.staff_active_count ?? 0} actif(s)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>
    )
  }

  const summary = association.laboratoire || (labs || []).find((lab) => normalizeLaboCode(lab.code) === normalizeLaboCode(rawCode))
  const payload = detail || summary

  if (!payload) {
    return null
  }

  const responsableLabel = payload.responsable?.display_name
    || payload.responsable_email
    || 'Non défini'

  return (
    <SectionCard
      title="Laboratoire associé"
      description="Laboratoire du référentiel — agence et région indiquées ci-dessous."
    >
      {dirty ? (
        <div className="mb-3 rounded-lg border border-[#c7d2fe] bg-[#eeeffe] px-3 py-2 text-[11px] text-[#1e3a8a]">
          Aperçu du labo sélectionné — cliquez « Enregistrer la fiche » pour confirmer le rattachement.
        </div>
      ) : null}

      <div className="mb-3 rounded-lg border border-[#dbe1ea] bg-[#f8fafc] px-3 py-2 text-xs">
        <span className="font-medium text-text">Agence :</span>{' '}
        {association.agence_label || payload.agence_label || payload.agence_code || '—'}
        {' · '}
        <span className="font-medium text-text">Région :</span>{' '}
        {association.region_label || payload.region_label || payload.region || '—'}
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-border bg-bg px-3 py-2">
          <div className="text-[10px] uppercase tracking-wide text-text-muted">Laboratoire</div>
          <div className="mt-1 text-sm font-semibold">{payload.code} — {payload.name}</div>
          <div className="text-[11px] text-text-muted">{payload.agence_label || payload.agence_code || '—'}</div>
        </div>
        <div className="rounded-xl border border-border bg-bg px-3 py-2">
          <div className="text-[10px] uppercase tracking-wide text-text-muted">Responsable</div>
          <div className="mt-1 text-sm font-medium">{responsableLabel}</div>
        </div>
        <div className="rounded-xl border border-border bg-bg px-3 py-2">
          <div className="text-[10px] uppercase tracking-wide text-text-muted">Équipe active</div>
          <div className="mt-1 text-sm font-semibold">
            {detailLoading && !detail ? '…' : (payload.staff_active_count ?? '—')}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-bg px-3 py-2">
          <div className="text-[10px] uppercase tracking-wide text-text-muted">Équipements</div>
          <div className="mt-1 text-sm font-semibold">
            {payload.equipment?.linked ? (payload.equipment.total ?? 0) : '—'}
          </div>
        </div>
      </div>

      <div className="mt-3 grid gap-2 text-xs text-text-muted">
        {payload.address ? (
          <div><span className="font-medium text-text">Adresse :</span> {payload.address}</div>
        ) : null}
        {payload.has_coords ? (
          <div><span className="font-medium text-text">Coords :</span> {payload.lat}, {payload.lon}</div>
        ) : null}
        {payload.report_header ? (
          <div><span className="font-medium text-text">En-tête rapports :</span> {payload.report_header}</div>
        ) : null}
      </div>
    </SectionCard>
  )
}

export default function UserProfileModal({ open, onClose, user, onEmailChange, employmentLevels = [] }) {
  const queryClient = useQueryClient()
  const email = user?.email || ''
  const [activeTab, setActiveTab] = useState('fiche')
  const [baseForm, setBaseForm] = useState(() => buildBaseForm(user))
  const [profileForm, setProfileForm] = useState(() => buildProfileForm(null, email))
  const [assessmentForm, setAssessmentForm] = useState(() => buildAssessmentForm())
  const [catalogSearch, setCatalogSearch] = useState('')
  const [domainFilter, setDomainFilter] = useState('')
  const [contextFilter, setContextFilter] = useState('')
  const [signatureError, setSignatureError] = useState('')
  const signatureInputRef = useRef(null)

  const profileQuery = useQuery({
    queryKey: ['admin-user-profile', email],
    queryFn: () => adminApi.users.profile(email),
    enabled: open && !!email,
  })

  const competencyLevelsQuery = useQuery({
    queryKey: ['admin-competency-levels'],
    queryFn: () => adminApi.competencyLevels.list(),
    enabled: open && !!email,
  })

  const competenciesQuery = useQuery({
    queryKey: ['admin-competencies'],
    queryFn: () => adminApi.competencies.list(),
    enabled: open && !!email,
  })

  const currentCompetenciesQuery = useQuery({
    queryKey: ['admin-user-current-competencies', email],
    queryFn: () => adminApi.users.currentCompetencies(email),
    enabled: open && !!email,
  })

  const competencyHistoryQuery = useQuery({
    queryKey: ['admin-user-competency-history', email],
    queryFn: () => adminApi.users.competencyHistory(email),
    enabled: open && !!email,
  })

  const { data: labsPayload } = useQuery({
    queryKey: ['admin-labs'],
    queryFn: () => adminApi.labs.list(),
    enabled: open,
  })
  const labs = labsPayload?.laboratoires ?? []
  const orgRegions = labsPayload?.org_regions ?? labsPayload?.rst_regions ?? []

  const associatedLabCode = useMemo(() => {
    const text = String(baseForm.service_code || '').trim()
    if (!text || isOrgRegionCode(text, orgRegions) || isAgenceCode(text, orgRegions)) return ''
    return normalizeLaboCode(text)
  }, [baseForm.service_code, orgRegions])

  const associatedLabDetailQuery = useQuery({
    queryKey: ['admin-lab-detail', associatedLabCode],
    queryFn: () => adminApi.labs.get(associatedLabCode),
    enabled: open && Boolean(associatedLabCode) && labs.some((lab) => normalizeLaboCode(lab.code) === associatedLabCode),
  })

  const userAssociation = useMemo(
    () => buildUserOrgAssociation(baseForm.service_code, labs, orgRegions),
    [baseForm.service_code, labs, orgRegions]
  )

  const labAssociationDirty = String(baseForm.service_code || '').trim().toUpperCase()
    !== String(user?.service_code || '').trim().toUpperCase()

  const employmentSubtitle = useMemo(() => {
    const roleLabel = ROLE_LABELS[baseForm.role_code] || baseForm.role_code
    if (userAssociation.kind === 'org_region') {
      const prefix = userAssociation.code === 'ARS' ? 'RST · ' : ''
      return `${roleLabel} · ${prefix}${userAssociation.code} — ${userAssociation.label}`
    }
    if (userAssociation.kind === 'agence') {
      return `${roleLabel} · ${userAssociation.code} — ${userAssociation.label}`
    }
    if (userAssociation.kind === 'laboratoire') {
      return `${roleLabel} · ${userAssociation.code} — ${userAssociation.label}`
    }
    if (String(baseForm.service_code || '').trim()) {
      return `${roleLabel} · ${String(baseForm.service_code).trim().toUpperCase()}`
    }
    return roleLabel
  }, [baseForm.role_code, baseForm.service_code, userAssociation])

  function applyLabDerivedProfileFields(nextServiceCode) {
    const normalized = String(nextServiceCode || '').trim().toUpperCase()
    if (!normalized) {
      setProfileForm((current) => ({
        ...current,
        location_name: '',
      }))
      return
    }

    if (isOrgRegionCode(normalized, orgRegions)) {
      setProfileForm((current) => ({
        ...current,
        location_name: orgRegionLabel(normalized, orgRegions),
        agency_name: '',
        manager_name: current.manager_name,
      }))
      return
    }

    if (isAgenceCode(normalized, orgRegions)) {
      setProfileForm((current) => ({
        ...current,
        location_name: agenceLabel(normalized, orgRegions),
        agency_name: normalized,
        manager_name: current.manager_name,
      }))
      return
    }

    const lab = labs.find((item) => normalizeLaboCode(item.code) === normalizeLaboCode(normalized))
    if (!lab) return

    setProfileForm((current) => ({
      ...current,
      location_name: buildLabLocationLabel(lab),
      agency_name: buildLabAgencyLabel(lab),
      manager_name: lab.responsable?.display_name || current.manager_name,
    }))
  }

  function handleServiceCodeChange(nextServiceCode) {
    setBaseForm((current) => ({ ...current, service_code: nextServiceCode }))
    applyLabDerivedProfileFields(nextServiceCode)
  }

  useEffect(() => {
    if (!open || !associatedLabDetailQuery.data || !labAssociationDirty) return
    const lab = associatedLabDetailQuery.data
    setProfileForm((current) => ({
      ...current,
      location_name: buildLabLocationLabel(lab),
      manager_name: lab.responsable?.display_name || current.manager_name,
    }))
  }, [associatedLabDetailQuery.data, labAssociationDirty, open])

  useEffect(() => {
    if (!open) return
    setActiveTab('fiche')
    setBaseForm(buildBaseForm(user))
    setAssessmentForm(buildAssessmentForm())
    setCatalogSearch('')
    setDomainFilter('')
    setContextFilter('')
    setSignatureError('')
  }, [open, user])

  useEffect(() => {
    if (!open) return
    setBaseForm(buildBaseForm(user))
  }, [user, open])

  useEffect(() => {
    if (!open) return
    setProfileForm(buildProfileForm(profileQuery.data, email))
  }, [profileQuery.data, email, open])

  useEffect(() => {
    if (!open || !labs.length || !user) return
    const code = String(user.service_code || '').trim()
    if (!code) return
    if (isOrgRegionCode(code, orgRegions) || isAgenceCode(code, orgRegions)) return
    const lab = labs.find((item) => normalizeLaboCode(item.code) === normalizeLaboCode(code))
    if (!lab) return
    setProfileForm((current) => {
      const location = String(current.location_name || '').trim()
      if (location) return current
      return {
        ...current,
        location_name: buildLabLocationLabel(lab),
        agency_name: String(current.agency_name || '').trim() || buildLabAgencyLabel(lab),
      }
    })
  }, [open, labs, user, orgRegions])

  const saveProfileMutation = useMutation({
    mutationFn: async (mode) => {
      if (!email) return null
      let savedEmail = email
      if (mode === 'fiche') {
        const nextEmail = String(baseForm.email || '').trim().toLowerCase()
        if (nextEmail !== email) {
          const emailError = approvedUserEmailError(nextEmail)
          if (emailError) throw new Error(emailError)
        }
        const updated = await adminApi.users.update(email, {
          email: nextEmail,
          display_name: baseForm.display_name,
          role_code: baseForm.role_code,
          service_code: baseForm.service_code,
          employment_level_code: baseForm.employment_level_code || null,
          is_active: baseForm.is_active,
        })
        savedEmail = updated?.email || nextEmail
      }

      await adminApi.users.updateProfile(savedEmail, {
        phone: profileForm.phone,
        agency_name: profileForm.agency_name,
        location_name: profileForm.location_name,
        manager_name: profileForm.manager_name,
        professional_title: profileForm.professional_title,
        employee_reference: profileForm.employee_reference,
        employment_start_date: profileForm.employment_start_date || null,
        last_reviewed_at: profileForm.last_reviewed_at || null,
        next_review_due_date: profileForm.next_review_due_date || null,
        certifications_notes: profileForm.certifications_notes,
        authorizations_notes: profileForm.authorizations_notes,
        training_notes: profileForm.training_notes,
        documents_notes: profileForm.documents_notes,
        profile_notes: profileForm.profile_notes,
        signature_display_name: profileForm.signature_display_name,
        signature_role_title: profileForm.signature_role_title,
        signature_image_data: profileForm.signature_image_data,
        signature_notes: profileForm.signature_notes,
        signature_scale_percent: clampNumber(profileForm.signature_scale_percent, 30, 200, 100),
        signature_offset_x: clampNumber(profileForm.signature_offset_x, -160, 160, 0),
        signature_offset_y: clampNumber(profileForm.signature_offset_y, -120, 120, 0),
      })
      return savedEmail
    },
    onSuccess: async (savedEmail) => {
      if (savedEmail && savedEmail !== email) onEmailChange?.(savedEmail)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin-users'] }),
        queryClient.invalidateQueries({ queryKey: ['admin-user-profile', savedEmail || email] }),
        queryClient.invalidateQueries({ queryKey: ['admin-user-profile', email] }),
        queryClient.invalidateQueries({ queryKey: ['admin-labs'] }),
        queryClient.invalidateQueries({ queryKey: ['admin-lab-detail'] }),
      ])
    },
  })

  const createAssessmentMutation = useMutation({
    mutationFn: async () => {
      if (!email) return null
      return adminApi.users.createCompetencyAssessment(email, {
        competency_id: Number(assessmentForm.competency_id),
        level_code: assessmentForm.level_code,
        assessed_at: assessmentForm.assessed_at || null,
        assessor_name: assessmentForm.assessor_name || null,
        source_type: assessmentForm.source_type,
        source_reference: assessmentForm.source_reference || null,
        notes: assessmentForm.notes || null,
      })
    },
    onSuccess: async () => {
      setAssessmentForm((current) => ({
        ...buildAssessmentForm(),
        assessor_name: current.assessor_name,
      }))
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin-user-current-competencies', email] }),
        queryClient.invalidateQueries({ queryKey: ['admin-user-competency-history', email] }),
      ])
    },
  })

  const deleteAssessmentMutation = useMutation({
    mutationFn: (assessmentId) => adminApi.users.deleteCompetencyAssessment(email, assessmentId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin-user-current-competencies', email] }),
        queryClient.invalidateQueries({ queryKey: ['admin-user-competency-history', email] }),
      ])
    },
  })

  const competencyLevels = competencyLevelsQuery.data || []
  const competencies = competenciesQuery.data || []
  const currentCompetencies = currentCompetenciesQuery.data || []
  const competencyHistory = competencyHistoryQuery.data || []

  const domains = useMemo(
    () => [...new Set(competencies.map((item) => item.domain).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'fr')),
    [competencies]
  )

  const contexts = useMemo(
    () => [...new Set(competencies.map((item) => item.context_type).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'fr')),
    [competencies]
  )

  const filteredCompetencies = useMemo(() => {
    const normalizedSearch = catalogSearch.trim().toLowerCase()
    return competencies.filter((item) => {
      const matchesSearch = !normalizedSearch || [item.label, item.reference, item.domain, item.context_type, item.certification]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(normalizedSearch))

      const matchesDomain = !domainFilter || item.domain === domainFilter
      const matchesContext = !contextFilter || item.context_type === contextFilter
      return matchesSearch && matchesDomain && matchesContext
    })
  }, [catalogSearch, competencies, contextFilter, domainFilter])

  const displayedCompetencies = filteredCompetencies.slice(0, 80)
  const selectedCompetency = competencies.find((item) => String(item.competency_id) === String(assessmentForm.competency_id))

  async function handleSignatureFileChange(event) {
    const input = event.target
    const file = input.files?.[0]
    input.value = ''
    if (!file) return

    const allowedTypes = new Set(['image/png', 'image/jpeg', 'image/webp'])
    if (!allowedTypes.has(file.type)) {
      setSignatureError('Formats acceptés : PNG, JPG ou WebP.')
      return
    }
    if (file.size > 2 * 1024 * 1024) {
      setSignatureError('Image trop lourde. Limite fixée à 2 Mo.')
      return
    }

    try {
      const dataUrl = await readImageFileAsDataUrl(file)
      setSignatureError('')
      setProfileForm((current) => ({
        ...current,
        signature_image_data: dataUrl,
        signature_display_name: current.signature_display_name || baseForm.display_name || user.display_name || '',
        signature_role_title: current.signature_role_title || current.professional_title || '',
        signature_scale_percent: 100,
        signature_offset_x: 0,
        signature_offset_y: 0,
      }))
    } catch (error) {
      setSignatureError(error instanceof Error ? error.message : 'Impossible de charger la signature.')
    }
  }

  function handleClearSignature() {
    setSignatureError('')
    if (signatureInputRef.current) {
      signatureInputRef.current.value = ''
    }
    setProfileForm((current) => ({
      ...current,
      signature_image_data: '',
      signature_scale_percent: 100,
      signature_offset_x: 0,
      signature_offset_y: 0,
    }))
  }

  function setSignatureSetting(key, value, min, max, fallback) {
    setProfileForm((current) => ({
      ...current,
      [key]: clampNumber(value, min, max, fallback),
    }))
  }

  function resetSignatureAdjustments() {
    setProfileForm((current) => ({
      ...current,
      signature_scale_percent: 100,
      signature_offset_x: 0,
      signature_offset_y: 0,
    }))
  }

  function handleDeleteAssessment(assessment) {
    const confirmed = window.confirm(
      `Supprimer cette évaluation de l'historique ?\n\n` +
      `${assessment.competency_label}\n${formatDate(assessment.assessed_at)} • ${assessment.level_code}\n\n` +
      'Cette action retire seulement cette ligne d’historique. Si c’était la dernière évaluation de cet essai, le niveau courant sera recalculé automatiquement.'
    )
    if (!confirmed) return

    deleteAssessmentMutation.mutate(assessment.assessment_id)
  }

  const countsByLevel = useMemo(() => {
    const counts = {}
    for (const assessment of currentCompetencies) {
      counts[assessment.level_code] = (counts[assessment.level_code] || 0) + 1
    }
    return counts
  }, [currentCompetencies])

  const completionRatio = competencies.length ? Math.round((currentCompetencies.length / competencies.length) * 100) : 0
  const mappedRstCount = competencies.filter((item) => item.rst_code).length

  if (!user) return null

  return (
    <Modal open={open} onClose={onClose} title={`Fiche utilisateur — ${user.display_name}`} size="2xl">
      <div className="flex flex-col gap-5">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <SummaryCard icon={UserRound} title="Utilisateur" value={user.display_name} subtitle={user.email} />
          <SummaryCard icon={Briefcase} title="Emploi" value={user.employment_level_label || 'Non renseigné'} subtitle={employmentSubtitle} tone="blue" />
          <SummaryCard
            icon={Building2}
            title={
              userAssociation.kind === 'org_region'
                ? (userAssociation.code === 'ARS' ? 'RST · région ARS' : 'Région')
                : userAssociation.kind === 'agence'
                  ? 'Agence'
                  : 'Laboratoire'
            }
            value={
              userAssociation.kind === 'org_region' || userAssociation.kind === 'agence'
                ? userAssociation.label
                : (associatedLabDetailQuery.data?.name
                  || labs.find((lab) => normalizeLaboCode(lab.code) === associatedLabCode)?.name
                  || (userAssociation.label || 'Non rattaché'))
            }
            subtitle={
              userAssociation.kind === 'org_region'
                ? `${userAssociation.laboratoires?.length || 0} labo(s) · ${userAssociation.code}`
                : userAssociation.kind === 'agence'
                  ? `${userAssociation.laboratoires?.length || 0} labo(s) · ${userAssociation.code}`
                  : (associatedLabCode
                    ? `${userAssociation.agence_label || userAssociation.agence_code || '—'} · ${associatedLabCode}`
                    : 'Choisir région, agence ou labo')
            }
            tone={userAssociation.kind !== 'none' ? 'green' : 'amber'}
          />
          <SummaryCard icon={ClipboardList} title="Compétences courantes" value={String(currentCompetencies.length)} subtitle={`${completionRatio}% du catalogue officiel`} tone="green" />
          <SummaryCard icon={ShieldCheck} title="Suivi" value={profileForm.next_review_due_date ? formatDate(profileForm.next_review_due_date) : 'À planifier'} subtitle="Prochaine revue" tone="amber" />
        </div>

        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {TAB_OPTIONS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={cn(
                'inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium transition-colors',
                activeTab === key
                  ? 'border-nge bg-[#eef6fd] text-nge'
                  : 'border-border bg-surface text-text-muted hover:text-text'
              )}
            >
              <Icon size={14} />
              {label}
            </button>
          ))}
        </div>

        {activeTab === 'fiche' ? (
          <div className="grid gap-4 xl:grid-cols-[1.1fr_1fr]">
            <SectionCard title="Identité" description="Informations de contact et référence interne du collaborateur.">
              <div className="grid gap-3 md:grid-cols-2">
                <FieldGroup label="Nom affiché">
                  <Input value={baseForm.display_name} onChange={(event) => setBaseForm((current) => ({ ...current, display_name: event.target.value }))} />
                </FieldGroup>
                <FieldGroup label="Email professionnel" hint="Domaines acceptés : nge.fr, guintoli.fr et nge-routes.fr.">
                  <Input
                    type="email"
                    value={baseForm.email}
                    onChange={(event) => setBaseForm((current) => ({ ...current, email: event.target.value }))}
                  />
                </FieldGroup>
                <FieldGroup label="Téléphone">
                  <Input value={profileForm.phone} onChange={(event) => setProfileForm((current) => ({ ...current, phone: event.target.value }))} placeholder="06 00 00 00 00" />
                </FieldGroup>
                <FieldGroup label="Référence interne">
                  <Input value={profileForm.employee_reference} onChange={(event) => setProfileForm((current) => ({ ...current, employee_reference: event.target.value }))} placeholder="Matricule, code RH, etc." />
                </FieldGroup>
                <FieldGroup label="Statut">
                  <Select value={String(baseForm.is_active)} onChange={(event) => setBaseForm((current) => ({ ...current, is_active: event.target.value === 'true' }))}>
                    <option value="true">Actif</option>
                    <option value="false">Inactif</option>
                  </Select>
                </FieldGroup>
              </div>
            </SectionCard>

            <SectionCard title="Emploi et parcours" description="Axe professionnel distinct du rôle de sécurité et des compétences par essai.">
              <div className="grid gap-3 md:grid-cols-2">
                <FieldGroup label="Rôle applicatif">
                  <Select value={baseForm.role_code} onChange={(event) => setBaseForm((current) => ({ ...current, role_code: event.target.value }))}>
                    {ROLE_OPTIONS.map((roleCode) => (
                      <option key={roleCode} value={roleCode}>{ROLE_LABELS[roleCode] || roleCode}</option>
                    ))}
                  </Select>
                </FieldGroup>
                <FieldGroup label="Patamar / emploi">
                  <Select value={baseForm.employment_level_code} onChange={(event) => setBaseForm((current) => ({ ...current, employment_level_code: event.target.value }))}>
                    <option value="">Non renseigné</option>
                    {employmentLevels.map((level) => (
                      <option key={level.employment_level_code} value={level.employment_level_code}>{level.label}</option>
                    ))}
                  </Select>
                </FieldGroup>
                <FieldGroup label="Rattachement orga / labo" hint="Région, agence ou laboratoire du référentiel. Met à jour la localisation.">
                  <Select
                    value={baseForm.service_code}
                    onChange={(event) => handleServiceCodeChange(event.target.value)}
                  >
                    <option value="">— Non rattaché —</option>
                    <optgroup label="Régions">
                      {orgRegions.map((region) => (
                        <option key={region.code} value={region.code}>
                          {region.code} — {region.label}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="Agences">
                      {orgRegions.flatMap((region) => (region.agences || []).map((agence) => (
                        <option key={agence.code} value={agence.code}>
                          {agence.code} — {agence.label}
                        </option>
                      )))}
                    </optgroup>
                    <optgroup label="Laboratoires">
                      {labs.map((lab) => (
                        <option key={lab.code} value={lab.code}>
                          {lab.code} — {lab.name}
                        </option>
                      ))}
                    </optgroup>
                  </Select>
                </FieldGroup>
                <FieldGroup label="Fonction affichée">
                  <Input value={profileForm.professional_title} onChange={(event) => setProfileForm((current) => ({ ...current, professional_title: event.target.value }))} placeholder="Titre libre si besoin" />
                </FieldGroup>
                <FieldGroup label="Agence" hint="Code agence (RA, AUV…) — pré-rempli depuis le laboratoire.">
                  <Input value={profileForm.agency_name} onChange={(event) => setProfileForm((current) => ({ ...current, agency_name: event.target.value }))} placeholder="RA ou AUV" />
                </FieldGroup>
                <FieldGroup label="Localisation" hint="Pré-rempli depuis le laboratoire ; modifiable si besoin (base vie, déplacement…).">
                  <Input value={profileForm.location_name} onChange={(event) => setProfileForm((current) => ({ ...current, location_name: event.target.value }))} placeholder="Ville, laboratoire, base vie..." />
                </FieldGroup>
                <FieldGroup label="Manager / référent">
                  <Input value={profileForm.manager_name} onChange={(event) => setProfileForm((current) => ({ ...current, manager_name: event.target.value }))} placeholder="Responsable direct" />
                </FieldGroup>
                <FieldGroup label="Date d'entrée">
                  <Input type="date" value={profileForm.employment_start_date} onChange={(event) => setProfileForm((current) => ({ ...current, employment_start_date: event.target.value }))} />
                </FieldGroup>
              </div>
            </SectionCard>

            <div className="xl:col-span-2">
              <AssociatedLaboratoirePanel
                serviceCode={baseForm.service_code}
                labs={labs}
                orgRegions={orgRegions}
                detail={associatedLabDetailQuery.data}
                detailLoading={associatedLabDetailQuery.isLoading}
                dirty={labAssociationDirty}
              />
            </div>

            <SectionCard title="Notes générales" description="Contexte libre, observations de suivi ou informations utiles pour la fiche.">
              <FieldGroup label="Observations">
                <Textarea rows={8} value={profileForm.profile_notes} onChange={(event) => setProfileForm((current) => ({ ...current, profile_notes: event.target.value }))} placeholder="Notes libres, points de vigilance, contexte du parcours..." />
              </FieldGroup>
            </SectionCard>

            <div className="flex flex-col justify-between rounded-2xl border border-[#d9ddd7] bg-[#f8fbfa] p-4">
              <div className="space-y-3 text-sm text-text-muted">
                <p className="font-semibold text-text">Ce bloc enregistre la fiche de base.</p>
                <p>Il ne remplace pas le rôle de sécurité ni la matrice de compétences. Il sert à structurer l'identité, l'emploi et le contexte RH/opérationnel du collaborateur.</p>
                <p>Les compétences par essai se gèrent dans l'onglet dédié avec historique daté.</p>
              </div>
              <div className="mt-5 flex items-center justify-end gap-2">
                {saveProfileMutation.error ? <p className="mr-auto text-xs text-danger">{saveProfileMutation.error.message}</p> : null}
                <Button variant="secondary" onClick={onClose}>Fermer</Button>
                <Button variant="primary" onClick={() => saveProfileMutation.mutate('fiche')} disabled={saveProfileMutation.isPending || !baseForm.display_name || !String(baseForm.email || '').trim()}>
                  {saveProfileMutation.isPending ? 'Enregistrement…' : 'Enregistrer la fiche'}
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {activeTab === 'signatures' ? (
          <div className="grid gap-4 xl:grid-cols-[0.95fr_1.05fr]">
            <SectionCard title="Signature visuelle" description="Image stockée sur la fiche utilisateur pour un futur usage sur rapports, devis et visas de validation.">
              <div className="flex flex-col gap-4">
                <div className="rounded-2xl border border-dashed border-border bg-white p-4 min-h-[260px] flex items-center justify-center">
                  {profileForm.signature_image_data ? (
                    <div className="w-full flex flex-col gap-4">
                      <div className="relative h-[220px] overflow-hidden rounded-xl border border-[#d9ddd7] bg-[#fbfcfe] shadow-inner">
                        <div className="absolute left-5 top-4 text-[10px] font-medium uppercase tracking-[0.14em] text-text-muted">Aperçu d’insertion</div>
                        <div className="absolute inset-x-5 bottom-14 border-b border-dashed border-[#bcc6d4]" />
                        <div className="absolute left-5 bottom-4 text-[10px] text-text-muted">Zone de signature document</div>
                        <div
                          className="absolute left-5 bottom-[56px]"
                          style={{
                            transform: `translate(${profileForm.signature_offset_x}px, ${profileForm.signature_offset_y}px) scale(${profileForm.signature_scale_percent / 100})`,
                            transformOrigin: 'left bottom',
                          }}
                        >
                          <img
                            src={profileForm.signature_image_data}
                            alt={`Signature de ${profileForm.signature_display_name || baseForm.display_name || user.display_name}`}
                            className="max-h-[120px] max-w-[320px] object-contain select-none pointer-events-none"
                          />
                        </div>
                      </div>
                      <div className="text-center">
                        <div className="text-sm font-semibold text-text">
                          {profileForm.signature_display_name || baseForm.display_name || user.display_name}
                        </div>
                        <div className="text-xs text-text-muted">
                          {profileForm.signature_role_title || profileForm.professional_title || user.employment_level_label || 'Titre non renseigné'}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="text-center text-text-muted">
                      <PenTool size={28} className="mx-auto mb-3 opacity-60" />
                      <p className="text-sm font-medium text-text">Aucune signature enregistrée</p>
                      <p className="mt-1 text-xs">Ajoute ici l’image de signature à réutiliser plus tard dans les documents générés.</p>
                    </div>
                  )}
                </div>

                <input
                  ref={signatureInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={handleSignatureFileChange}
                />

                <div className="flex flex-wrap gap-2">
                  <Button variant="primary" onClick={() => signatureInputRef.current?.click()}>
                    <Upload size={14} />
                    {profileForm.signature_image_data ? 'Remplacer l’image' : 'Importer une signature'}
                  </Button>
                  {profileForm.signature_image_data ? (
                    <Button variant="secondary" onClick={handleClearSignature}>
                      <Trash2 size={14} />
                      Retirer l’image
                    </Button>
                  ) : null}
                </div>

                <div className="rounded-2xl border border-[#d9ddd7] bg-[#f8fbfa] px-3 py-3 text-[11px] text-text-muted">
                  Formats acceptés : PNG, JPG ou WebP. Taille conseillée : signature sur fond transparent, largeur raisonnable, maximum 2 Mo.
                </div>

                {signatureError ? <p className="text-xs text-danger">{signatureError}</p> : null}
              </div>
            </SectionCard>

            <SectionCard title="Paramètres de signature" description="Nom, titre et notes à réutiliser lorsque la signature sera injectée dans les rapports, devis ou autres validations métier.">
              <div className="grid gap-3 md:grid-cols-2">
                <FieldGroup label="Nom affiché sous la signature">
                  <Input
                    value={profileForm.signature_display_name}
                    onChange={(event) => setProfileForm((current) => ({ ...current, signature_display_name: event.target.value }))}
                    placeholder={baseForm.display_name || user.display_name || 'Nom du signataire'}
                  />
                </FieldGroup>
                <FieldGroup label="Titre / fonction affichée">
                  <Input
                    value={profileForm.signature_role_title}
                    onChange={(event) => setProfileForm((current) => ({ ...current, signature_role_title: event.target.value }))}
                    placeholder={profileForm.professional_title || user.employment_level_label || 'Fonction du signataire'}
                  />
                </FieldGroup>
              </div>

              <div className="mt-4 grid gap-3 md:grid-cols-3">
                <FieldGroup label="Échelle" hint={`${clampNumber(profileForm.signature_scale_percent, 30, 200, 100)} %`}>
                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min="30"
                      max="200"
                      step="5"
                      value={clampNumber(profileForm.signature_scale_percent, 30, 200, 100)}
                      onChange={(event) => setSignatureSetting('signature_scale_percent', event.target.value, 30, 200, 100)}
                      className="flex-1 accent-nge"
                    />
                    <Input
                      type="number"
                      min="30"
                      max="200"
                      step="5"
                      value={clampNumber(profileForm.signature_scale_percent, 30, 200, 100)}
                      onChange={(event) => setSignatureSetting('signature_scale_percent', event.target.value, 30, 200, 100)}
                      className="w-20"
                    />
                  </div>
                </FieldGroup>
                <FieldGroup label="Décalage horizontal" hint={`${clampNumber(profileForm.signature_offset_x, -160, 160, 0)} px`}>
                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min="-160"
                      max="160"
                      step="2"
                      value={clampNumber(profileForm.signature_offset_x, -160, 160, 0)}
                      onChange={(event) => setSignatureSetting('signature_offset_x', event.target.value, -160, 160, 0)}
                      className="flex-1 accent-nge"
                    />
                    <Input
                      type="number"
                      min="-160"
                      max="160"
                      step="2"
                      value={clampNumber(profileForm.signature_offset_x, -160, 160, 0)}
                      onChange={(event) => setSignatureSetting('signature_offset_x', event.target.value, -160, 160, 0)}
                      className="w-20"
                    />
                  </div>
                </FieldGroup>
                <FieldGroup label="Décalage vertical" hint={`${clampNumber(profileForm.signature_offset_y, -120, 120, 0)} px`}>
                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min="-120"
                      max="120"
                      step="2"
                      value={clampNumber(profileForm.signature_offset_y, -120, 120, 0)}
                      onChange={(event) => setSignatureSetting('signature_offset_y', event.target.value, -120, 120, 0)}
                      className="flex-1 accent-nge"
                    />
                    <Input
                      type="number"
                      min="-120"
                      max="120"
                      step="2"
                      value={clampNumber(profileForm.signature_offset_y, -120, 120, 0)}
                      onChange={(event) => setSignatureSetting('signature_offset_y', event.target.value, -120, 120, 0)}
                      className="w-20"
                    />
                  </div>
                </FieldGroup>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="secondary" onClick={resetSignatureAdjustments} disabled={!profileForm.signature_image_data}>
                  Réinitialiser l’ajustement
                </Button>
              </div>

              <div className="mt-3 grid gap-3">
                <FieldGroup label="Notes d’usage / périmètre">
                  <Textarea
                    rows={6}
                    value={profileForm.signature_notes}
                    onChange={(event) => setProfileForm((current) => ({ ...current, signature_notes: event.target.value }))}
                    placeholder="Ex. signature utilisée para rapports géotechniques, devis, visa interne, validation laboratoire..."
                  />
                </FieldGroup>
              </div>

              <SignaturePinForm email={email} />
              <div className="mt-4 rounded-2xl border border-[#d9ddd7] bg-[#fafaf8] p-3 text-xs text-text-muted">
                <p className="font-semibold text-text">Visa graphique</p>
                <p className="mt-1">L’image, le nom, la fonction et les décalages sont copiés au moment de la signature. Une modification ultérieure de cette fiche ne change pas une signature déjà enregistrée. Ce visa n’est pas une signature électronique qualifiée.</p>
              </div>

              <div className="mt-5 flex items-center justify-end gap-2">
                {saveProfileMutation.error ? <p className="mr-auto text-xs text-danger">{saveProfileMutation.error.message}</p> : null}
                <Button variant="secondary" onClick={onClose}>Fermer</Button>
                <Button variant="primary" onClick={() => saveProfileMutation.mutate('signatures')} disabled={saveProfileMutation.isPending}>
                  {saveProfileMutation.isPending ? 'Enregistrement…' : 'Enregistrer la signature'}
                </Button>
              </div>
            </SectionCard>
          </div>
        ) : null}

        {activeTab === 'competences' ? (
          <div className="flex flex-col gap-4">
            <SectionCard title="Ajouter une évaluation" description="Nouveau niveau sur un essai du catalogue officiel. La dernière évaluation devient le niveau courant.">
              <div className="grid gap-3 lg:grid-cols-[1.3fr_0.9fr_0.9fr]">
                <FieldGroup label="Recherche dans le catalogue" hint={`${filteredCompetencies.length} essai(s) correspondent aux filtres.`}>
                  <Input value={catalogSearch} onChange={(event) => setCatalogSearch(event.target.value)} placeholder="Chercher un essai, une référence, un domaine..." />
                </FieldGroup>
                <FieldGroup label="Domaine">
                  <Select value={domainFilter} onChange={(event) => setDomainFilter(event.target.value)}>
                    <option value="">Tous</option>
                    {domains.map((domain) => <option key={domain} value={domain}>{domain}</option>)}
                  </Select>
                </FieldGroup>
                <FieldGroup label="Contexte">
                  <Select value={contextFilter} onChange={(event) => setContextFilter(event.target.value)}>
                    <option value="">Tous</option>
                    {contexts.map((context) => <option key={context} value={context}>{context}</option>)}
                  </Select>
                </FieldGroup>
              </div>

              <div className="mt-3 grid gap-3 lg:grid-cols-[1.6fr_0.8fr_0.8fr_0.8fr]">
                <FieldGroup label="Essai / compétence" hint={filteredCompetencies.length > displayedCompetencies.length ? `Affichage limité aux ${displayedCompetencies.length} premiers résultats.` : null}>
                  <Select value={assessmentForm.competency_id} onChange={(event) => setAssessmentForm((current) => ({ ...current, competency_id: event.target.value }))}>
                    <option value="">Sélectionner un essai</option>
                    {displayedCompetencies.map((competency) => (
                      <option key={competency.competency_id} value={String(competency.competency_id)}>
                        {competency.domain} • {competency.context_type} • {competency.label}
                      </option>
                    ))}
                  </Select>
                </FieldGroup>
                <FieldGroup label="Niveau">
                  <Select value={assessmentForm.level_code} onChange={(event) => setAssessmentForm((current) => ({ ...current, level_code: event.target.value }))}>
                    {competencyLevels.map((level) => (
                      <option key={level.level_code} value={level.level_code}>{level.level_code} — {level.label}</option>
                    ))}
                  </Select>
                </FieldGroup>
                <FieldGroup label="Date d'évaluation">
                  <Input type="date" value={assessmentForm.assessed_at} onChange={(event) => setAssessmentForm((current) => ({ ...current, assessed_at: event.target.value }))} />
                </FieldGroup>
                <FieldGroup label="Source">
                  <Select value={assessmentForm.source_type} onChange={(event) => setAssessmentForm((current) => ({ ...current, source_type: event.target.value }))}>
                    <option value="manual">Manuel</option>
                    <option value="validation">Validation</option>
                    <option value="excel_import">Import Excel</option>
                  </Select>
                </FieldGroup>
              </div>

              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                <FieldGroup label="Évaluateur / formateur">
                  <Input value={assessmentForm.assessor_name} onChange={(event) => setAssessmentForm((current) => ({ ...current, assessor_name: event.target.value }))} placeholder="Nom du référent ou formateur" />
                </FieldGroup>
                <FieldGroup label="Référence source">
                  <Input value={assessmentForm.source_reference} onChange={(event) => setAssessmentForm((current) => ({ ...current, source_reference: event.target.value }))} placeholder="PV, mail, audit, fichier..." />
                </FieldGroup>
              </div>

              <div className="mt-3 grid gap-3 lg:grid-cols-[1fr_320px]">
                <FieldGroup label="Notes d'évaluation">
                  <Textarea rows={3} value={assessmentForm.notes} onChange={(event) => setAssessmentForm((current) => ({ ...current, notes: event.target.value }))} placeholder="Conditions, remarques, points à consolider..." />
                </FieldGroup>
                <div className="rounded-2xl border border-[#d9ddd7] bg-[#fafaf8] p-3 text-xs text-text-muted">
                  <p className="font-semibold text-text">Essai sélectionné</p>
                  {selectedCompetency ? (
                    <div className="mt-2 space-y-1.5">
                      <p>{selectedCompetency.label}</p>
                      <p>{selectedCompetency.domain} • {selectedCompetency.context_type}</p>
                      <p>Référence: {selectedCompetency.reference || '—'}</p>
                      <p>Certification: {selectedCompetency.certification || '—'}</p>
                    </div>
                  ) : (
                    <p className="mt-2">Choisis un essai pour voir son contexte.</p>
                  )}
                </div>
              </div>

              <div className="mt-4 flex items-center justify-end gap-2">
                {createAssessmentMutation.error ? <p className="mr-auto text-xs text-danger">{createAssessmentMutation.error.message}</p> : null}
                <Button variant="primary" onClick={() => createAssessmentMutation.mutate()} disabled={createAssessmentMutation.isPending || !assessmentForm.competency_id}>
                  {createAssessmentMutation.isPending ? 'Ajout…' : 'Ajouter l’évaluation'}
                </Button>
              </div>
            </SectionCard>

            <div className="grid gap-3 md:grid-cols-4">
              <SummaryCard icon={ClipboardList} title="Catalogue officiel" value={String(competencies.length)} subtitle="Essais disponibles" />
              <SummaryCard icon={ClipboardList} title="Codes RST" value={`${mappedRstCount}/${competencies.length}`} subtitle="Mappés pour consignes" tone="blue" />
              <SummaryCard icon={ClipboardList} title="Niveau courant" value={String(currentCompetencies.length)} subtitle="Essais évalués" tone="green" />
              <SummaryCard icon={ShieldCheck} title="Couverture" value={`${completionRatio}%`} subtitle="Par rapport au catalogue" tone="amber" />
            </div>

            <SectionCard
              title="Codes RST opérationnels"
              description="Associer nos sigles métier (PMT, SC, FWD, DE…) aux essais du catalogue officiel. Utilisé dans les consignes passation / demande — à affiner progressivement."
            >
              <CompetencyRstCodeEditor competencies={competencies} />
            </SectionCard>

            <SectionCard title="Répartition des niveaux courants" description="Vue synthétique du niveau actuellement retenu pour chaque essai évalué.">
              <div className="flex flex-wrap gap-2">
                {competencyLevels.map((level) => (
                  <div key={level.level_code} className="rounded-2xl border border-border bg-white px-3 py-2 text-sm">
                    <div className="flex items-center gap-2">
                      <LevelBadge levelCode={level.level_code} label={level.level_code} />
                      <span className="font-semibold text-text">{countsByLevel[level.level_code] || 0}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-text-muted">{level.label}</p>
                  </div>
                ))}
              </div>
            </SectionCard>

            <SectionCard title="Niveaux courants" description="Dernière évaluation connue pour chaque essai.">
              {currentCompetenciesQuery.isLoading ? (
                <p className="text-xs text-text-muted">Chargement…</p>
              ) : currentCompetencies.length === 0 ? (
                <p className="text-xs text-text-muted">Aucune compétence évaluée pour l'instant.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-sm">
                    <thead>
                      <tr>
                        {['Essai','Domaine','Contexte','Niveau','Évalué le','Évaluateur'].map((header) => (
                          <th key={header} className="border-b border-border bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted">{header}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {currentCompetencies.map((assessment) => (
                        <tr key={assessment.assessment_id} className="border-b border-border">
                          <td className="px-3 py-2">
                            <div className="font-medium text-text">{assessment.competency_label}</div>
                            <div className="text-[11px] text-text-muted">{assessment.reference || 'Sans référence'}</div>
                          </td>
                          <td className="px-3 py-2 text-xs">{assessment.domain}</td>
                          <td className="px-3 py-2 text-xs">{assessment.context_type}</td>
                          <td className="px-3 py-2"><LevelBadge levelCode={assessment.level_code} label={assessment.level_code} /></td>
                          <td className="px-3 py-2 text-xs">{formatDate(assessment.assessed_at)}</td>
                          <td className="px-3 py-2 text-xs">{assessment.assessor_name || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>

            <SectionCard title="Historique des évaluations" description="Traçabilité complète des niveaux saisis pour ce collaborateur.">
              {competencyHistoryQuery.isLoading ? (
                <p className="text-xs text-text-muted">Chargement…</p>
              ) : competencyHistory.length === 0 ? (
                <p className="text-xs text-text-muted">Aucun historique pour l'instant.</p>
              ) : (
                <div className="max-h-[320px] overflow-auto">
                  {deleteAssessmentMutation.error ? <p className="px-3 py-2 text-xs text-danger">{deleteAssessmentMutation.error.message}</p> : null}
                  <table className="w-full border-collapse text-sm">
                    <thead>
                      <tr>
                        {['Date','Essai','Niveau','Source','Notes','Action'].map((header) => (
                          <th key={header} className="border-b border-border bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted">{header}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {competencyHistory.map((assessment) => {
                        const isDeleting = deleteAssessmentMutation.isPending && deleteAssessmentMutation.variables === assessment.assessment_id

                        return (
                          <tr key={assessment.assessment_id} className="border-b border-border align-top">
                            <td className="px-3 py-2 text-xs whitespace-nowrap">{formatDate(assessment.assessed_at)}</td>
                            <td className="px-3 py-2 text-xs">
                              <div className="font-medium text-text">{assessment.competency_label}</div>
                              <div className="text-[11px] text-text-muted">{assessment.domain} • {assessment.context_type}</div>
                            </td>
                            <td className="px-3 py-2"><LevelBadge levelCode={assessment.level_code} label={assessment.level_code} /></td>
                            <td className="px-3 py-2 text-xs">
                              <div>{assessment.source_type}</div>
                              <div className="text-[11px] text-text-muted">{assessment.assessor_name || assessment.source_reference || '—'}</div>
                            </td>
                            <td className="px-3 py-2 text-xs text-text-muted">{assessment.notes || '—'}</td>
                            <td className="px-3 py-2">
                              <Button
                                size="sm"
                                variant="danger"
                                onClick={() => handleDeleteAssessment(assessment)}
                                disabled={isDeleting}
                              >
                                <Trash2 size={14} />
                                {isDeleting ? 'Suppression…' : 'Supprimer'}
                              </Button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>
          </div>
        ) : null}

        {activeTab === 'habilitations' ? (
          <div className="grid gap-4 xl:grid-cols-[0.9fr_1.1fr]">
            <SectionCard title="Pilotage des revues" description="Dates de revue et suivi documentaire global du collaborateur.">
              <div className="grid gap-3 md:grid-cols-2">
                <FieldGroup label="Dernière revue">
                  <Input type="date" value={profileForm.last_reviewed_at} onChange={(event) => setProfileForm((current) => ({ ...current, last_reviewed_at: event.target.value }))} />
                </FieldGroup>
                <FieldGroup label="Prochaine revue">
                  <Input type="date" value={profileForm.next_review_due_date} onChange={(event) => setProfileForm((current) => ({ ...current, next_review_due_date: event.target.value }))} />
                </FieldGroup>
              </div>

              <div className="mt-4 grid gap-3">
                <FieldGroup label="Habilitations / autorisations">
                  <Textarea rows={5} value={profileForm.authorizations_notes} onChange={(event) => setProfileForm((current) => ({ ...current, authorizations_notes: event.target.value }))} placeholder="Autorisations de conduite, nucléaire, terrain, laboratoire, etc." />
                </FieldGroup>
                <FieldGroup label="Certifications et documents">
                  <Textarea rows={5} value={profileForm.certifications_notes} onChange={(event) => setProfileForm((current) => ({ ...current, certifications_notes: event.target.value }))} placeholder="Certifications, attestations, dates de validité..." />
                </FieldGroup>
              </div>
            </SectionCard>

            <SectionCard title="Formation et pièces associées" description="Zone libre pour capitaliser les éléments qui ne relèvent pas directement d'un essai du catalogue.">
              <div className="grid gap-3">
                <FieldGroup label="Formations suivies / à prévoir">
                  <Textarea rows={5} value={profileForm.training_notes} onChange={(event) => setProfileForm((current) => ({ ...current, training_notes: event.target.value }))} placeholder="Formations externes, montée en compétence, besoins de formation..." />
                </FieldGroup>
                <FieldGroup label="Documents disponibles">
                  <Textarea rows={5} value={profileForm.documents_notes} onChange={(event) => setProfileForm((current) => ({ ...current, documents_notes: event.target.value }))} placeholder="Lien SharePoint, pièces RH, scans, habilitations..." />
                </FieldGroup>
              </div>

              <div className="mt-5 flex items-center justify-end gap-2">
                {saveProfileMutation.error ? <p className="mr-auto text-xs text-danger">{saveProfileMutation.error.message}</p> : null}
                <Button variant="secondary" onClick={onClose}>Fermer</Button>
                <Button variant="primary" onClick={() => saveProfileMutation.mutate('habilitations')} disabled={saveProfileMutation.isPending}>
                  {saveProfileMutation.isPending ? 'Enregistrement…' : 'Enregistrer habilitations'}
                </Button>
              </div>
            </SectionCard>
          </div>
        ) : null}
      </div>
    </Modal>
  )
}