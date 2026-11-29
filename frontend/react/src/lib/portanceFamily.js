import { num, rnd } from '@/components/essais/essaiFormUi'

/** Famille fonctionnelle. Trois essais indépendants, sans conversion entre grandeurs. */
export const PORTANCE_FAMILY = 'Portance et déformabilité des plates-formes'

/** Statistiques descriptives seulement. Aucune formule physique de module. */
export const PORTANCE_CALCUL_VERSION = 'portance-descriptif-1'

export const PORTANCE_METHODS = {
  PL: {
    code: 'PL',
    norme: 'NF P 94-117-1',
    label: 'Plaque statique',
    typeEssai: 'Essai à la plaque statique',
    grandeur: 'ev2',
    grandeurLabel: 'EV2',
    unit: 'MPa',
    complements: ['EV1', 'EV2/EV1'],
    feuille: '/modeles/pl',
    rapport: '/rapports/pl/view',
    equipmentRole: 'plaque_statique',
    competenceCode: 'PL',
  },
  PLD: {
    code: 'PLD',
    norme: 'NF P 94-117-2',
    label: 'Dynaplaque',
    typeEssai: 'Essai à la Dynaplaque',
    grandeur: 'module_dynaplaque',
    grandeurLabel: 'Module Dynaplaque',
    unit: 'MPa',
    complements: [],
    feuille: '/modeles/pld',
    rapport: '/rapports/pld/view',
    equipmentRole: 'plaque_dynamique',
    competenceCode: 'PLD',
  },
  WES: {
    code: 'WES',
    norme: 'NF P 94-117-3',
    label: 'Westergaard',
    typeEssai: 'Essai Westergaard',
    grandeur: 'kw',
    grandeurLabel: 'Kw',
    unit: 'MPa/m',
    complements: [],
    feuille: '/modeles/wes',
    rapport: '/rapports/wes/view',
    equipmentRole: 'westergaard',
    competenceCode: 'WES',
  },
}

export function descriptiveSummary(values, digits = 1) {
  if (!values.length) return { mean: null, min: null, max: null }
  const total = values.reduce((sum, value) => sum + value, 0)
  return {
    mean: rnd(total / values.length, digits),
    min: rnd(Math.min(...values), digits),
    max: rnd(Math.max(...values), digits),
  }
}

export function conformityPercent(values, minimum) {
  const threshold = num(minimum)
  if (threshold == null || !values.length) return null
  const ok = values.filter((value) => value >= threshold).length
  return rnd((ok / values.length) * 100, 0)
}
