/**
 * Mockup Devis RaLab — aligné sur les devis géotechniques réels (NF P 94-500)
 * et sur le pattern listes RaLab (métriques, master-detail, filtres).
 * Référence devis : 2026-RA-DVxxxx
 */
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  DashboardHero,
  EmptyStateBox,
  FicheMain,
  FichePageShell,
  FicheTopbar,
  FieldCard,
  MetricCard,
  SectionCard,
} from '@/components/layout/FicheLayout'
import {
  ArrowDownUp,
  FileSpreadsheet,
  FlaskConical,
  HardHat,
  ListOrdered,
  MapPin,
  Pencil,
  Plus,
  Printer,
  Search,
  Tags,
  Trash2,
  X,
} from 'lucide-react'

const CATEGORIES = ['Terrain', 'Ingénierie', 'Essai labo']
const UNITES = ['forfait', 'u', 'ml', 'j', 'essai', 'h', 'forfait/j']

const EMPTY_TARIF_FORM = {
  code: '',
  categorie: 'Essai labo',
  designation: '',
  unite: 'essai',
  pu_ht: '',
  norme: '',
}

const VIEWS = [
  { id: 'liste', label: 'Liste devis', icon: ListOrdered },
  { id: 'fiche', label: 'Fiche devis', icon: FileSpreadsheet },
  { id: 'tarifs', label: 'Catalogue tarifs', icon: Tags },
  { id: 'pdf', label: 'PDF devis', icon: Printer },
]

const STATUS_TONE = {
  Brouillon: 'slate',
  Envoyé: 'sky',
  Accepté: 'green',
  Refusé: 'rose',
  Expiré: 'amber',
}

const CATEGORIE_META = {
  Terrain: { tone: 'amber', icon: HardHat, label: 'Terrain' },
  Ingénierie: { tone: 'violet', icon: FileSpreadsheet, label: 'Ingénierie' },
  'Essai labo': { tone: 'sky', icon: FlaskConical, label: 'Essai labo' },
}

/** Catalogue — prestations (terrain / ingénierie) */
const TARIFS_PRESTATIONS = [
  { code: 'MOB', categorie: 'Terrain', designation: 'Amenée matériel / installation / repli', unite: 'forfait', pu_ht: 280, norme: '—' },
  { code: 'IMPL', categorie: 'Terrain', designation: 'Mise en place sur point de sondage', unite: 'u', pu_ht: 35, norme: '—' },
  { code: 'SC-ML', categorie: 'Terrain', designation: 'Sondage carotté Ø 63 mm (ml)', unite: 'ml', pu_ht: 95, norme: 'NF EN ISO 22475-1' },
  { code: 'TAR', categorie: 'Terrain', designation: 'Sondage tarière hélicoïdale (ml)', unite: 'ml', pu_ht: 55, norme: '—' },
  { code: 'PMT', categorie: 'Terrain', designation: 'Essai pressiométrique (point)', unite: 'u', pu_ht: 145, norme: 'NF P 94-110-1' },
  { code: 'PD', categorie: 'Terrain', designation: 'Pénétromètre dynamique (point)', unite: 'u', pu_ht: 85, norme: 'NF P 94-115' },
  { code: 'DF', categorie: 'Terrain', designation: 'Déflectomètre FWD (point)', unite: 'u', pu_ht: 55, norme: '—' },
  { code: 'VIS', categorie: 'Terrain', designation: 'Visite chantier / implantation', unite: 'forfait', pu_ht: 320, norme: '—' },
  { code: 'RAP-G1', categorie: 'Ingénierie', designation: 'Rapport mission G1 PGC', unite: 'forfait', pu_ht: 480, norme: 'NF P 94-500' },
  { code: 'RAP-G2', categorie: 'Ingénierie', designation: 'Rapport géotechnique G2 AVP', unite: 'forfait', pu_ht: 650, norme: 'NF P 94-500' },
  { code: 'RAP-G2P', categorie: 'Ingénierie', designation: 'Rapport géotechnique G2 PRO', unite: 'forfait', pu_ht: 920, norme: 'NF P 94-500' },
  { code: 'RAP-G3', categorie: 'Ingénierie', designation: 'Note / suivi G3 (journée)', unite: 'j', pu_ht: 780, norme: 'NF P 94-500' },
  { code: 'NT', categorie: 'Ingénierie', designation: 'Note technique (forfait)', unite: 'forfait', pu_ht: 420, norme: '—' },
]

/** Catalogue — essais laboratoire */
const TARIFS_ESSAIS = [
  { code: 'WE', categorie: 'Essai labo', designation: 'Teneur en eau pondérale', unite: 'essai', pu_ht: 28, norme: 'NF P 94-050' },
  { code: 'GR', categorie: 'Essai labo', designation: 'Analyse granulométrique', unite: 'essai', pu_ht: 95, norme: 'NF P 94-056' },
  { code: 'LCP', categorie: 'Essai labo', designation: "Limites d'Atterberg", unite: 'essai', pu_ht: 110, norme: 'NF P 94-051' },
  { code: 'ID', categorie: 'Essai labo', designation: 'Identification GTR', unite: 'essai', pu_ht: 85, norme: 'NF P 11-300' },
  { code: 'TX', categorie: 'Essai labo', designation: 'Texture / granulométrie pédologique', unite: 'essai', pu_ht: 120, norme: '—' },
  { code: 'PH', categorie: 'Essai labo', designation: 'pH eau / KCl', unite: 'essai', pu_ht: 35, norme: '—' },
  { code: 'MO', categorie: 'Essai labo', designation: 'Matière organique', unite: 'essai', pu_ht: 55, norme: '—' },
  { code: 'CA', categorie: 'Essai labo', designation: 'Calcaire actif', unite: 'essai', pu_ht: 48, norme: '—' },
  { code: 'VBS', categorie: 'Essai labo', designation: 'Valeur de bleu (VBS)', unite: 'essai', pu_ht: 75, norme: 'NF P 94-068' },
  { code: 'PN', categorie: 'Essai labo', designation: 'Proctor', unite: 'essai', pu_ht: 160, norme: 'NF P 94-093' },
  { code: 'ES', categorie: 'Essai labo', designation: 'Équivalent de sable', unite: 'essai', pu_ht: 65, norme: 'NF EN 933-8' },
  { code: 'IPI', categorie: 'Essai labo', designation: 'Indice portant immédiat', unite: 'essai', pu_ht: 90, norme: 'NF P 94-078' },
]

const ALL_TARIFS = [...TARIFS_PRESTATIONS, ...TARIFS_ESSAIS]

/**
 * Devis mock — champs issus des grilles de comparaison devis géotech :
 * mission NF P 94-500, nb/type/profondeur sondages, essais labo, livrables.
 */
