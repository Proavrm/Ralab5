import { useEffect, useMemo, useState } from 'react'
import FtpPicker from '@/components/ftp/FtpPicker'
import { ftpDocumentApi } from '@/services/api'
import { applyFtpTrial, ftpTrialSnapshot } from '@/lib/ftp/trialLink'
import {
  FTP_CASCADE_FIELDS,
  applyCascadeChoice,
  cascadeOptions,
  cascadeValuesFromSheet,
  catalogContextForMethodology,
  clearedFtpSelection,
  ftpCascadeProduct,
  productAllowedForMethodology,
  productsForMethodology,
  resolveCascadeLieu,
  sheetPatchFromCascade,
} from '@/lib/ftp/sheetCascade'

export default function FtpSheetSelect({ profile = 'pl', values, readOnly = false, onApply }) {
  const cascadeProfile = profile === 'pmt' ? 'pmt' : 'portance'
  const fields = FTP_CASCADE_FIELDS[cascadeProfile]
  const [products, setProducts] = useState([])
  const [filters, setFilters] = useState(() => cascadeValuesFromSheet(cascadeProfile, values))
  const [catalogOpen, setCatalogOpen] = useState(false)
  const linked = Boolean(values?.ftp_lien?.produit_id || values?.ftp_lien?.identifiant)
  const catalogContext = catalogContextForMethodology(cascadeProfile)

  useEffect(() => {
    const next = cascadeValuesFromSheet(cascadeProfile, values)
    setFilters({ ...next, lieu: resolveCascadeLieu(products, next.lieu) })
  }, [
    cascadeProfile,
    products,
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
        setProducts(productsForMethodology(rows.map(ftpCascadeProduct).filter((item) => item?.id), cascadeProfile))
      })
      .catch(() => { if (!cancelled) setProducts([]) })
    return () => { cancelled = true }
  }, [cascadeProfile])

  const options = useMemo(
    () => Object.fromEntries(fields.map((field) => [field.key, cascadeOptions(products, filters, field.key)])),
    [fields, products, filters],
  )

  async function applyProduct(productId, selection = null, chosenFilters = null) {
    const listed = products.find((item) => String(item.id) === String(productId)) || null
    if (!listed) return
    const nextFilters = chosenFilters || {
      ...filters,
      ftp: String(productId),
      lieu: listed?.sites?.length === 1 ? listed.sites[0] : (filters.lieu || ''),
      designation: listed?.designation || filters.designation || '',
      formule: listed?.formulations?.length === 1 ? listed.formulations[0] : (filters.formule || ''),
      nature: listed?.nature || filters.nature || '',
    }
    setFilters(nextFilters)
    const patch = sheetPatchFromCascade(cascadeProfile, nextFilters, listed)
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
        ftp_lien: chosen.filters.ftp ? values?.ftp_lien || null : null,
        ftp_caracteristiques: chosen.filters.ftp ? values?.ftp_caracteristiques || [] : [],
        ...(chosen.filters.ftp ? {} : { ftp_identifiant: '', ftp_version: '', ftp_designation: '' }),
      })
      return
    }
    await applyProduct(chosen.product.id, null, chosen.filters)
  }

  async function chosenFromCatalog(result) {
    const selection = result?.selection?.[0]
    if (!selection?.product_id) return
    const listed = products.find((item) => String(item.id) === String(selection.product_id))
    if (!listed || !productAllowedForMethodology(listed, cascadeProfile)) return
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

  function removeFtp() {
    setFilters(cascadeProfile === 'pmt'
      ? { lieu: '', designation: '', formule: '', ftp: '' }
      : { lieu: '', nature: '', ftp: '' })
    onApply?.(clearedFtpSelection(cascadeProfile))
  }

  return (
    <>
      {fields.map((field) => {
        const current = filters[field.key] || ''
        const known = (options[field.key] || []).some((item) => item.value === current)
        return (
          <label key={field.key} className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">{field.label}</span>
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={current}
              disabled={readOnly}
              onChange={(event) => { void choose(field.key, event.target.value) }}
            >
              <option value=""></option>
              {current && !known ? (
                <option value={current}>{field.key === 'ftp' ? (values?.ftp_lien?.identifiant || current) : current}</option>
              ) : null}
              {(options[field.key] || []).map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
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
            onClick={removeFtp}
          >
            Retirer la FTP
          </button>
        ) : null}
      </div>
      <FtpPicker
        open={catalogOpen}
        mode="single"
        context={catalogContext}
        onClose={() => setCatalogOpen(false)}
        onSelect={chosenFromCatalog}
      />
    </>
  )
}
