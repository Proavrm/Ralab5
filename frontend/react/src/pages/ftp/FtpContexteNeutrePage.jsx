import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import FtpPicker from '@/components/ftp/FtpPicker'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'

export default function FtpContexteNeutrePage() {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [chantier, setChantier] = useState('Chantier illustratif du Val')
  const [couche, setCouche] = useState('Couche 1')
  const [moduleSaisi, setModuleSaisi] = useState('9500')
  const [selection, setSelection] = useState(null)

  return (
    <FichePageShell>
      <FicheTopbar
        eyebrow="Contexte neutre"
        title="Sélecteur de fiche technique"
        backLabel="Référentiel FTP"
        onBack={() => navigate('/ftp')}
      >
        <Button size="sm" variant="primary" onClick={() => setOpen(true)}>Ouvrir le sélecteur</Button>
      </FicheTopbar>
      <FicheMain>
        <p className="text-xs text-text-muted">Cette page n’appartient à aucun métier. Elle sert à vérifier que la saisie reste en place pendant le sélecteur.</p>
        <SectionCard title="Saisie conservée">
          <div className="grid gap-3 md:grid-cols-3">
            <label className="flex flex-col gap-1 text-xs text-text-muted">
              Chantier
              <Input value={chantier} onChange={(event) => setChantier(event.target.value)} aria-label="Chantier" />
            </label>
            <label className="flex flex-col gap-1 text-xs text-text-muted">
              Couche
              <Input value={couche} onChange={(event) => setCouche(event.target.value)} aria-label="Couche" />
            </label>
            <label className="flex flex-col gap-1 text-xs text-text-muted">
              Module saisi
              <Input value={moduleSaisi} onChange={(event) => setModuleSaisi(event.target.value)} aria-label="Module saisi" />
            </label>
          </div>
        </SectionCard>
        <SectionCard title="Retour du sélecteur">
          {selection ? (
            <div className="text-sm">
              <p>{selection.identifiant ? `${selection.identifiant} · ` : ''}{selection.designation} · produit {selection.product_id} · version {selection.technical_version_id} · formulation {selection.formulation_id || 'aucune'} · document {selection.document_revision_id || 'aucun'} · {selection.status}</p>
              <p className="text-text-muted">Valeurs capturées à la sélection : {(selection.captured_values || []).map((item) => `${item.parameterCode || item.label || 'valeur'} ${item.value ?? 'absent'} ${item.unit || item.normalizedUnit || ''}`).join(' · ') || 'aucune'}</p>
            </div>
          ) : (
            <p className="text-sm text-text-muted">Aucune fiche sélectionnée.</p>
          )}
        </SectionCard>
      </FicheMain>
      <FtpPicker
        open={open}
        mode="single"
        context={{ label: `${chantier} · ${couche}` }}
        onClose={() => setOpen(false)}
        onSelect={(result) => {
          setSelection(result.selection[0] || null)
          setOpen(false)
        }}
      />
    </FichePageShell>
  )
}
