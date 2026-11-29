import { useNavigate } from 'react-router-dom'

const SPACES = [
  { id: 'register', label: 'Registres' },
  { id: 'analysis', label: 'Analyse & Indicateurs' },
  { id: 'rex', label: 'REX & Capitalisation' },
  { id: 'planning', label: 'Réunions' },
]

export default function QsseSpaceNav({
  current = 'register',
  registerHref = '/qualite/qsse',
  analysisHref = '/qualite/qsse/analyse',
  rexHref = '/qualite/qsse/rex',
}) {
  const navigate = useNavigate()

  const open = (spaceId) => {
    if (spaceId === 'register') navigate(registerHref)
    if (spaceId === 'analysis') navigate(analysisHref)
    if (spaceId === 'planning') navigate('/qualite/qsse/planning')
    if (spaceId === 'rex') navigate(rexHref)
  }

  return (
    <nav className="qsse-spaces" aria-label="Espaces QSSE">
      {SPACES.map((space) => (
        <button
          key={space.id}
          type="button"
          className={current === space.id ? 'active' : ''}
          aria-current={current === space.id ? 'page' : undefined}
          onClick={() => open(space.id)}
        >
          {space.label}
        </button>
      ))}
    </nav>
  )
}