const MOCK_DEVIS_LIST = [
  {
    id: '2026-RA-DV0042',
    affaire: '2026-RA-055',
    demande: '2026-AUV-D0060',
    client: 'SNCF Réseau',
    chantier: 'SNCF — BOUTIRON PN7',
    commune: 'Boutiron (03)',
    labo: 'AUV',
    statut: 'Envoyé',
    date: '2026-08-28',
    date_label: '28/08/2026',
    validite: '28/09/2026',
    total_ttc: 4128.0,
    n_prestations: 4,
    n_essais: 6,
    objet: 'Reconnaissance + essais TV / substrat',
    mission: 'G2 AVP',
    norme: 'NF P 94-500',
    nb_sondages: 3,
    type_sondages: 'Carottage Ø63 + pressiomètre',
    profondeur_m: 6,
    delai_jours: 21,
    livrables: 'Rapport G2 AVP PDF + 2 ex. papier, coupes, résultats labo',
    acces: 'Accessible engins chenillés',
  },
  {
    id: '2026-RA-DV0038',
    affaire: '2026-RA-048',
    demande: '2026-SP-D0051',
    client: 'Eiffage GC',
    chantier: 'RN7 — Section Nord',
    commune: 'Roanne (42)',
    labo: 'SP',
    statut: 'Brouillon',
    date: '2026-08-22',
    date_label: '22/08/2026',
    validite: '22/09/2026',
    total_ttc: 2754.0,
    n_prestations: 3,
    n_essais: 5,
    objet: 'Contrôle compactage + labo',
    mission: 'G3',
    norme: 'NF P 94-500',
    nb_sondages: 0,
    type_sondages: '— (contrôle en place)',
    profondeur_m: null,
    delai_jours: 14,
    livrables: 'PV compactage + fiches labo',
    acces: 'Chantée active — planning à confirmer',
  },
  {
    id: '2026-RA-DV0031',
    affaire: '2026-RA-041',
    demande: '2026-SP-D0044',
    client: 'Colas Rhône-Alpes',
    chantier: 'A89 — Aire de service',
    commune: 'Tarare (69)',
    labo: 'SP',
    statut: 'Accepté',
    date: '2026-08-10',
    date_label: '10/08/2026',
    validite: '10/09/2026',
    total_ttc: 5892.0,
    n_prestations: 5,
    n_essais: 8,
    objet: 'G2 AVP — fondations bassin',
    mission: 'G2 AVP',
    norme: 'NF P 94-500',
    nb_sondages: 4,
    type_sondages: 'Tarière + pénétromètre dynamique',
    profondeur_m: 8,
    delai_jours: 28,
    livrables: 'Rapport G2 AVP, modèle géologique, préconisations fondations',
    acces: 'Oui — plate-forme existante',
  },
  {
    id: '2026-RA-DV0027',
    affaire: '2026-RA-036',
    demande: '2026-AUV-D0041',
    client: 'VINCI Autoroutes',
    chantier: 'A75 — Échangeur Issoire',
    commune: 'Issoire (63)',
    labo: 'AUV',
    statut: 'Envoyé',
    date: '2026-07-30',
    date_label: '30/07/2026',
    validite: '30/08/2026',
    total_ttc: 3410.4,
    n_prestations: 2,
    n_essais: 10,
    objet: 'Essais labo seuls (échantillons fournis)',
    mission: 'Labo seul',
    norme: 'NF P 11-300',
    nb_sondages: 0,
    type_sondages: '—',
    profondeur_m: null,
    delai_jours: 10,
    livrables: 'Rapports essais individuels + synthèse GTR',
    acces: 'N/A (échantillons livrés labo)',
  },
  {
    id: '2026-RA-DV0019',
    affaire: '2026-RA-029',
    demande: '2026-SP-D0033',
    client: 'Métropole de Lyon',
    chantier: 'Tram T10 — Ateliers',
    commune: 'Lyon (69)',
    labo: 'SP',
    statut: 'Refusé',
    date: '2026-07-12',
    date_label: '12/07/2026',
    validite: '12/08/2026',
    total_ttc: 1980.0,
    n_prestations: 4,
    n_essais: 0,
    objet: 'Visites + notes G3 (sans labo)',
    mission: 'G3',
    norme: 'NF P 94-500',
    nb_sondages: 0,
    type_sondages: '—',
    profondeur_m: null,
    delai_jours: 7,
    livrables: 'Notes de visite G3 (PDF)',
    acces: 'Oui',
  },
  {
    id: '2026-RA-DV0012',
    affaire: '2026-RA-018',
    demande: '2026-AUV-D0020',
    client: 'DIR Centre-Est',
    chantier: 'RN88 — Déviation Le Puy',
    commune: 'Le Puy-en-Velay (43)',
    labo: 'AUV',
    statut: 'Expiré',
    date: '2026-05-04',
    date_label: '04/05/2026',
    validite: '04/06/2026',
    total_ttc: 4560.0,
    n_prestations: 6,
    n_essais: 4,
    objet: 'Campagne pressio + identification',
    mission: 'G2 PRO',
    norme: 'NF P 94-500',
    nb_sondages: 5,
    type_sondages: 'Carottage + pressiomètre',
    profondeur_m: 10,
    delai_jours: 35,
    livrables: 'Rapport G2 PRO + annexes essais',
    acces: 'Partiel — DICT en cours',
  },
  {
    id: '2026-RA-DV0008',
    affaire: '2026-RA-012',
    demande: '2026-AUV-D0011',
    client: 'Particulier — M. Dupont',
    chantier: 'Maison individuelle — risque argile',
    commune: 'Clermont-Ferrand (63)',
    labo: 'AUV',
    statut: 'Accepté',
    date: '2026-04-18',
    date_label: '18/04/2026',
    validite: '18/05/2026',
    total_ttc: 1680.0,
    n_prestations: 5,
    n_essais: 4,
    objet: 'Étude G1 PGC (Loi ELAN)',
    mission: 'G1 PGC',
    norme: 'NF P 94-500',
    nb_sondages: 3,
    type_sondages: 'Pénétro. dyn. + tarière',
    profondeur_m: 6,
    delai_jours: 15,
    livrables: 'Rapport G1 PGC certifiant risque argile (PDF)',
    acces: 'Oui — jardin accessible',
  },
]

/** Lignes détaillées — devis de référence */
const MOCK_LIGNES_BY_DEVIS = {
  '2026-RA-DV0042': [
    { id: 1, code: 'MOB', categorie: 'Terrain', designation: 'Amenée matériel / installation / repli', qte: 1, unite: 'forfait', pu_ht: 280 },
    { id: 2, code: 'IMPL', categorie: 'Terrain', designation: 'Mise en place sur point de sondage', qte: 3, unite: 'u', pu_ht: 35 },
    { id: 3, code: 'SC-ML', categorie: 'Terrain', designation: 'Sondage carotté Ø 63 mm — 3 × 6 m ou refus', qte: 18, unite: 'ml', pu_ht: 95 },
    { id: 4, code: 'PMT', categorie: 'Terrain', designation: 'Essais pressiométriques (2 / sondage)', qte: 6, unite: 'u', pu_ht: 145 },
    { id: 5, code: 'RAP-G2', categorie: 'Ingénierie', designation: 'Rapport géotechnique G2 AVP (PDF + 2 ex.)', qte: 1, unite: 'forfait', pu_ht: 650 },
    { id: 6, code: 'ID', categorie: 'Essai labo', designation: 'Identification GTR', qte: 3, unite: 'essai', pu_ht: 85 },
    { id: 7, code: 'TX', categorie: 'Essai labo', designation: 'Texture / granulométrie pédologique', qte: 2, unite: 'essai', pu_ht: 120 },
    { id: 8, code: 'PH', categorie: 'Essai labo', designation: 'pH eau / KCl', qte: 2, unite: 'essai', pu_ht: 35 },
    { id: 9, code: 'MO', categorie: 'Essai labo', designation: 'Matière organique', qte: 2, unite: 'essai', pu_ht: 55 },
    { id: 10, code: 'CA', categorie: 'Essai labo', designation: 'Calcaire actif', qte: 2, unite: 'essai', pu_ht: 48 },
    { id: 11, code: 'WE', categorie: 'Essai labo', designation: 'Teneur en eau pondérale', qte: 4, unite: 'essai', pu_ht: 28 },
  ],
}

