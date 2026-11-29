/** Catalogue unique des familles. Aucune n’ouvre un outil. */
export const IMPLANTATION_TOOLS = Object.freeze([
  {
    id: 'point',
    label: 'Implantation ponctuelle',
    summary: 'Sondages, carottages et essais ponctuels.',
    uses: ['Sondage', 'Carottage', 'Essai ponctuel'],
    availability: 'prevue',
  },
  {
    id: 'line',
    label: 'Implantation linéaire',
    summary: 'Axes et mesures longitudinales.',
    uses: ['Axe', 'Mesure longitudinale'],
    availability: 'non_developpee',
  },
  {
    id: 'profile',
    label: 'Implantation par profils',
    summary: 'PR, PK et déports transversaux.',
    uses: ['Profil en travers', 'Déport'],
    availability: 'non_developpee',
  },
  {
    id: 'surface',
    label: 'Implantation surfacique',
    summary: 'Zones et surfaces de contrôle.',
    uses: ['Zone', 'Surface'],
    availability: 'non_developpee',
  },
  {
    id: 'mesh',
    label: 'Implantation par maillage',
    summary: 'Points répartis sur une surface.',
    uses: ['Maillage', 'Répartition'],
    availability: 'non_developpee',
  },
  {
    id: 'structure',
    label: 'Implantation par élément d’ouvrage',
    summary: 'Ancrage sur un élément d’ouvrage.',
    uses: ['Ouvrage', 'Point d’ancrage'],
    availability: 'non_developpee',
  },
  {
    id: 'section',
    label: 'Implantation en coupe',
    summary: 'Lecture des positions sur une coupe.',
    uses: ['Coupe', 'Projection'],
    availability: 'non_developpee',
  },
  {
    id: 'free',
    label: 'Implantation libre',
    summary: 'Tracé libre, sans famille imposée.',
    uses: ['Tracé libre'],
    availability: 'non_developpee',
  },
])

export function toolAvailabilityLabel(availability) {
  if (availability === 'prevue') return 'Première intégration prévue'
  return 'À venir'
}
