import { useNavigate, useSearchParams } from 'react-router-dom'
import { resolveReturnTo } from '@/lib/detailNavigation'

export default function ImplantationReturnLink() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const target = resolveReturnTo(params, '')
  if (!target) return null
  return (
    <button
      type="button"
      className="shrink-0 text-[12px] font-semibold text-white underline"
      onClick={() => navigate(target)}
    >
      Retour
    </button>
  )
}
