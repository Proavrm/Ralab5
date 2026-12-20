import { useEffect, useMemo, useState } from 'react'
import FtpPicker from '@/components/ftp/FtpPicker'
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

function clearedAssociation() {
  return {
    ftp_lien: null,
    ftp_caracteristiques: [],
    ftp_identifiant: '',
    ftp_version: '',
    ftp_designation: '',
  }
}

export default function FtpSheetSelect({ profile = 'pl', values, readOnly = false, onApply }) {
  const cascadeProfile = profile === 'pmt' ? 'pmt' : 'portance'
  const fields = FTP_CASCADE_FIELDS[cascadeProfile]
  const [products, setProducts] = useState([])
  const [filters, setFilters] = useState(() => cascadeValuesFromSheet(cascadeProfile, values))
  const [catalogOpen, setCatalogOpen] = useState(false)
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
        const rows = Array.isArray(response?.produits) ? response.produits : (Array.isArray(response) ? response : [])
        setProducts(rows.map(ftpCascadeProduct).filter((item) => item?.id))
      })
      .catch(() => { if (!cancelled) setProducts([]) })
    return () => { cancelled = true }
  }, [])

  const options = useMemo(
    () => Object.fromEntries(fields.map((field) => [field.key, cascadeOptions(products, filters, field.key)])),
    [fields, products, filters],
  )

  async function applyProduct(productId, selection = null, chosenFilters = null) {
    const listed = products.find((item) => String(item.id) === String(productId)) || null
    const nextFilters = chosenFilters || {
      ...filters,
      ftp: String(productId),
      lieu: listed?.sites?.length === 1 ? listed.sites[0] : (filters.lieu || ''),
      designation: listed?.designation || filters.designation || '',
      formule: listed?.formulations?.length === 1 ? listed.formulations[0] : (filters.formule || ''),
      nature: listed?.nature || filters.nature || '',
    }
    setFilters(nextFilters)
    const patch = sheetPatchFromCascade(cascadeProfile, nextFilters, listed || { id: Number(productId) })
    try {
      const product = await ftpDocumentApi.product(productId)
      const snapshot = ftpTrialSnapshot(product, selection)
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

  async function choose(key, value) {
    const chosen = applyCascadeChoice(products, filters, key, value)
    setFilters(chosen.filters)
    if (!chosen.product) {
      const patch = sheetPatchFromCascade(cascadeProfile, chosen.filters, null)
      onApply?.({
        ...patch,
        ...(chosen.filters.ftp ? {} : clearedAssociation()),
        ftp_lien: chosen.filters.ftp ? values?.ftp_lien || null : null,
        ftp_caracteristiques: chosen.filters.ftp ? values?.ftp_caracteristiques || [] : [],
      })
      return
    }
    await applyProduct(chosen.product.id, null, chosen.filters)
  }

  function manual(key, value) {
    const known = (options[key] || []).some((item) => item.value === value)
    if (known) {
      void choose(key, value)
      return
    }
    const next = { ...filters, [key]: value, ftp: '' }
    setFilters(next)
    onApply?.({
      ...sheetPatchFromCascade(cascadeProfile, next, null),
      ...clearedAssociation(),
    })
  }

  async function chosenFromCatalog(result) {
    const selection = result?.selection?.[0]
    if (!selection?.product_id) return
    const listed = products.find((item) => String(item.id) === String(selection.product_id))
    const filled = applyCascadeChoice(products, {
      lieu: '',
      designation: '',
      formule: '',
      nature: '',
      ftp: String(selection.product_id),
    }, 'ftp', String(selection.product_id))
    await applyProduct(selection.product_id, selection, filled.filters.ftp ? filled.filters : {
      lieu: listed?.sites?.[0] || '',
      designation: listed?.designation || '',
      formule: listed?.formulations?.[0] || '',
      nature: listed?.nature || '',
      ftp: String(selection.product_id),
    })
  }

  return (
    <>
      {fields.map((field) => {
        const manualEntry = Boolean(field.manual && !linked)
        const current = filters[field.key] || ''
        const known = (options[field.key] || []).some((item) => item.value === current)
        return (
          <label key={field.key} className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">{field.label}</span>
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={manualEntry && current && !known ? '' : current}
              disabled={readOnly}
              onChange={(event) => { void choose(field.key, event.target.value) }}
            >
              <option value=""></option>
              {current && !known && field.key === 'ftp' ? (
                <option value={current}>{values?.ftp_lien?.identifiant || current}</option>
              ) : null}
              {(options[field.key] || []).map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
            {manualEntry ? (
              <input
                className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
                value={current}
                disabled={readOnly}
                onChange={(event) => manual(field.key, event.target.value)}
              />
            ) : null}
          </label>
        )
      })}
      <div className="md:col-span-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="rounded-lg border border-border px-3 py-1.5 text-sm font-semibold text-nge disabled:opacity-40"
          disabled={readOnly}
          onClick={() => setCatalogOpen(true)}
        >
          Choisir dans le catalogue FTP
        </button>
        {linked ? (
          <button
            type="button"
            className="rounded-lg border border-border px-3 py-1.5 text-sm disabled:opacity-40"
            disabled={readOnly}
            onClick={() => {
              setFilters(cascadeValuesFromSheet(cascadeProfile, { ...values, ftp_lien: null }))
              onApply?.(clearedAssociation())
            }}
          >
            Retirer la FTP
          </button>
        ) : null}
      </div>
      <FtpPicker
        open={catalogOpen}
        mode="single"
        context={{ label: 'Feuille d’essai' }}
        onClose={() => setCatalogOpen(false)}
        onSelect={chosenFromCatalog}
      />
    </>
  )
}
