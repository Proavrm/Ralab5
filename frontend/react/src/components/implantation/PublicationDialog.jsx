import { useEffect, useState } from 'react'

export default function PublicationDialog({
  open,
  mode = 'publish',
  assemblageName = '',
  numero,
  initialName = '',
  initialDescription = '',
  error = '',
  busy = false,
  origine = false,
  divergences = [],
  onCancel,
  onConfirm,
}) {
  const [name, setName] = useState(initialName)
  const [description, setDescription] = useState(initialDescription)
  const publishing = mode === 'publish'

  useEffect(() => {
    if (!open) return
    setName(initialName || '')
    setDescription(initialDescription || '')
  }, [open, initialName, initialDescription, numero, mode])

  if (!open) return null
  const trimmed = name.trim()

  function submit(event) {
    event.preventDefault()
    const decision = event.nativeEvent?.submitter?.value || (origine ? 'valider_origine' : '')
    if (publishing && !trimmed) return
    onConfirm?.({ nom: trimmed, description: description.trim(), decision })
  }

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/40 p-4">
      <form className="w-full max-w-lg rounded-xl border border-border bg-surface shadow-xl" onSubmit={submit}>
        <div className="border-b border-border px-4 py-3">
          <h3 className="text-sm font-semibold text-text">{publishing ? 'Publier la révision' : 'Nom de la publication'}</h3>
        </div>
        <div className="flex flex-col gap-3 px-4 py-3 text-[13px] text-[#172033]">
          <p>
            <span className="text-text-muted">Assemblage · </span>
            {assemblageName || 'Sans nom'}
          </p>
          <p>
            <span className="text-text-muted">Révision · </span>
            {numero ? `n° ${numero}` : '—'}
          </p>
          <label className="flex flex-col gap-1">
            Nom de la publication
            <input
              className="rounded border border-border bg-white px-2 py-1"
              value={name}
              maxLength={160}
              autoFocus
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            Description ou observations
            <textarea
              className="min-h-20 rounded border border-border bg-white px-2 py-1"
              value={description}
              maxLength={2000}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
          {publishing && origine ? (
            <p className="text-[12px] text-text-muted">Ce premier document définit l’origine du référentiel. Aucun calage par points n’est demandé.</p>
          ) : null}
          {publishing && divergences.length ? (
            <p className="text-[12px] text-text-muted">Le brouillon s’écarte de la transformation de référence. Reprenez la transformation connue ou validez le recalage. Les publications déjà figées restent inchangées.</p>
          ) : null}
          <p className="text-[12px] text-text-muted">
            {publishing
              ? 'Le nom est obligatoire. Il est indépendant du nom de l’assemblage.'
              : `Sans nom, l’affichage reste « Publiée n° ${numero || 'X'} ». Cette modification ne crée pas de révision.`}
          </p>
          {error ? <p className="font-semibold text-red-800">{error}</p> : null}
        </div>
        <div className="flex justify-end gap-2 border-t border-border px-4 py-3">
          <button type="button" className="rounded border border-border px-3 py-1 text-[13px]" onClick={onCancel}>Annuler</button>
          {publishing && divergences.length ? (
            <>
              <button type="submit" value="reprendre" className="rounded border border-border px-3 py-1 text-[13px] disabled:opacity-50" disabled={busy || !trimmed}>Reprendre la transformation connue</button>
              <button type="submit" value="valider_recalage" className="rounded bg-[#172033] px-3 py-1 text-[13px] text-white disabled:opacity-50" disabled={busy || !trimmed}>Valider le recalage</button>
            </>
          ) : (
            <button type="submit" value={origine ? 'valider_origine' : ''} className="rounded bg-[#172033] px-3 py-1 text-[13px] text-white disabled:opacity-50" disabled={busy || (publishing && !trimmed)}>
              {publishing ? (origine ? 'Valider l’origine et publier' : 'Publier') : 'Enregistrer'}
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
