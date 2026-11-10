import { moduleAllowed } from '@/lib/moduleAccess'
import { hasAllPermissions, hasAnyPermission, hasRole } from '@/lib/permissions'
import { getRegionalRstShortLabel, isRegionalRstUser } from '@/lib/userOrgScope'
import { isLabSectionChief } from '@/lib/userHome'

export const DASHBOARD_WIDGETS = [
  {
    id: 'overview-metrics',
    title: 'Indicateurs globaux',
    description: 'Vue synthetique sur les volumes, urgences et alertes du moment.',
    permissionsAny: ['view_dashboard'],
  },
  {
    id: 'module-shortcuts',
    title: 'Acces rapides',
    description: 'Acces contextuels vers les modules prioritaires du moment.',
    permissionsAny: ['view_dashboard'],
  },
  {
    id: 'planning-focus',
    title: 'Pilotage et planning',
    description: 'Demandes a cadrer, arbitrages et echeances a tenir a court terme.',
    permissionsAny: ['view_demandes', 'view_planning'],
  },
  {
    id: 'quality-compliance',
    title: 'Qualite et conformite',
    description: 'NC, metrologie, documents, equipements et relais qualite a connecter.',
    permissionsAny: ['view_dashboard'],
  },
  {
    id: 'lab-overview',
    title: 'Laboratoire',
    description: 'Receptions, paillasse, clotures, resultats et relais labo a connecter.',
    permissionsAny: ['view_labo'],
  },
  {
    id: 'terrain-passations',
    title: 'Terrain et passations',
    description: 'Interventions, retards, passations, transmissions et relais terrain a connecter.',
    permissionsAny: ['view_labo'],
  },
  {
    id: 'planning-essais',
    title: 'Essais du planning',
    description: 'Essais planifiés du laboratoire. Chaque ligne ouvre la feuille pour saisir les valeurs.',
    modulesAll: ['pilotage', 'laboratoire'],
  },
]

const DEFAULT_WIDGETS_BY_POST = {
  operateur_laboratoire: ['planning-essais'],
  aide_operateur_laboratoire: ['planning-essais'],
  chef_section_laboratoire: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
    'lab-overview',
    'quality-compliance',
    'terrain-passations',
  ],
  chef_section_laboratoire_principal: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
    'lab-overview',
    'quality-compliance',
    'terrain-passations',
  ],
}

const DEFAULT_WIDGETS_BY_ROLE = {
  admin: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
    'quality-compliance',
    'lab-overview',
    'terrain-passations',
  ],
  labo: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
    'lab-overview',
    'terrain-passations',
  ],
  etudes: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
    'quality-compliance',
  ],
  consult: [
    'overview-metrics',
    'module-shortcuts',
    'planning-focus',
  ],
}

export function canUseDashboardWidget(user, widget, authorizations) {
  if (!widget) return false
  if (Array.isArray(widget.modulesAll) && widget.modulesAll.length > 0) {
    return widget.modulesAll.every((moduleCode) => moduleAllowed(authorizations, moduleCode) === true)
  }
  if (!hasRole(user, widget.roles)) return false
  if (!hasAnyPermission(user, widget.permissionsAny)) return false
  if (!hasAllPermissions(user, widget.permissionsAll)) return false
  return true
}

export function getAvailableDashboardWidgets(user, authorizations) {
  return DASHBOARD_WIDGETS.filter((widget) => canUseDashboardWidget(user, widget, authorizations))
}

export function getDefaultDashboardWidgetIds(user, authorizations) {
  const postCode = String(user?.employment_level_code || '').trim().toLowerCase()
  const roleCode = String(user?.role_code || user?.role || '').trim().toLowerCase()
  const fallbackIds = DASHBOARD_WIDGETS.map((widget) => widget.id)
  const rolePreset = DEFAULT_WIDGETS_BY_POST[postCode] || DEFAULT_WIDGETS_BY_ROLE[roleCode] || fallbackIds
  const availableIds = new Set(getAvailableDashboardWidgets(user, authorizations).map((widget) => widget.id))

  const filteredPreset = rolePreset.filter((widgetId) => availableIds.has(widgetId))
  if (filteredPreset.length > 0) return filteredPreset

  return fallbackIds.filter((widgetId) => availableIds.has(widgetId))
}

export function getDashboardPresetLabel(user) {
  if (isRegionalRstUser(user)) return getRegionalRstShortLabel()
  if (isLabSectionChief(user)) return 'Accueil laboratoire'

  const roleCode = String(user?.role_code || user?.role || '').trim().toLowerCase()

  return {
    admin: 'Preset pilotage',
    labo: 'Preset laboratoire',
    etudes: 'Preset etudes',
    consult: 'Preset consultation',
  }[roleCode] || 'Preset standard'
}