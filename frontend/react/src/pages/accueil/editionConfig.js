/**
 * Configuration centralisée des éditions de la page d’accueil RaLab.
 * Les chemins d’images pointent vers public/assets/accueil/{edition}/…
 *
 * hero.webp (630×941) = recadrage gauche ~38 % des compositions approuvées.
 * Les compositions complètes (references/) ne sont PAS des surfaces interactives.
 * Les fond-alternatif sont fournis uniquement à titre de comparaison.
 */

import { resolveNewYearLabel } from '@/lib/seasonalEdition'

const ASSET = (edition, file) => `/assets/accueil/${edition}/${file}`

export const ACCUEIL_IDENTITY = {
  productName: 'RaLab',
  nge: {
    name: 'NGE',
    expansion: 'Nouvelles Générations d’Entrepreneurs',
  },
  dst: {
    name: 'NGE DST',
    expansion: 'Direction Scientifique et Technique',
    motto: 'Design Solutions Together',
  },
  creatorSignature: 'Imaginé, conçu et développé par Marco Pereira',
  teamsHeadline: 'Nos équipes. Notre force.',
  accessLabel: 'Accéder à RaLab',
  accessLoadingLabel: 'Connexion…',
}

/**
 * Tuiles carrousel « Nos ouvrages & expertises » (référence visuelle).
 * Assets manquants — à fournir sous public/assets/accueil/carousel/ ou par édition.
 */
export const ACCUEIL_CAROUSEL_ITEMS = [
  {
    id: 'infrastructures-routieres',
    title: 'Infrastructures routières',
    assetHint: 'carousel/infrastructures-routieres.webp',
  },
  {
    id: 'genie-civil',
    title: 'Génie civil',
    assetHint: 'carousel/genie-civil.webp',
  },
  {
    id: 'laboratoire-essais',
    title: 'Laboratoire & essais',
    assetHint: 'carousel/laboratoire-essais.webp',
  },
  {
    id: 'expertises-terrain',
    title: 'Expertises terrain',
    assetHint: 'carousel/expertises-terrain.webp',
  },
  {
    id: 'etudes-techniques',
    title: 'Études techniques',
    assetHint: 'carousel/etudes-techniques.webp',
  },
  {
    id: 'equipes-en-action',
    title: 'Équipes en action',
    assetHint: 'carousel/equipes-en-action.webp',
  },
]

/** Conservé pour compatibilité — préférer ACCUEIL_CAROUSEL_ITEMS. */
export const ACCUEIL_EXPERTISE_ITEMS = ACCUEIL_CAROUSEL_ITEMS.map((item) => ({
  id: item.id,
  title: item.title,
  text: item.title,
}))

function baseEdition(id, label) {
  return {
    id,
    label,
    assets: {
      /** Recadrage panneau gauche (630×941) — object-fit: cover, ne pas étirer full-page. */
      hero: ASSET(id, 'hero.webp'),
      /** Optionnels / futurs — pas fournis dans RaLab_Accueil_Assets.zip */
      interior: ASSET(id, 'interior.webp'),
      ouvrages: ASSET(id, 'ouvrages.webp'),
      equipes: ASSET(id, 'equipes.webp'),
    },
    /**
     * Effets CSS de secours. Quand hero.webp est chargé :
     * - fireplace CSS désactivé (cheminée déjà dans les pixels Noël / défaut)
     * - ne pas superposer un second logo sur les marquages NGE / RaLab déjà dans l’image
     */
    effects: {
      snow: false,
      fireplace: false,
      fireworks: false,
      goldLights: false,
    },
    seasonalMessage: null,
  }
}

export function getAccueilEditionConfig(editionId, now = new Date()) {
  const id = String(editionId || 'default')
  if (id === 'noel') {
    return {
      ...baseEdition('noel', 'Noël'),
      effects: {
        snow: true,
        /** Cheminée CSS uniquement si hero absent — l’asset Noël inclut déjà le foyer. */
        fireplace: false,
        fireworks: false,
        goldLights: true,
      },
      seasonalMessage: 'Joyeuses fêtes à toutes les équipes NGE DST !',
    }
  }
  if (id === 'nouvel-an') {
    const year = resolveNewYearLabel(now)
    return {
      ...baseEdition('nouvel-an', 'Nouvel An'),
      effects: {
        snow: false,
        fireplace: false,
        fireworks: true,
        goldLights: true,
      },
      seasonalMessage: `Bonne année ${year} !`,
    }
  }
  return {
    ...baseEdition('default', 'Default'),
  }
}