const TVA_RATE = 0.2

function eur(value) {
  return new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: 2,
  }).format(Number(value) || 0)
}

function lineTotal(row) {
  return (Number(row.qte) || 0) * (Number(row.pu_ht) || 0)
}

function devisSortKey(ref) {
  const m = String(ref || '').trim().toUpperCase().match(/^(\d{4})-([A-Z]+)-DV(\d+)$/)
  if (!m) return [0, '', 0]
  return [Number(m[1]), m[2], Number(m[3])]
}

function compareDevis(a, b, sortCol, sortAsc) {
  let cmp = 0
  if (sortCol === 'id') {
    const ka = devisSortKey(a.id)
    const kb = devisSortKey(b.id)
    cmp = ka[0] - kb[0] || ka[1].localeCompare(kb[1]) || ka[2] - kb[2]
  } else if (sortCol === 'total_ttc' || sortCol === 'n_prestations' || sortCol === 'n_essais' || sortCol === 'nb_sondages' || sortCol === 'profondeur_m') {
    cmp = (Number(a[sortCol]) || 0) - (Number(b[sortCol]) || 0)
  } else if (sortCol === 'date') {
    cmp = String(a.date || '').localeCompare(String(b.date || ''))
  } else {
    cmp = String(a[sortCol] ?? '').localeCompare(String(b[sortCol] ?? ''), 'fr', { sensitivity: 'base' })
  }
  return sortAsc ? cmp : -cmp
}

function compareTarifs(a, b, sortCol, sortAsc) {
  let cmp = 0
  if (sortCol === 'pu_ht') {
    cmp = (Number(a.pu_ht) || 0) - (Number(b.pu_ht) || 0)
  } else {
    cmp = String(a[sortCol] ?? '').localeCompare(String(b[sortCol] ?? ''), 'fr', { sensitivity: 'base' })
  }
  return sortAsc ? cmp : -cmp
}

function compositionOf(row) {
  if (row.n_prestations > 0 && row.n_essais > 0) return 'mixte'
  if (row.n_essais > 0) return 'essais'
  if (row.n_prestations > 0) return 'presta'
  return 'vide'
}

