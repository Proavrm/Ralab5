import { Card, FG } from '@/components/essais/essaiFormUi'
import Input from '@/components/ui/Input'
import { PORTANCE_POINT_STATUTS } from '@/lib/portancePreparation'

function shown(value) {
  const text = value == null ? '' : String(value).trim()
  return text || '—'
}

function ReadField({ label, value }) {
  return (
    <div>
      <div className="text-[11px] font-medium text-text-muted">{label}</div>
      <div className="text-[13px] text-text">{shown(value)}</div>
    </div>
  )
}

export default function PortanceSheetFrame({
  method,
  computed,
  feuille = null,
  readOnly = false,
  norme = '',
  onField,
  onMode,
  children,
}) {
  const preparation = computed?.preparation || {}
  const zones = Array.isArray(preparation.zones) ? preparation.zones : []
  const plannedEquipment = computed?.equipement_prevu || preparation.equipement_prevu
  const criteria = preparation.criteres || {}
  const criterionText = [
    criteria.objectif_ev2 ? `EV2 ${criteria.objectif_ev2}` : '',
    criteria.objectif_module_dyn ? `Dynaplaque ${criteria.objectif_module_dyn}` : '',
    criteria.objectif_kw ? `Kw ${criteria.objectif_kw}` : '',
    criteria.reference || criteria.rapport_ev2_ev1_max || '',
  ].filter(Boolean).join(' · ')

  return (
    <div className="flex flex-col gap-4">
      <Card title="Identification">
        <p className="text-[13px] text-text">
          {method.label}. Norme {norme || method.norme}. Grandeur {method.grandeurLabel} ({method.unit}).
        </p>
        <p className="mt-1 text-[12px] text-text-muted">
          Feuille {shown(feuille?.reference)}. Compétence {method.competenceCode}. Les informations grisées viennent de la préparation et ne sont pas ressaisies.
        </p>
      </Card>

      <section className="rounded-[10px] border border-dashed border-border bg-bg px-4 py-3">
        <h2 className="mb-3 text-[11px] font-bold uppercase tracking-wide text-text-muted">Préparation reprise</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <ReadField label="Affaire" value={preparation.affaire_reference} />
          <ReadField label="Demande" value={preparation.demande_reference || feuille?.demande_reference} />
          <ReadField label="Campagne" value={preparation.campagne_reference || feuille?.campagne_reference || preparation.campagne_designation || feuille?.campagne_label} />
          <ReadField label="Intervention" value={preparation.intervention_reference || feuille?.intervention_reference} />
          <ReadField label="Chantier" value={preparation.chantier} />
          <ReadField label="Ouvrage prévu" value={zones.map((zone) => zone.partie_ouvrage).filter(Boolean).join(', ')} />
          <ReadField label="Technicien prévu" value={computed?.technicien_prevu || preparation.technicien_prevu} />
          <ReadField label="Équipement prévu" value={plannedEquipment?.materiel || plannedEquipment?.exterieur} />
          <ReadField label="Prescriptions" value={criterionText || preparation.campagne_criteres_texte || computed?.source_criteres} />
        </div>
        <div className="mt-3 text-[12px] text-text-muted">
          {zones.length ? zones.map((zone) => (
            <div key={zone.id}>
              Zone {zone.identification || zone.id}
              {zone.objectif ? ` · objectif ${zone.objectif}` : ' · sans objectif'}
              {zone.plan_reference ? ` · plan ${zone.plan_reference}` : ''}
              {` · ${(zone.points || []).length} point(s) prévisionnel(s)`}
            </div>
          )) : 'Aucune zone transmise.'}
        </div>
      </section>

      <Card title="Conditions réelles de réalisation">
        <p className="mb-3 text-[12px] text-text-muted">
          Ces champs décrivent la réalisation. Aucun n’est obligatoire tant que sa nécessité technique n’est pas établie.
        </p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <FG label="Heure">
            <Input type="time" value={computed?.heure_essai || ''} disabled={readOnly} onChange={(event) => onField?.('heure_essai', event.target.value)} />
          </FG>
          <FG label="Conditions météorologiques">
            <Input value={computed?.conditions_meteo || ''} disabled={readOnly} onChange={(event) => onField?.('conditions_meteo', event.target.value)} />
          </FG>
          <FG label="État du support">
            <Input value={computed?.etat_support || ''} disabled={readOnly} onChange={(event) => onField?.('etat_support', event.target.value)} />
          </FG>
        </div>
        <div className="mt-3 max-w-xl">
          <FG label="Mode d'acquisition">
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm"
              value={computed?.mode_acquisition || 'resultats_mesures'}
              disabled={readOnly}
              onChange={(event) => onMode?.(event.target.value)}
            >
              <option value="resultats_mesures">Résultats mesurés</option>
              <option value="mesures_brutes">Mesures brutes</option>
            </select>
          </FG>
        </div>
        {computed?.avertissement_mode ? (
          <p className="mt-3 rounded-lg border border-[#e7c98a] bg-[#fff8e6] px-3 py-2 text-[12px] text-[#6b4e16]">
            {computed.avertissement_mode}
          </p>
        ) : null}
        <p className="mt-2 text-[11px] text-text-muted">
          États de point : {PORTANCE_POINT_STATUTS.map((item) => item.label).join(', ')}.
        </p>
      </Card>
      {children}
    </div>
  )
}
