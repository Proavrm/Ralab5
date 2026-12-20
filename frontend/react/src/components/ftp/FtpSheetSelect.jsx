import { useEffect, useMemo, useState } from 'react'
import { ftpDocumentApi } from '@/services/api'
import { applyFtpTrial, ftpTrialSnapshot } from '@/lib/ftp/trialLink'
import {
  FTP_CASCADE_FIELDS,
  applyCascadeChoice,
  cascadeOptions,
  cascadeValuesFromSheet,
  ftpCascadeProduct,
  sheetPatchFromCascade,
} from '@/lib/ftp/sheetCascade'

export default function FtpSheetSelect({ profile = 'pl', values, readOnly = false, onApply }) {
  const cascadeProfile = profile === 'pmt' ? 'pmt' : 'portance'
  const fields = FTP_CASCADE_FIELDS[cascadeProfile]
  const [products, setProducts] = useState([])
  const [filters, setFilters] = useState(() => cascadeValuesFromSheet(cascadeProfile, values))
  const linked = Boolean(values?.ftp_lien?.produit_id || values?.ftp_lien?.identifiant)

  useEffect(() => {
    setFilters(cascadeValuesFromSheet(cascadeProfile, values))
  }, [
    cascadeProfile,
    values?.lieu_fabrication,
    values?.lieu_production,
    values?.designation_enrobe,
    values?.produit_controle,
    values?.numero_formule,
    values?.nature_materiau,
    values?.ftp_lien?.produit_id,
  ])

  useEffect(() => {
    let cancelled = false
    ftpDocumentApi.products()
      .then((response) => {
        if (cancelled) return
        setProducts((response?.produits || []).map(ftpCascadeProduct).filter((item) => item?.id))
      })
      .catch(() => { if (!cancelled) setProducts([]) })
    return () => { cancelled = true }
  }, [])

  const options = useMemo(
    () => Object.fromEntries(fields.map((field) => [field.key, cascadeOptions(products, filters, field.key)])),
    [fields, products, filters],
  )

  async function choose(key, value) {
    const chosen = applyCascadeChoice(products, filters, key, value)
    setFilters(chosen.filters)
    const patch = sheetPatchFromCascade(cascadeProfile, chosen.filters, chosen.product)
    if (!chosen.product) {
      onApply?.({
        ...patch,
        ftp_lien: chosen.filters.ftp ? values?.ftp_lien || null : null,
        ftp_caracteristiques: chosen.filters.ftp ? values?.ftp_caracteristiques || [] : [],
      })
      return
    }
    try {
      const product = await ftpDocumentApi.product(chosen.product.id)
      const snapshot = ftpTrialSnapshot(product)
      if (!snapshot) {
        onApply?.(patch)
        return
      }
      const applied = applyFtpTrial(profile === 'pmt' ? 'pmt' : profile, {}, snapshot)
      onApply?.({
        ...applied,
        ...patch,
        ftp_lien: applied.ftp_lien,
        ftp_caracteristiques: applied.ftp_caracteristiques,
      })
    } catch {
      onApply?.(patch)
    }
  }

  function manual(key, value) {
    const known = (options[key] || []).some((item) => item.value === value)
    if (known) {
      void choose(key, value)
      return
    }
    const next = { ...filters, [key]: value }
    setFilters(next)
    onApply?.(sheetPatchFromCascade(cascadeProfile, next, null))
  }

  return fields.map((field) => {
    const manualEntry = field.manual && !linked
    return (
      <label key={field.key} className="flex flex-col gap-1">
        <span className="text-[12px] text-text-muted">{field.label}</span>
        {manualEntry ? (
          <>
            <input
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={filters[field.key] || ''}
              disabled={readOnly}
              onChange={(event) => manual(field.key, event.target.value)}
              list={`ftp-${profile}-${field.key}`}
            />
            <datalist id={`ftp-${profile}-${field.key}`}>
              {(options[field.key] || []).map((item) => <option key={item.value} value={item.value} />)}
            </datalist>
          </>
        ) : (
          <select
            className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
            value={filters[field.key] || ''}
            disabled={readOnly}
            onChange={(event) => { void choose(field.key, event.target.value) }}
          >
            <option value=""></option>
            {filters[field.key] && !(options[field.key] || []).some((item) => item.value === filters[field.key]) ? (
              <option value={filters[field.key]}>
                {field.key === 'ftp' ? (values?.ftp_lien?.identifiant || filters[field.key]) : filters[field.key]}
              </option>
            ) : null}
            {(options[field.key] || []).map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </select>
        )}
      </label>
    )
  })
}
