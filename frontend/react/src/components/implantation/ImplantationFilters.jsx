export default function ImplantationFilters({ filters, choices, onChange }) {
  return (
    <div className="grid grid-cols-2 gap-1 border-b border-border px-2 py-2">
      <FilterSelect label="Assemblage" value={filters.assemblage} options={choices.assemblages} onChange={(value) => onChange('assemblage', value)} />
      <FilterSelect label="Révision" value={filters.revision} options={choices.revisions} onChange={(value) => onChange('revision', value)} />
      <FilterSelect label="Campagne" value={filters.campagne} options={choices.campagnes} onChange={(value) => onChange('campagne', value)} />
      <FilterSelect label="Intervention" value={filters.intervention} options={choices.interventions} onChange={(value) => onChange('intervention', value)} />
      <FilterSelect label="Feuille" value={filters.feuille} options={choices.feuilles} onChange={(value) => onChange('feuille', value)} />
      <FilterSelect label="Méthodologie" value={filters.methodologie} options={choices.methodologies} onChange={(value) => onChange('methodologie', value)} />
      <FilterSelect
        label="État"
        value={filters.etat}
        options={[{ value: 'previsionnel', label: 'Prévisionnel' }, { value: 'realise', label: 'Réalisé' }]}
        onChange={(value) => onChange('etat', value)}
      />
      <label className="flex items-center gap-1 px-1 text-[11px] text-[#172033]">
        <input type="checkbox" checked={filters.sansAssociation} onChange={(event) => onChange('sansAssociation', event.target.checked)} />
        Sans association
      </label>
      <label className="col-span-2 flex items-center gap-1 px-1 text-[11px] text-[#172033]">
        <input type="checkbox" checked={filters.sansRevision} onChange={(event) => onChange('sansRevision', event.target.checked)} />
        Sans révision
      </label>
    </div>
  )
}

function FilterSelect({ label, value, options, onChange }) {
  return (
    <label className="min-w-0 text-[11px] text-text-muted">
      {label}
      <select
        aria-label={label}
        className="mt-0.5 w-full rounded border border-border bg-white px-1 py-1 text-[12px] text-[#172033]"
        value={value || ''}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">Tous</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>{option.label}</option>
        ))}
      </select>
    </label>
  )
}
