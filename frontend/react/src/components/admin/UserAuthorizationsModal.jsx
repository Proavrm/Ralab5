import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import Modal from '@/components/ui/Modal'
import AuthorizationEditor from '@/components/admin/AuthorizationEditor'

function toDraft(data) {
  if (!data) return null
  return {
    lab_scope_code: data.user_lab_scope_code || data.lab_scope_code || 'none',
    lab_codes: data.lab_codes || [],
    action_scopes: {},
    restore_lab_scope: false,
    cells: (data.cells || []).map((cell) => ({ ...cell })),
  }
}

export default function UserAuthorizationsModal({ email, open, onClose }) {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['user-authorizations', email],
    queryFn: () => adminApi.users.authorizations(email),
    enabled: open && !!email,
  })
  const saved = useMemo(() => toDraft(query.data), [query.data])
  const [draft, setDraft] = useState(null)

  useEffect(() => {
    setDraft(toDraft(query.data))
  }, [query.data])

  const saveMutation = useMutation({
    mutationFn: (payload) => adminApi.users.updateAuthorizations(email, payload),
    onSuccess: (data) => {
      queryClient.setQueryData(['user-authorizations', email], data)
      queryClient.invalidateQueries({ queryKey: ['my-authorizations'] })
      onClose()
    },
  })

  function save() {
    const grants = []
    for (const cell of draft?.cells || []) {
      if (cell.state === 'autorise' || cell.state === 'interdit') {
        const allowed = cell.state === 'autorise'
        if (allowed !== !!cell.from_post) {
          grants.push({
            module_code: cell.module_code,
            action_code: cell.action_code,
            allowed,
          })
        }
      }
    }
    const actionScopes = {}
    for (const cell of draft?.cells || []) {
      if (cell.lab_scope_code) {
        actionScopes[`${cell.module_code}.${cell.action_code}`] = cell.lab_scope_code
      }
    }
    saveMutation.mutate({
      grants,
      lab_scope_code: draft.lab_scope_code,
      lab_codes: draft.lab_codes || [],
      action_scopes: actionScopes,
      restore_lab_scope: !!draft.restore_lab_scope,
    })
  }

  const data = query.data

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={data?.display_name ? `Autorisations · ${data.display_name}` : 'Autorisations'}
      size="4xl"
    >
      {query.isLoading ? (
        <p className="text-xs text-text-muted">Chargement…</p>
      ) : query.error ? (
        <p className="text-xs text-danger">{query.error.message}</p>
      ) : (
        <AuthorizationEditor
          mode="user"
          catalog={data}
          draft={draft}
          saved={saved}
          canEdit
          saving={saveMutation.isPending}
          onDraftChange={setDraft}
          onCancel={() => setDraft(saved)}
          onSave={save}
          profile={{
            initials: (data?.display_name || 'U').slice(0, 2).toUpperCase(),
            title: data?.display_name || 'Utilisateur',
            subtitle: [data?.employment_level_label, data?.service_code, data?.scope_label].filter(Boolean).join(' · '),
          }}
        />
      )}
      {saveMutation.error ? <p className="mt-2 text-xs text-danger">{saveMutation.error.message}</p> : null}
    </Modal>
  )
}
