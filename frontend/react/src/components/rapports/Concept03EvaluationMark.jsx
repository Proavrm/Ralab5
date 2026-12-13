import { concept03Evaluation } from '@/lib/concept03Document'

export default function Concept03EvaluationMark({ state }) {
  const mark = concept03Evaluation(state)
  return <span className={mark.className ? `portance-evaluation ${mark.className}` : 'portance-evaluation'}>{mark.label}</span>
}
