import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import Button from '@/components/ui/Button'
import Modal from '@/components/ui/Modal'

function cellKey(moduleCode, actionCode) {
  return `${moduleCode}:${actionCode}`
}

export default function UserAuthorizationsModal({ email, open, onClose }) {
  const queryClient = useQueryClient()
  const [checked, setChecked] = useState({})

  const query = useQuery({
    queryKey: ['user-authorizations', email],
    queryFn: () => adminApi.users.authorizations(email),
    enabled: open && !!email,
  })

  useEffect(() => {
    if (!query.data) return
    const next = {}
    for (const cell of query.data.cells || []) {
      next[cellKey(cell.module_code, cell.action_code)] = !!cell.allowed
    }
    setChecked(next)
  }, [query.data])

  const cellsByKey = useMemo(() => {
    const map = new Map()
    for (const cell of query.data?.cells || []) {
      map.set(cellKey(cell.module_code, cell.action_code), cell)
    }
    return map
  }, [query.data])

  const saveMutation = useMutation({
    mutationFn: (grants) => adminApi.users.updateAuthorizations(email, grants),
    onSuccess: (data) => {
      queryClient.setQueryData(['user-authorizations', email], data)
      onClose()
    },
  })

  function toggle(moduleCode, actionCode) {
    const key = cellKey(moduleCode, actionCode)
    setChecked((current) => ({ ...current, [key]: !current[key] }))
  }

  function save() {
    const grants = []
    for (const cell of query.data?.cells || []) {
      const key = cellKey(cell.module_code, cell.action_code)
      const allowed = !!checked[key]
      if (allowed !== !!cell.from_post) {
        grants.push({
          module_code: cell.module_code,
          action_code: cell.action_code,
          allowed,
        })
      }
    }
    saveMutation.mutate(grants)
  }

  const data = query.data
  const locked = !!data?.full_control

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={data?.display_name ? `Autorisations · ${data.display_name}` : 'Autorisations'}
      size="2xl"
    >
      {query.isLoading ? (
        <p className="text-xs text-text-muted">Chargement…</p>
      ) : query.error ? (
        <p className="text-xs text-danger">{query.error.message}</p>
      ) : (
        <div className="flex flex-col gap-4">
          <p className="text-xs text-text-muted">
            {data?.employment_level_label || 'Poste non renseigné'}
            {data?.scope_label ? ` · ${data.scope_label}` : ''}
            {locked ? ' · Contrôle total, non modifiable ici.' : ' · Le poste donne la base. Une case changée devient une exception pour cet utilisateur.'}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr>
                  <th className="px-2 py-2 text-left font-medium text-text-muted">Module</th>
                  {(data?.actions || []).map((action) => (
                    <th key={action.code} className="px-2 py-2 text-center font-medium text-text-muted">{action.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(data?.modules || []).map((module) => (
                  <tr key={module.code} className="border-t border-border">
                    <td className="px-2 py-2 font-medium">{module.label}</td>
                    {(data?.actions || []).map((action) => {
                      const key = cellKey(module.code, action.code)
                      const cell = cellsByKey.get(key)
                      const active = !!checked[key]
                      const exception = cell && active !== !!cell.from_post
                      return (
                        <td key={action.code} className="px-2 py-2 text-center">
                          <input
                            type="checkbox"
                            checked={active}
                            disabled={locked || saveMutation.isPending}
                            onChange={() => toggle(module.code, action.code)}
                            aria-label={`${module.label} ${action.label}`}
                            className={exception ? 'accent-[#854f0b]' : 'accent-[#003170]'}
                          />
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {saveMutation.error ? <p className="text-xs text-danger">{saveMutation.error.message}</p> : null}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={onClose}>Fermer</Button>
            {locked ? null : (
              <Button variant="primary" onClick={save} disabled={saveMutation.isPending}>
                {saveMutation.isPending ? 'Enregistrement…' : 'Enregistrer les exceptions'}
              </Button>
            )}
          </div>
        </div>
      )}
    </Modal>
  )
}
