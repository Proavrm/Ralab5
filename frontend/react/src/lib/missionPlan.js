/** Une ligne de plan par code de méthode. Le libellé ne crée pas une seconde ligne. */

export function missionPlanCode(value) {
  return String(value || '').trim().toUpperCase()
}

export function syncMissionPlanByMethodCode(planItems = [], feuilles = [], essais = []) {
  const byCode = new Map()

  ;(Array.isArray(planItems) ? planItems : []).forEach((item) => {
    const code = missionPlanCode(item?.code)
    if (!code || byCode.has(code)) return
    byCode.set(code, {
      code,
      label: String(item?.label || '').trim(),
      norme: String(item?.norme || '').trim(),
    })
  })

  const ensure = (code, label = '') => {
    const normalized = missionPlanCode(code)
    if (!normalized || byCode.has(normalized)) return
    byCode.set(normalized, {
      code: normalized,
      label: String(label || '').trim(),
      norme: '',
    })
  }

  ;(Array.isArray(feuilles) ? feuilles : []).forEach((feuille) => {
    ensure(feuille?.code_feuille || feuille?.code, feuille?.label || feuille?.designation || '')
  })
  ;(Array.isArray(essais) ? essais : []).forEach((essai) => {
    ensure(
      essai?.essai_code || essai?.code_essai || essai?.code,
      essai?.type_essai || essai?.designation || essai?.label || '',
    )
  })

  return [...byCode.values()]
}

export function countFichesByMethodCode(feuilles = [], essais = []) {
  const counts = {}
  const add = (code) => {
    const normalized = missionPlanCode(code)
    if (!normalized) return
    counts[normalized] = (counts[normalized] || 0) + 1
  }
  ;(Array.isArray(feuilles) ? feuilles : []).forEach((feuille) => add(feuille?.code_feuille || feuille?.code))
  ;(Array.isArray(essais) ? essais : []).forEach((essai) => add(essai?.essai_code || essai?.code_essai || essai?.code))
  return counts
}
