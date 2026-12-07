import SignaturePinForm from '@/components/admin/SignaturePinForm'

function sessionEmail() {
  try {
    return String(JSON.parse(window.localStorage.getItem('ralab_user') || 'null')?.email || '')
  } catch {
    return ''
  }
}

export default function CompteSignaturePage() {
  const email = sessionEmail()
  return (
    <div className="mx-auto max-w-xl px-6 py-8">
      <h1 className="text-lg font-semibold text-text">Code PIN personnel</h1>
      <p className="mt-2 text-sm text-text-muted">
        Le visa graphique reste dans la fiche utilisateur. Ici, seul le titulaire crée ou modifie son PIN. Le code n’est jamais réaffiché.
      </p>
      <SignaturePinForm email={email} />
    </div>
  )
}
