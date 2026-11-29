import { useQuery } from '@tanstack/react-query'
import { useAuth } from '@/hooks/useAuth'
import { authApi } from '@/services/api'
import { moduleAllowed } from '@/lib/moduleAccess'

export function useFtpAccess() {
  const { user } = useAuth()
  const query = useQuery({
    queryKey: ['my-authorizations', user?.email],
    queryFn: () => authApi.authorizations(),
    enabled: !!user?.email,
  })
  const allowed = (action) => moduleAllowed(query.data, 'referentiel_ftp', action) === true
  return {
    ready: query.isSuccess,
    canView: allowed('view'),
    canCreate: allowed('create'),
    canUpdate: allowed('update'),
    canValidate: allowed('validate'),
  }
}
