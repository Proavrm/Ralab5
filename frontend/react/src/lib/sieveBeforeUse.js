/** Contrôle visuel lié à une utilisation, jamais à une échéance du parc. */

export function applyBeforeUseCheck(snapshots, equipmentId, { result, observation = '', actor = null, trialId = null, checkedAt }) {
  return (Array.isArray(snapshots) ? snapshots : []).map((item) => {
    if (Number(item.equipment_id) !== Number(equipmentId)) return item
    const requirement = (item.required_before_use_checks || [])[0] || {}
    const numericTrial = Number(trialId)
    return {
      ...item,
      before_use_check: {
        equipment_id: item.equipment_id,
        plan_id: requirement.plan_id ?? null,
        reference_rule_id: requirement.reference_rule_id ?? null,
        checked_at: checkedAt,
        checked_by: {
          email: actor?.email || '',
          display_name: actor?.display_name || '',
        },
        result,
        observation: String(observation || ''),
        trial_id: Number.isInteger(numericTrial) && numericTrial > 0 ? numericTrial : null,
      },
    }
  })
}

export function sieveFinalizationBlock(resultats) {
  const tamis = resultats?.equipment_snapshots?.tamis
  if (!Array.isArray(tamis)) return ''
  for (const item of tamis) {
    if (!(item.required_before_use_checks || []).length) continue
    const check = item.before_use_check
    const code = item.code || 'Tamis'
    if (!check?.result) return `${code} : contrôle visuel avant utilisation à effectuer`
    if (check.result === 'Non conforme' && !String(check.observation || '').trim()) {
      return `${code} : observation obligatoire pour un contrôle visuel non conforme`
    }
    if (check.result === 'Non conforme') {
      return `${code} : non utilisable pour cet essai — contrôle visuel non conforme`
    }
  }
  return ''
}
