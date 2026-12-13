import { PORTANCE_POINT_STATUTS } from '@/lib/portancePreparation'

export default function PortancePointMeta({ row, zones = [], readOnly = false, onChange, showZone = true, showStatut = true }) {
  return (
    <>
      {showZone ? <td className="px-1 py-1.5">
        <select
          className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]"
          value={row.zone_id || ''}
          disabled={readOnly || !zones.length}
          onChange={(event) => {
            const zone = zones.find((item) => item.id === event.target.value)
            onChange?.({
              zone_id: event.target.value,
              localisation: row.localisation || zone?.identification || '',
              zone_objectif: zone?.objectif || '',
              zone_critere_reference: zone?.critere_reference || '',
            })
          }}
        >
          <option value="">{zones.length ? 'Zone' : '—'}</option>
          {zones.map((zone) => (
            <option key={zone.id} value={zone.id}>{zone.identification || zone.id}</option>
          ))}
        </select>
      </td> : null}
      {showStatut ? <td className="px-1 py-1.5">
        <select
          className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]"
          value={row.statut_point || ''}
          disabled={readOnly}
          onChange={(event) => onChange?.({ statut_point: event.target.value })}
        >
          <option value="">—</option>
          {PORTANCE_POINT_STATUTS.map((item) => (
            <option key={item.id} value={item.id}>{item.label}</option>
          ))}
        </select>
      </td> : null}
    </>
  )
}

export function PortanceContextNote({ payload, validatedBy = '' }) {
  const preparation = payload?.preparation || {}
  const zones = Array.isArray(preparation.zones) ? preparation.zones : []
  const planned = payload?.equipement_prevu
  const sameEquipment = !planned?.equipment_code || planned.equipment_code === payload?.equipment_code
  return (
    <div className="rounded-lg border border-border bg-bg px-3 py-2 text-[12px] leading-5 text-text-muted">
      <div>Préparation conservée. Technicien prévu : {payload?.technicien_prevu || preparation.technicien_prevu || '—'}. Opérateur : {payload?.operateur || '—'}.</div>
      <div>Validation technique : {validatedBy || payload?.validateur_prevu || preparation.validateur_prevu || '—'}.</div>
      <div>
        Matériel prévu : {planned?.materiel || planned?.exterieur || '—'}.
        {sameEquipment ? '' : ' Le matériel de la feuille est différent du matériel prévu.'}
      </div>
      <div>{zones.length ? `${zones.length} zone(s) transmise(s).` : 'Aucune zone transmise.'} {payload?.source_criteres ? `Référence : ${payload.source_criteres}.` : 'Pas de seuil contractuel : le taux de conformité reste vide.'}</div>
    </div>
  )
}
