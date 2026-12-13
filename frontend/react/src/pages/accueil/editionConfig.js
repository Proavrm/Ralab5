/**
 * Configuration centralisée des éditions de la page d’accueil RaLab.
 * Refs graphiques V04 figées : Default img17 (MASTER) · Noël img19 · Nouvel An img10.
 * Structure / proportions identiques — seules varient : hero, paysage-bas, messages, effets.
 * hero.webp = scène intérieure gauche (~40–44 %) — indépendante du paysage-bas institutionnel.
 */

import { resolveNewYearLabel } from '@/lib/seasonalEdition'

const ASSET = (edition, file) => `/assets/accueil/${edition}/${file}`
const CAROUSEL = (file) => `/assets/accueil/carousel/${file}`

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
  welcomeTitle: 'Bienvenue sur RaLab',
  welcomeSub: 'Votre environnement scientifique et technique',
  /** Logo couleur (fond clair) — carte d’accès / fonds clairs. Ne pas supprimer. */
  logoColor: '/assets/logos/ralab-nge.png',
  /** Réserve blanc + jaune NGE, fond transparent — grande identité sur fond bleu. */
  logoReserve: '/assets/logos/ralab-nge-reserve.webp',
}

/** Navigation supérieure (ancres locales — page publique). */
export const ACCUEIL_NAV_ITEMS = [
  { id: 'ralab', label: 'RaLab', href: '#accueil-identite' },
  { id: 'projets', label: 'Projets & Ouvrages', href: '#accueil-carousel' },
  { id: 'expertises', label: 'Expertises', href: '#accueil-expertises' },
  { id: 'equipes', label: 'Équipes', href: '#accueil-equipes' },
  { id: 'apropos', label: 'À propos', href: '#accueil-apropos' },
]

/**
 * Carrousel panoramique — liste ordonnée extensible (ajouter une entrée suffit).
 * Navigation : overflow horizontal + boutons prev/next selon scrollWidth.
 * Specs assets : docs/accueil-carousel-assets-manquants.md
 */
export const ACCUEIL_CAROUSEL_ITEMS = [
  {
    id: 'infrastructures-routieres',
    title: 'Infrastructures routières',
    file: 'infrastructures-routieres.webp',
    src: CAROUSEL('infrastructures-routieres.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '50% 45%',
    subject: 'Compacteur / enrobé chantier routier NGE',
  },
  {
    id: 'genie-civil',
    title: 'Génie civil & ouvrages d’art',
    file: 'genie-civil.webp',
    src: CAROUSEL('genie-civil.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '50% 40%',
    subject: 'Piles / tablier de pont, équipes chantier',
  },
  {
    id: 'laboratoire-essais',
    title: 'Laboratoire & essais',
    file: 'laboratoire-essais.webp',
    src: CAROUSEL('laboratoire-essais.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '50% 35%',
    subject: 'Essais labo, microscope / paillasse',
  },
  {
    id: 'expertises-terrain',
    title: 'Expertises terrain',
    file: 'expertises-terrain.webp',
    src: CAROUSEL('expertises-terrain.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '45% 40%',
    subject: 'Mesures / topographie sur site',
  },
  {
    id: 'etudes-techniques',
    title: 'Études techniques',
    file: 'etudes-techniques.webp',
    src: CAROUSEL('etudes-techniques.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '55% 40%',
    subject: 'Poste d’études, maquette 3D / plans',
  },
  {
    id: 'equipes-en-action',
    title: 'Nos équipes en action',
    file: 'equipes-en-action.webp',
    src: CAROUSEL('equipes-en-action.webp'),
    width: 420,
    height: 560,
    ratio: '3:4',
    focal: '50% 35%',
    subject: 'Équipes NGE en EPI sur ouvrage',
  },
]

/** Bandeau expertises transversales (référence). */
export const ACCUEIL_EXPERTISE_BAND = [
  { id: 'amenagements', title: 'Aménagements durables' },
  { id: 'economie', title: 'Économie circulaire' },
  { id: 'innovation', title: 'Innovation & R&D' },
  { id: 'materiaux', title: 'Performance des matériaux' },
  { id: 'securite', title: 'Sécurité & qualité' },
]

/** Conservé pour compatibilité. */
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
      hero: ASSET(id, 'hero.webp'),
      /** Bas du fond institutionnel uniquement (1920×640) — pas un prolongement du sol. */
      paysageBas: ASSET(id, 'paysage-bas.webp'),
      /** Optionnel Noël : bonnet transparent (ne modifie pas le logo). */
      logoHat: null,
      interior: ASSET(id, 'interior.webp'),
      ouvrages: ASSET(id, 'ouvrages.webp'),
      equipes: ASSET(id, 'equipes.webp'),
    },
    effects: {
      snow: false,
      fireplace: false,
      fireworks: false,
      goldLights: false,
    },
    seasonalMessage: null,
    seasonalSub: null,
    /** Cadrage hero : baie + chantier + cheminée + canapé + table (sans zoom excessif). */
    heroObjectPosition: '46% 48%',
    /** Horizon bas — viaduc / route visibles */
    paysageObjectPosition: '50% 78%',
  }
}

export function getAccueilEditionConfig(editionId, now = new Date()) {
  const id = String(editionId || 'default')
  if (id === 'noel') {
    const noel = baseEdition('noel', 'Noël')
    return {
      ...noel,
      assets: {
        ...noel.assets,
        /** Déposer `logo-bonnet.webp` pour activer le slot ; absent = emplacement vide. */
        logoHat: ASSET('noel', 'logo-bonnet.webp'),
      },
      effects: {
        snow: true,
        fireplace: false,
        fireworks: false,
        goldLights: true,
      },
      seasonalMessage: 'Joyeuses fêtes',
      seasonalSub: 'À toutes les équipes NGE DST',
      heroObjectPosition: '44% 50%',
      paysageObjectPosition: '50% 80%',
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
      seasonalMessage: `Bonne Année ${year} !`,
      seasonalSub: 'À toutes les équipes NGE DST',
      heroObjectPosition: '48% 46%',
      paysageObjectPosition: '50% 76%',
    }
  }
  return {
    ...baseEdition('default', 'Default'),
  }
}
