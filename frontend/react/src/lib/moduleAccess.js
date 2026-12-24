/** Accès écran selon la même table que les autorisations par poste. */

const MODULE_PREFIXES = [
  ['/rapports/validation', 'admin'],
  ['/mockups', 'admin'],
  ['/admin', 'admin'],
  ['/tools', 'admin'],
  ['/contacts', 'admin'],
  ['/qualite', 'qualite'],
  ['/ftp', 'referentiel_ftp'],
  ['/avis-technique', 'g3_calculs'],
  ['/calculs', 'g3_calculs'],
  ['/g3', 'g3_calculs'],
  ['/affaires-nge', 'referentiels'],
  ['/etudes', 'referentiels'],
  ['/dst', 'referentiels'],
  ['/preparations', 'affaires_rst'],
  ['/campagnes', 'affaires_rst'],
  ['/passations', 'affaires_rst'],
  ['/demandes', 'affaires_rst'],
  ['/affaires', 'affaires_rst'],
  ['/planning', 'pilotage'],
  ['/dashboard', 'pilotage'],
  ['/instructions-preview', 'laboratoire'],
  ['/essais-workbench', 'laboratoire'],
  ['/feuilles-terrain', 'laboratoire'],
  ['/implantation', 'laboratoire'],
  ['/plans-implantation', 'laboratoire'],
  ['/nivellements', 'laboratoire'],
  ['/echantillons', 'laboratoire'],
  ['/prelevements', 'laboratoire'],
  ['/interventions', 'laboratoire'],
  ['/essais', 'laboratoire'],
  ['/essai', 'laboratoire'],
  ['/modeles', 'laboratoire'],
  ['/rapports', 'laboratoire'],
  ['/labo', 'laboratoire'],
]

export function moduleForPath(pathname) {
  const path = String(pathname || '')
  const match = MODULE_PREFIXES.find(([prefix]) => path === prefix || path.startsWith(`${prefix}/`))
  return match ? match[1] : null
}

export function moduleAllowed(authorizations, moduleCode, actionCode = 'view') {
  if (!authorizations || !moduleCode) return null
  if (moduleCode === 'admin' && (authorizations.superadmin || authorizations.full_control) && actionCode === 'view') {
    return true
  }
  return (authorizations.cells || []).some((cell) => (
    cell.module_code === moduleCode && cell.action_code === actionCode && cell.allowed
  ))
}