function Badge({ children, tone = 'slate' }) {
  const cls = {
    green: 'bg-[#eaf3de] text-[#3b6d11]',
    amber: 'bg-[#faeeda] text-[#854f0b]',
    sky: 'bg-[#e6f1fb] text-[#185fa5]',
    violet: 'bg-[#eeedfe] text-[#534ab7]',
    rose: 'bg-[#fcebeb] text-[#a32d2d]',
    slate: 'bg-[#f1efe8] text-[#5f5e5a]',
  }[tone] || 'bg-[#f1efe8] text-[#5f5e5a]'
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${cls}`}>
      {children}
    </span>
  )
}

function CategorieBadge({ categorie }) {
  const meta = CATEGORIE_META[categorie] || CATEGORIE_META['Essai labo']
  const Icon = meta.icon
  return (
    <Badge tone={meta.tone}>
      <Icon className="h-3 w-3" />
      {meta.label}
    </Badge>
  )
}

function MissionBadge({ mission }) {
  const tone = String(mission || '').startsWith('G1')
    ? 'violet'
    : String(mission || '').startsWith('G2')
      ? 'sky'
      : String(mission || '').startsWith('G3')
        ? 'amber'
        : 'slate'
  return <Badge tone={tone}>{mission || '—'}</Badge>
}

function SortTh({ label, col, sortCol, sortAsc, onSort, className = '' }) {
  const active = sortCol === col
  return (
    <th className={`border-b border-border bg-bg px-3 py-2 text-left text-[11px] font-medium text-text-muted sticky top-0 z-10 ${className}`}>
      <button
        type="button"
        onClick={() => onSort(col)}
        className="inline-flex items-center gap-1 hover:text-[#003170]"
      >
        {label}
        <span className={active ? 'text-[#003170]' : 'opacity-30'}>
          {active ? (sortAsc ? '↑' : '↓') : <ArrowDownUp className="h-3 w-3" />}
        </span>
      </button>
    </th>
  )
}

function ViewTabs({ view, onChange }) {
  return (
    <div className="flex flex-wrap gap-2">
      {VIEWS.map(({ id, label, icon: Icon }) => {
        const active = view === id
        return (
          <button
            key={id}
            type="button"
            onClick={() => onChange(id)}
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[12px] font-semibold transition-colors ${
              active
                ? 'border-[#003170] bg-[#003170] text-white'
                : 'border-border bg-surface text-text hover:bg-bg'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        )
      })}
    </div>
  )
}

function TotalsBox({ lignes }) {
  const ht = lignes.reduce((sum, row) => sum + lineTotal(row), 0)
  const tva = ht * TVA_RATE
  const ttc = ht + tva
  return (
    <div className="ml-auto w-full max-w-xs rounded-xl border border-border bg-surface p-3 text-[12px]">
      <div className="flex justify-between py-1"><span className="text-text-muted">Total HT</span><strong>{eur(ht)}</strong></div>
      <div className="flex justify-between py-1"><span className="text-text-muted">TVA 20 %</span><strong>{eur(tva)}</strong></div>
      <div className="mt-1 flex justify-between border-t border-border pt-2 text-[13px]">
        <span className="font-black text-[#003170]">Total TTC</span>
        <strong className="text-[#003170]">{eur(ttc)}</strong>
      </div>
    </div>
  )
}

function DevisDetailPanel({ devis, onOpenFiche, onShowPdf }) {
  if (!devis) {
    return (
      <EmptyStateBox
        icon="📋"
        title="Sélectionnez un devis"
        description="Cliquez une ligne pour voir mission, programme et composition."
      />
    )
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-[15px] font-black text-[#003170]">{devis.id}</div>
          <div className="text-[12px] text-text-muted">{devis.objet}</div>
        </div>
        <Badge tone={STATUS_TONE[devis.statut]}>{devis.statut}</Badge>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <FieldCard label="Mission" value={devis.mission} highlight />
        <FieldCard label="Norme" value={devis.norme} />
        <FieldCard label="Client" value={devis.client} />
        <FieldCard label="Labo" value={devis.labo} />
        <FieldCard label="Affaire" value={devis.affaire} />
        <FieldCard label="Demande" value={devis.demande} />
      </div>

      <div className="rounded-[14px] border border-[#e4e9f1] bg-[#fbfcfe] px-3 py-2.5">
        <div className="text-[10px] font-black uppercase tracking-[.09em] text-[#69758a]">Programme (comparabilité devis)</div>
        <ul className="mt-2 space-y-1 text-[12px] text-[#172033]">
          <li><strong>{devis.nb_sondages || '—'}</strong> sondage(s) — {devis.type_sondages}</li>
          <li>Profondeur : <strong>{devis.profondeur_m ? `${devis.profondeur_m} m` : '—'}</strong></li>
          <li>Essais labo : <strong>{devis.n_essais}</strong> · Prestations : <strong>{devis.n_prestations}</strong></li>
          <li>Délai annoncé : <strong>{devis.delai_jours} j</strong></li>
          <li className="text-text-muted"><MapPin className="inline h-3 w-3" /> {devis.commune} — {devis.acces}</li>
        </ul>
      </div>

      <div className="rounded-[14px] border border-[#e4e9f1] bg-[#fbfcfe] px-3 py-2.5 text-[12px]">
        <div className="text-[10px] font-black uppercase tracking-[.09em] text-[#69758a]">Livrables</div>
        <p className="mt-1.5 leading-relaxed text-[#172033]">{devis.livrables}</p>
      </div>

      <div className="flex items-center justify-between text-[13px] font-black text-[#003170]">
        <span>Total TTC</span>
        <span>{eur(devis.total_ttc)}</span>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onOpenFiche}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
        >
          Ouvrir fiche
        </button>
        <button
          type="button"
          onClick={onShowPdf}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-1.5 text-[11px] font-bold text-[#172033]"
        >
          <Printer className="h-3.5 w-3.5" />
          PDF
        </button>
      </div>
    </div>
  )
}

function ListeView({ selectedId, onSelect, onOpenFiche, onShowPdf }) {
  const [search, setSearch] = useState('')
  const [statut, setStatut] = useState('')
  const [labo, setLabo] = useState('')
  const [mission, setMission] = useState('')
  const [mix, setMix] = useState('')
  const [sortCol, setSortCol] = useState('id')
  const [sortAsc, setSortAsc] = useState(false)

  function onSort(col) {
    if (sortCol === col) setSortAsc((v) => !v)
    else {
      setSortCol(col)
      setSortAsc(col === 'id' || col === 'date' ? false : true)
    }
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return MOCK_DEVIS_LIST
      .filter((row) => {
        if (statut && row.statut !== statut) return false
        if (labo && row.labo !== labo) return false
        if (mission && row.mission !== mission) return false
        if (mix && compositionOf(row) !== mix) return false
        if (!q) return true
        const hay = [
          row.id, row.affaire, row.demande, row.client, row.chantier,
          row.objet, row.statut, row.mission, row.commune,
        ].join(' ').toLowerCase()
        return hay.includes(q)
      })
      .sort((a, b) => compareDevis(a, b, sortCol, sortAsc))
  }, [search, statut, labo, mission, mix, sortCol, sortAsc])

  const metrics = useMemo(() => {
    const total = filtered.length
    const envoyes = filtered.filter((d) => d.statut === 'Envoyé').length
    const acceptes = filtered.filter((d) => d.statut === 'Accepté').length
    const ca = filtered.reduce((s, d) => s + (Number(d.total_ttc) || 0), 0)
    return { total, envoyes, acceptes, ca }
  }, [filtered])

  const selected = filtered.find((d) => d.id === selectedId) || MOCK_DEVIS_LIST.find((d) => d.id === selectedId)
  const missions = [...new Set(MOCK_DEVIS_LIST.map((d) => d.mission))]

  const hasFilters = !!(search || statut || labo || mission || mix)

  return (
    <div className="space-y-3.5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <MetricCard label="Devis" value={metrics.total} detail="Selon filtres" />
        <MetricCard label="Envoyés" value={metrics.envoyes} detail="En attente client" />
        <MetricCard label="Acceptés" value={metrics.acceptes} detail="À transformer" />
        <MetricCard label="Montant TTC" value={eur(metrics.ca)} detail="Somme filtrée" />
      </div>

      <SectionCard
        title="Devis"
        subtitle="Comparables : mission · sondages · profondeur · essais labo"
        actions={(
          <button
            type="button"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            Nouveau devis
          </button>
        )}
      >
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <div className="relative flex-1 min-w-[200px] max-w-[300px]">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Réf. DV, affaire, client, mission…"
              className="w-full rounded-lg border border-border bg-white py-1.5 pl-8 pr-3 text-[12px] outline-none focus:border-[#003170]"
            />
          </div>
          <select value={statut} onChange={(e) => setStatut(e.target.value)} className="rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]">
            <option value="">Tous statuts</option>
            {Object.keys(STATUS_TONE).map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={mission} onChange={(e) => setMission(e.target.value)} className="rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]">
            <option value="">Toutes missions</option>
            {missions.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          <select value={labo} onChange={(e) => setLabo(e.target.value)} className="rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]">
            <option value="">Tous labos</option>
            <option value="SP">SP</option>
            <option value="AUV">AUV</option>
          </select>
          <select value={mix} onChange={(e) => setMix(e.target.value)} className="rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]">
            <option value="">Toute composition</option>
            <option value="mixte">Prestations + essais</option>
            <option value="presta">Prestations seules</option>
            <option value="essais">Essais labo seuls</option>
          </select>
          {hasFilters ? (
            <button
              type="button"
              onClick={() => { setSearch(''); setStatut(''); setLabo(''); setMission(''); setMix('') }}
              className="text-[11px] font-semibold text-[#003170] hover:underline"
            >
              Réinitialiser
            </button>
          ) : null}
          <span className="ml-auto text-[11px] text-text-muted">{filtered.length} résultat{filtered.length !== 1 ? 's' : ''}</span>
        </div>

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="overflow-x-auto rounded-xl border border-border max-h-[520px]">
            <table className="w-full min-w-[980px] border-collapse text-sm">
              <thead>
                <tr>
                  <SortTh label="Réf. devis" col="id" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Mission" col="mission" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Client / chantier" col="client" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Sond." col="nb_sondages" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Prof." col="profondeur_m" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Statut" col="statut" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Presta." col="n_prestations" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Essais" col="n_essais" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="Date" col="date" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                  <SortTh label="TTC" col="total_ttc" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                </tr>
              </thead>
              <tbody>
                {filtered.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => onSelect(row.id)}
                    onDoubleClick={() => onOpenFiche(row.id)}
                    className={`cursor-pointer border-b border-border transition-colors hover:bg-bg ${
                      selectedId === row.id ? 'bg-[#eeeffe]' : ''
                    }`}
                  >
                    <td className="px-3 py-2">
                      <div className="text-[12px] font-bold text-[#003170]">{row.id}</div>
                      <div className="font-mono text-[10px] text-text-muted">{row.affaire}</div>
                    </td>
                    <td className="px-3 py-2"><MissionBadge mission={row.mission} /></td>
                    <td className="px-3 py-2 text-[12px]">
                      <div className="font-semibold">{row.client}</div>
                      <div className="text-[11px] text-text-muted">{row.chantier}</div>
                      <div className="text-[10px] text-text-muted">{row.objet}</div>
                    </td>
                    <td className="px-3 py-2 text-[12px] tabular-nums">
                      {row.nb_sondages > 0 ? row.nb_sondages : '—'}
                    </td>
                    <td className="px-3 py-2 text-[12px] tabular-nums">
                      {row.profondeur_m ? `${row.profondeur_m} m` : '—'}
                    </td>
                    <td className="px-3 py-2"><Badge tone={STATUS_TONE[row.statut]}>{row.statut}</Badge></td>
                    <td className="px-3 py-2">
                      {row.n_prestations > 0 ? (
                        <Badge tone="amber"><HardHat className="h-3 w-3" />{row.n_prestations}</Badge>
                      ) : <span className="text-[11px] text-text-muted">—</span>}
                    </td>
                    <td className="px-3 py-2">
                      {row.n_essais > 0 ? (
                        <Badge tone="sky"><FlaskConical className="h-3 w-3" />{row.n_essais}</Badge>
                      ) : <span className="text-[11px] text-text-muted">—</span>}
                    </td>
                    <td className="px-3 py-2 text-[12px]">{row.date_label}</td>
                    <td className="px-3 py-2 text-right text-[12px] font-semibold tabular-nums">{eur(row.total_ttc)}</td>
                  </tr>
                ))}
                {!filtered.length ? (
                  <tr>
                    <td colSpan={10} className="px-4 py-8 text-center text-[12px] text-text-muted">
                      Aucun devis ne correspond aux filtres.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>

          <aside className="rounded-xl border border-border bg-white p-4 lg:sticky lg:top-16 self-start">
            <DevisDetailPanel
              devis={selected}
              onOpenFiche={() => onOpenFiche(selected?.id)}
              onShowPdf={() => onShowPdf(selected?.id)}
            />
          </aside>
        </div>
      </SectionCard>
    </div>
  )
}

function FicheView({ devisId, onShowPdf, onBackListe }) {
  const meta = MOCK_DEVIS_LIST.find((d) => d.id === devisId) || MOCK_DEVIS_LIST[0]
  const lignes = MOCK_LIGNES_BY_DEVIS[meta.id] || MOCK_LIGNES_BY_DEVIS['2026-RA-DV0042']
  const terrain = lignes.filter((l) => l.categorie === 'Terrain')
  const ingenierie = lignes.filter((l) => l.categorie === 'Ingénierie')
  const essais = lignes.filter((l) => l.categorie === 'Essai labo')

  return (
    <div className="space-y-4">
      <FicheTopbar
        backLabel="← Liste"
        onBack={onBackListe}
        eyebrow="Devis · Mockup"
        title={meta.id}
        subtitle={`${meta.mission} · ${meta.client}`}
      >
        <Badge tone={STATUS_TONE[meta.statut]}>{meta.statut}</Badge>
        <button
          type="button"
          onClick={onShowPdf}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
        >
          <Printer className="h-3.5 w-3.5" />
          PDF
        </button>
      </FicheTopbar>

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <FieldCard label="Mission NF P 94-500" value={meta.mission} highlight />
        <FieldCard label="Affaire / Demande" value={`${meta.affaire} · ${meta.demande}`} />
        <FieldCard label="Validité" value={meta.validite} />
        <FieldCard label="Délai" value={`${meta.delai_jours} jours`} />
      </div>

      <SectionCard title="Renseignements" subtitle="Client, site, accès">
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <FieldCard label="Client" value={meta.client} />
          <FieldCard label="Chantier" value={meta.chantier} />
          <FieldCard label="Commune" value={meta.commune} />
          <FieldCard label="Objet" value={meta.objet} className="sm:col-span-2" />
          <FieldCard label="Accès terrain" value={meta.acces} />
        </div>
      </SectionCard>

      <SectionCard title="Programme technique" subtitle="Les 4 lignes qui rendent les devis comparables">
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <FieldCard label="Nb sondages" value={meta.nb_sondages || '—'} />
          <FieldCard label="Type" value={meta.type_sondages} />
          <FieldCard label="Profondeur" value={meta.profondeur_m ? `${meta.profondeur_m} m` : '—'} />
          <FieldCard label="Essais labo (lignes)" value={String(meta.n_essais)} />
        </div>
        <p className="mt-3 text-[12px] leading-relaxed text-text-muted">
          <strong>Livrables :</strong> {meta.livrables}
        </p>
      </SectionCard>

      {terrain.length ? <LinesTable title="1 — Prestations terrain (sondages & in situ)" rows={terrain} /> : null}
      {ingenierie.length ? <LinesTable title="2 — Ingénierie & rapport" rows={ingenierie} /> : null}
      {essais.length ? <LinesTable title="3 — Essais laboratoire" rows={essais} /> : null}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-xl text-[11px] leading-relaxed text-text-muted">
          Structure alignée sur les devis géotechniques : amenée → sondages → essais labo → ingénierie.
          Les PU viennent du catalogue tarifs.
        </p>
        <TotalsBox lignes={lignes} />
      </div>
    </div>
  )
}

function LinesTable({ title, rows }) {
  const sub = rows.reduce((sum, row) => sum + lineTotal(row), 0)
  return (
    <div className="overflow-hidden rounded-xl border border-border bg-surface">
      <div className="flex items-center justify-between border-b border-border bg-bg px-4 py-2">
        <div className="text-[12px] font-black text-[#003170]">{title}</div>
        <div className="text-[11px] font-semibold text-text-muted">Sous-total {eur(sub)}</div>
      </div>
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            {['Code', 'Catégorie', 'Désignation', 'Qté', 'Unité', 'PU HT', 'Total HT'].map((h) => (
              <th key={h} className="border-b border-border px-3 py-2 text-left text-[11px] font-medium text-text-muted">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b border-border">
              <td className="px-3 py-2 font-mono text-[11px]">{row.code}</td>
              <td className="px-3 py-2"><CategorieBadge categorie={row.categorie} /></td>
              <td className="px-3 py-2 text-[12px]">{row.designation}</td>
              <td className="px-3 py-2 text-[12px]">{row.qte}</td>
              <td className="px-3 py-2 text-[12px] text-text-muted">{row.unite}</td>
              <td className="px-3 py-2 text-[12px]">{eur(row.pu_ht)}</td>
              <td className="px-3 py-2 text-right text-[12px] font-semibold">{eur(lineTotal(row))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function TarifFormPanel({
  mode,
  form,
  error,
  onChange,
  onSubmit,
  onCancel,
  onFillExample,
}) {
  const title = mode === 'edit' ? 'Modifier le tarif' : 'Ajouter un tarif'
  const submitLabel = mode === 'edit' ? 'Enregistrer' : 'Ajouter au catalogue'

  return (
    <div className="mb-4 rounded-xl border border-[#003170]/25 bg-[#f8fafc] p-4">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-[13px] font-black text-[#003170]">{title}</div>
          <div className="text-[11px] text-text-muted">
            Code unique · catégorie · désignation · unité · PU HT · norme (optionnel)
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {mode === 'create' ? (
            <button
              type="button"
              onClick={onFillExample}
              className="rounded-lg border border-border bg-white px-2.5 py-1 text-[11px] font-semibold text-[#172033] hover:bg-bg"
            >
              Remplir un exemple
            </button>
          ) : null}
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex items-center gap-1 rounded-lg border border-border bg-white px-2.5 py-1 text-[11px] font-semibold text-text-muted hover:bg-bg"
          >
            <X className="h-3.5 w-3.5" />
            Fermer
          </button>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="block">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">Code *</span>
          <input
            value={form.code}
            onChange={(e) => onChange({ code: e.target.value.toUpperCase().replace(/\s+/g, '-') })}
            disabled={mode === 'edit'}
            placeholder="Ex: GTR-EXT"
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 font-mono text-[12px] outline-none focus:border-[#003170] disabled:bg-bg disabled:text-text-muted"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">Catégorie *</span>
          <select
            value={form.categorie}
            onChange={(e) => {
              const cat = e.target.value
              const defaultUnite = cat === 'Essai labo' ? 'essai' : cat === 'Ingénierie' ? 'forfait' : 'u'
              onChange({ categorie: cat, unite: form.unite || defaultUnite })
            }}
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
          >
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">Unité *</span>
          <select
            value={form.unite}
            onChange={(e) => onChange({ unite: e.target.value })}
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
          >
            {UNITES.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
        <label className="block sm:col-span-2">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">Désignation *</span>
          <input
            value={form.designation}
            onChange={(e) => onChange({ designation: e.target.value })}
            placeholder="Ex: Essai GTR complémentaire (fraction 80 µm)"
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px] outline-none focus:border-[#003170]"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">PU HT (€) *</span>
          <input
            type="number"
            min="0"
            step="0.01"
            value={form.pu_ht}
            onChange={(e) => onChange({ pu_ht: e.target.value })}
            placeholder="95"
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px] outline-none focus:border-[#003170]"
          />
        </label>
        <label className="block sm:col-span-2 lg:col-span-3">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-text-muted">Norme</span>
          <input
            value={form.norme}
            onChange={(e) => onChange({ norme: e.target.value })}
            placeholder="Ex: NF P 11-300 — ou laisser vide"
            className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px] outline-none focus:border-[#003170]"
          />
        </label>
      </div>

      {error ? (
        <div className="mt-3 rounded-lg border border-[#f5c2c2] bg-[#fcebeb] px-3 py-2 text-[12px] text-[#a32d2d]">
          {error}
        </div>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onSubmit}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          {submitLabel}
        </button>
        <span className="text-[11px] text-text-muted">Mockup : reste en mémoire jusqu’au rechargement de la page.</span>
      </div>
    </div>
  )
}

function TarifsView() {
  const [tarifs, setTarifs] = useState(() => ALL_TARIFS.map((row) => ({ ...row })))
  const [search, setSearch] = useState('')
  const [categorie, setCategorie] = useState('')
  const [sortCol, setSortCol] = useState('categorie')
  const [sortAsc, setSortAsc] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [formMode, setFormMode] = useState('create') // create | edit
  const [form, setForm] = useState(EMPTY_TARIF_FORM)
  const [formError, setFormError] = useState('')
  const [flashCode, setFlashCode] = useState('')

  function onSort(col) {
    if (sortCol === col) setSortAsc((v) => !v)
    else {
      setSortCol(col)
      setSortAsc(true)
    }
  }

  function patchForm(patch) {
    setForm((cur) => ({ ...cur, ...patch }))
    setFormError('')
  }

  function openCreate() {
    setFormMode('create')
    setForm({
      ...EMPTY_TARIF_FORM,
      categorie: categorie || 'Essai labo',
      unite: (categorie || 'Essai labo') === 'Essai labo' ? 'essai' : 'forfait',
    })
    setFormError('')
    setFormOpen(true)
  }

  function openEdit(row) {
    setFormMode('edit')
    setForm({
      code: row.code,
      categorie: row.categorie,
      designation: row.designation,
      unite: row.unite,
      pu_ht: String(row.pu_ht),
      norme: row.norme === '—' ? '' : (row.norme || ''),
    })
    setFormError('')
    setFormOpen(true)
  }

  function closeForm() {
    setFormOpen(false)
    setFormError('')
  }

  function fillExample() {
    setForm({
      code: 'GTR-EXT',
      categorie: 'Essai labo',
      designation: 'Identification GTR étendue (fraction < 80 µm)',
      unite: 'essai',
      pu_ht: '95',
      norme: 'NF P 11-300',
    })
    setFormError('')
  }

  function validateAndBuild() {
    const code = String(form.code || '').trim().toUpperCase()
    const designation = String(form.designation || '').trim()
    const norme = String(form.norme || '').trim() || '—'
    const unite = String(form.unite || '').trim()
    const cat = String(form.categorie || '').trim()
    const pu = Number(form.pu_ht)

    if (!code) return { error: 'Le code est obligatoire (ex. GTR-EXT).' }
    if (!/^[A-Z0-9][A-Z0-9_-]{1,15}$/.test(code)) {
      return { error: 'Code invalide : 2–16 caractères (A-Z, 0-9, - ou _).' }
    }
    if (!CATEGORIES.includes(cat)) return { error: 'Catégorie invalide.' }
    if (!designation) return { error: 'La désignation est obligatoire.' }
    if (!unite) return { error: 'L’unité est obligatoire.' }
    if (!Number.isFinite(pu) || pu <= 0) return { error: 'Le PU HT doit être un nombre > 0.' }

    if (formMode === 'create' && tarifs.some((row) => row.code === code)) {
      return { error: `Le code « ${code} » existe déjà. Choisis un autre code.` }
    }

    return {
      item: { code, categorie: cat, designation, unite, pu_ht: pu, norme },
    }
  }

  function submitForm() {
    const result = validateAndBuild()
    if (result.error) {
      setFormError(result.error)
      return
    }
    const item = result.item
    if (formMode === 'create') {
      setTarifs((cur) => [item, ...cur])
      setCategorie(item.categorie)
      setSearch(item.code)
    } else {
      setTarifs((cur) => cur.map((row) => (row.code === item.code ? item : row)))
    }
    setFlashCode(item.code)
    setTimeout(() => setFlashCode(''), 2500)
    closeForm()
  }

  function removeTarif(code) {
    if (!confirm(`Supprimer le tarif « ${code} » du catalogue (mockup) ?`)) return
    setTarifs((cur) => cur.filter((row) => row.code !== code))
    if (flashCode === code) setFlashCode('')
  }

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase()
    return tarifs
      .filter((row) => {
        if (categorie && row.categorie !== categorie) return false
        if (!q) return true
        return [row.code, row.designation, row.categorie, row.unite, row.norme].join(' ').toLowerCase().includes(q)
      })
      .sort((a, b) => compareTarifs(a, b, sortCol, sortAsc))
  }, [tarifs, search, categorie, sortCol, sortAsc])

  const counts = useMemo(() => ({
    Terrain: tarifs.filter((r) => r.categorie === 'Terrain').length,
    Ingénierie: tarifs.filter((r) => r.categorie === 'Ingénierie').length,
    'Essai labo': tarifs.filter((r) => r.categorie === 'Essai labo').length,
  }), [tarifs])

  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-3">
        {Object.entries(counts).map(([cat, n]) => (
          <button
            key={cat}
            type="button"
            onClick={() => setCategorie((cur) => (cur === cat ? '' : cat))}
            className={`rounded-xl border px-3 py-2 text-left transition-colors ${
              categorie === cat ? 'border-[#003170] bg-[#eeeffe]' : 'border-border bg-surface hover:bg-bg'
            }`}
          >
            <CategorieBadge categorie={cat} />
            <div className="mt-1 text-[18px] font-black text-[#172033]">{n}</div>
            <div className="text-[10px] text-text-muted">articles · normes associées</div>
          </button>
        ))}
      </div>

      <SectionCard
        title="Catalogue tarifs"
        subtitle="PU HT société — ajouter / modifier des articles (mockup en mémoire)"
        actions={(
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            Ajouter un tarif
          </button>
        )}
      >
        {formOpen ? (
          <TarifFormPanel
            mode={formMode}
            form={form}
            error={formError}
            onChange={patchForm}
            onSubmit={submitForm}
            onCancel={closeForm}
            onFillExample={fillExample}
          />
        ) : null}

        <div className="flex flex-wrap items-end gap-2 mb-3">
          <label className="min-w-[220px] flex-1">
            <span className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide text-text-muted">
              <Search className="h-3 w-3" /> Recherche
            </span>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Code, désignation, norme…"
              className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px] outline-none focus:border-[#003170]"
            />
          </label>
          <div className="text-[11px] text-text-muted pb-1.5">{rows.length} ligne{rows.length !== 1 ? 's' : ''}</div>
        </div>
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full min-w-[840px] border-collapse text-sm">
            <thead>
              <tr>
                <SortTh label="Code" col="code" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <SortTh label="Catégorie" col="categorie" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <SortTh label="Désignation" col="designation" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <SortTh label="Norme" col="norme" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <SortTh label="Unité" col="unite" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <SortTh label="PU HT" col="pu_ht" sortCol={sortCol} sortAsc={sortAsc} onSort={onSort} />
                <th className="border-b border-border bg-bg px-3 py-2 text-right text-[11px] font-medium text-text-muted sticky top-0 z-10">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.code}
                  className={`border-b border-border ${flashCode === row.code ? 'bg-[#eaf3de]' : ''}`}
                >
                  <td className="px-3 py-2 font-mono text-[11px] font-bold">{row.code}</td>
                  <td className="px-3 py-2"><CategorieBadge categorie={row.categorie} /></td>
                  <td className="px-3 py-2 text-[12px]">{row.designation}</td>
                  <td className="px-3 py-2 text-[11px] text-text-muted">{row.norme}</td>
                  <td className="px-3 py-2 text-[12px] text-text-muted">{row.unite}</td>
                  <td className="px-3 py-2 text-right text-[12px] font-semibold">{eur(row.pu_ht)}</td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        title="Modifier"
                        onClick={() => openEdit(row)}
                        className="rounded-lg border border-border bg-white p-1.5 text-text-muted hover:text-[#003170]"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        title="Supprimer"
                        onClick={() => removeTarif(row.code)}
                        className="rounded-lg border border-border bg-white p-1.5 text-text-muted hover:text-[#a32d2d]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {!rows.length ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-[12px] text-text-muted">
                    Aucun tarif — clique « Ajouter un tarif » ou « Remplir un exemple ».
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </SectionCard>
    </div>
  )
}

function DevisPdfPreview({ devisId }) {
  const meta = MOCK_DEVIS_LIST.find((d) => d.id === devisId) || MOCK_DEVIS_LIST[0]
  const lignes = MOCK_LIGNES_BY_DEVIS[meta.id] || MOCK_LIGNES_BY_DEVIS['2026-RA-DV0042']
  const terrain = lignes.filter((l) => l.categorie === 'Terrain')
  const ingenierie = lignes.filter((l) => l.categorie === 'Ingénierie')
  const essais = lignes.filter((l) => l.categorie === 'Essai labo')
  const ht = lignes.reduce((sum, row) => sum + lineTotal(row), 0)
  const tva = ht * TVA_RATE
  const ttc = ht + tva

  return (
    <div className="flex justify-center overflow-auto bg-[#dbe1ea] p-4">
      <article
        className="devis-mock-pdf bg-white text-[#111] shadow-lg"
        style={{
          width: '210mm',
          minHeight: '297mm',
          padding: '10mm 12mm',
          boxSizing: 'border-box',
          fontFamily: '"Century Gothic", "Trebuchet MS", Arial, sans-serif',
          fontSize: '10px',
          lineHeight: 1.25,
        }}
      >
        <header className="grid grid-cols-[38mm_1fr_48mm] border border-black">
          <div className="flex items-center justify-center border-r border-black p-2">
            <div className="flex items-center gap-1">
              <span className="text-[22px] font-black tracking-wide text-[#1b1570]">NGE</span>
              <span className="h-6 w-3 bg-[#f6d224]" />
            </div>
          </div>
          <div className="border-r border-black px-2 py-1.5 text-center">
            <div className="text-[9px] font-bold uppercase">Devis de prestations</div>
            <div className="text-[11px] font-black uppercase">Mission {meta.mission}</div>
            <div className="text-[8px] text-[#333]">{meta.norme}</div>
            <div className="mt-1 grid grid-cols-3 gap-1 border-t border-black pt-1 text-[8px]">
              <div>
                <div className="font-bold">{meta.id}</div>
                <div>N° devis</div>
              </div>
              <div>
                <div className="font-bold">{meta.affaire}</div>
                <div>N° affaire</div>
              </div>
              <div>
                <div className="font-bold">{meta.date_label}</div>
                <div>Date</div>
              </div>
            </div>
          </div>
          <div className="flex flex-col items-center justify-center px-2 text-center text-[9px] font-bold leading-snug">
            <div>{meta.chantier}</div>
            <div className="mt-1 font-normal text-[#333]">{meta.client}</div>
            <div className="mt-1 font-normal text-[#555]">{meta.commune}</div>
          </div>
        </header>

        <div className="mt-0 grid grid-cols-[28mm_1fr] border-x border-b border-black text-[8px]">
          <div className="border-r border-black px-1.5 py-1 font-bold">Laboratoire :</div>
          <div className="px-1.5 py-1 text-center">
            Laboratoire Pont-du-Château (AUV) — Avenue de l’Europe ZA du Petit-Champ, 63430 Pont-du-Château
          </div>
        </div>

        <section className="border-x border-b border-black px-2 py-2">
          <h2 className="mb-1 text-[9px] font-bold">
            1/ <span className="underline">RENSEIGNEMENTS & PROGRAMME</span>
          </h2>
          <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 text-[8.5px]">
            <div><span className="inline-block w-[32mm]">Client :</span><strong>{meta.client}</strong></div>
            <div><span className="inline-block w-[32mm]">Demande :</span><strong>{meta.demande}</strong></div>
            <div><span className="inline-block w-[32mm]">Chantier :</span><strong>{meta.chantier}</strong></div>
            <div><span className="inline-block w-[32mm]">Validité :</span><strong>{meta.validite}</strong></div>
            <div><span className="inline-block w-[32mm]">Mission :</span><strong>{meta.mission} ({meta.norme})</strong></div>
            <div><span className="inline-block w-[32mm]">Délai :</span><strong>{meta.delai_jours} jours</strong></div>
            <div><span className="inline-block w-[32mm]">Sondages :</span><strong>{meta.nb_sondages || '—'} — {meta.type_sondages}</strong></div>
            <div><span className="inline-block w-[32mm]">Profondeur :</span><strong>{meta.profondeur_m ? `${meta.profondeur_m} m` : '—'}</strong></div>
            <div className="col-span-2"><span className="inline-block w-[32mm]">Objet :</span><strong>{meta.objet}</strong></div>
            <div className="col-span-2"><span className="inline-block w-[32mm]">Livrables :</span><strong>{meta.livrables}</strong></div>
            <div className="col-span-2"><span className="inline-block w-[32mm]">Accès :</span><strong>{meta.acces}</strong></div>
          </div>
        </section>

        {terrain.length ? <PdfLinesBlock number="2" title="SONDAGES & ESSAIS IN SITU" rows={terrain} /> : null}
        {ingenierie.length ? <PdfLinesBlock number="3" title="INGENIERIE & RAPPORT" rows={ingenierie} /> : null}
        {essais.length ? <PdfLinesBlock number="4" title="ESSAIS LABORATOIRE" rows={essais} /> : null}

        <section className="grid grid-cols-[1fr_55mm] border-x border-b border-black">
          <div className="border-r border-black px-2 py-2 text-[8px] leading-relaxed">
            <div className="font-bold underline">Conditions</div>
            <p className="mt-1">
              Devis valable 30 jours. Prix HT, TVA en sus. Quantités d’essais ajustables selon le
              programme réellement réalisé. Mission classée selon {meta.norme}.
            </p>
          </div>
          <div className="px-2 py-2 text-[9px]">
            <div className="flex justify-between py-0.5"><span>Total HT</span><strong>{eur(ht)}</strong></div>
            <div className="flex justify-between py-0.5"><span>TVA 20 %</span><strong>{eur(tva)}</strong></div>
            <div className="mt-1 flex justify-between border-t border-black pt-1 text-[10px] font-black">
              <span>Total TTC</span><span>{eur(ttc)}</span>
            </div>
          </div>
        </section>

        <section className="grid grid-cols-2 border-x border-b border-black text-[8px]">
          <div className="border-r border-black px-2 py-2">
            <div className="font-bold underline">Bon pour accord client</div>
            <div className="mt-6 text-[#666]">Date / Signature / Cachet</div>
          </div>
          <div className="px-2 py-2">
            <div className="font-bold underline">Émetteur</div>
            <div className="mt-2">Laboratoire RST — NGE</div>
            <div>COSTA PEREIRA Marco</div>
            <div className="text-[#666]">Référent technique</div>
          </div>
        </section>

        <footer className="mt-2 text-right text-[7px] text-[#444]">DG-Q / DEVIS LABO — {meta.id} — {meta.mission}</footer>
      </article>
    </div>
  )
}

function PdfLinesBlock({ number, title, rows }) {
  const sub = rows.reduce((sum, row) => sum + lineTotal(row), 0)
  return (
    <section className="border-x border-b border-black">
      <h2 className="border-b border-black px-2 py-1 text-[9px] font-bold">
        {number}/ <span className="underline">{title}</span>
      </h2>
      <table className="w-full border-collapse text-[8px]">
        <thead>
          <tr className="bg-[#f3f4f6]">
            {['Code', 'Désignation', 'Qté', 'Unité', 'PU HT', 'Total HT'].map((h) => (
              <th key={h} className="border-b border-black px-1.5 py-1 text-left font-bold">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td className="border-b border-black/40 px-1.5 py-0.5 font-mono">{row.code}</td>
              <td className="border-b border-black/40 px-1.5 py-0.5">{row.designation}</td>
              <td className="border-b border-black/40 px-1.5 py-0.5 text-center">{row.qte}</td>
              <td className="border-b border-black/40 px-1.5 py-0.5">{row.unite}</td>
              <td className="border-b border-black/40 px-1.5 py-0.5 text-right">{eur(row.pu_ht)}</td>
              <td className="border-b border-black/40 px-1.5 py-0.5 text-right font-semibold">{eur(lineTotal(row))}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={5} className="px-1.5 py-1 text-right font-bold">Sous-total {title}</td>
            <td className="px-1.5 py-1 text-right font-black">{eur(sub)}</td>
          </tr>
        </tbody>
      </table>
    </section>
  )
}

export default function DevisMockupPage() {
  const [view, setView] = useState('liste')
  const [selectedId, setSelectedId] = useState('2026-RA-DV0042')

  return (
    <FichePageShell>
      <FicheMain className="space-y-4">
        <DashboardHero
          eyebrow="Mockup · Commercial / Labo"
          title="Devis"
          subtitle="Réf. 2026-RA-DVxxxx — missions NF P 94-500, programme comparable (sondages / profondeur / essais), catalogue tarifs, PDF A4."
          aside={(
            <Link
              to="/tools"
              className="rounded-lg border border-white/25 bg-white/10 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-white/15"
            >
              Retour outils
            </Link>
          )}
        />

        <div className="rounded-xl border border-[#efd36b] bg-[#fffdf2] px-4 py-2 text-[12px] text-[#7a5b12]">
          Mockup — pas branché API. Inspiré des grilles de comparaison devis géotech : mission, nb/type/profondeur sondages, essais labo, livrables.
        </div>

        <ViewTabs view={view} onChange={setView} />

        {view === 'liste' ? (
          <ListeView
            selectedId={selectedId}
            onSelect={setSelectedId}
            onOpenFiche={(id) => {
              if (id) setSelectedId(id)
              setView('fiche')
            }}
            onShowPdf={(id) => {
              if (id) setSelectedId(id)
              setView('pdf')
            }}
          />
        ) : null}
        {view === 'fiche' ? (
          <FicheView
            devisId={selectedId}
            onShowPdf={() => setView('pdf')}
            onBackListe={() => setView('liste')}
          />
        ) : null}
        {view === 'tarifs' ? <TarifsView /> : null}
        {view === 'pdf' ? <DevisPdfPreview devisId={selectedId} /> : null}
      </FicheMain>
    </FichePageShell>
  )
}
