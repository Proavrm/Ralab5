"""Catalogue technique initial du référentiel FTP.

Source versionnée des familles, catégories et paramètres de référence.
Le chargement en base est reproductible et non destructif : un code déjà
présent conserve sa signification. Ce socle n'est pas exhaustif et ne fixe
aucun seuil normatif.

L'origine recyclée est un attribut du produit, indépendant de sa famille.
Une même grandeur n'est déclarée qu'une fois. Les symboles identiques qui
ne désignent pas la même grandeur restent des paramètres distincts.
Aucune conversion n'est déclarée ici.
"""
from __future__ import annotations

import re
import unicodedata

NOTE = "Catalogue initial non exhaustif. Aucun seuil normatif n'est défini."

_DOCUMENTARY = (
    re.compile(r"^date( d)? etude$"),
    re.compile(r"^norme produit$"),
    re.compile(r"^niveau$"),
    re.compile(r"^n(umero|o)? dossier$"),
    re.compile(r"^n(umero|o)? etude$"),
    re.compile(r"^poste client$"),
    re.compile(r"^n(umero|o)? automate$"),
    re.compile(r"^classification$"),
    re.compile(r"^code a ang"),
    re.compile(r"^article\b"),
    re.compile(r"^reference nf"),
    re.compile(r"^nf p\b"),
    re.compile(r"^granularite$"),
    re.compile(r"^nature petrographique$"),
    re.compile(r"^origine du materiau$"),
    re.compile(r"^lieu de prelevement$"),
    re.compile(r"^domaine d emploi$"),
    re.compile(r"^date d emission$"),
    re.compile(r"^engagement du producteur$"),
    re.compile(r"^controle de fabrication$"),
    re.compile(r"^version\b"),
    re.compile(r"^societe$"),
    re.compile(r"^producteur$"),
    re.compile(r"^client$"),
    re.compile(r"^codification"),
    re.compile(r"^periode\b"),
    re.compile(r"categorie$"),
    re.compile(r"^(matrice|apparence|couleur)$"),
    re.compile(r"^type de stock$"),
    re.compile(r"^nombre de resultats$"),
    re.compile(r"^mode d elaboration$"),
    re.compile(r"^protection\b"),
    re.compile(r"^quantite"),
)
_TEMPERATURE = re.compile(r"\s+a\s+\d+(?:\s+\d+)?\s+c$")
_SUPERSCRIPTS = str.maketrans({"²": "2", "³": "3", "µ": "u", "μ": "u"})

ORIGINE_RECYCLEE = {
    "code": "origine_recyclee",
    "libelle": "Origine recyclée",
    "portee": "produit",
}

# Propositions de lecture uniquement. Elles ne sont jamais validées seules.
CORRESPONDANCES = (
    {"extrait": "enrobes", "famille": "bitumineux", "categorie": "enrobes"},
    {"extrait": "bitume", "famille": "bitumineux", "categorie": "bitumes"},
    {"extrait": "bitumes", "famille": "bitumineux", "categorie": "bitumes"},
    {"extrait": "emulsion", "famille": "bitumineux", "categorie": "emulsions"},
    {"extrait": "emulsions", "famille": "bitumineux", "categorie": "emulsions"},
    {"extrait": "granulats", "famille": "granulats", "categorie": "gravillons"},
    {"extrait": "sable", "famille": "granulats", "categorie": "sables"},
    {"extrait": "sols", "famille": "sols", "categorie": "sols_naturels"},
    {"extrait": "beton", "famille": "betons", "categorie": "betons"},
    {"extrait": "betons", "famille": "betons", "categorie": "betons"},
    {"extrait": "geotextile", "famille": "geosynthetiques", "categorie": "geotextiles"},
    {"extrait": "acier", "famille": "metaux", "categorie": "aciers"},
)

PROPOSITION = (
    {"code": "bitumineux", "libelle": "Matériaux bitumineux", "categories": (
        {"code": "enrobes", "libelle": "Enrobés"},
        {"code": "bitumes", "libelle": "Bitumes"},
        {"code": "bitumes_modifies", "libelle": "Bitumes modifiés"},
        {"code": "emulsions", "libelle": "Émulsions"},
        {"code": "agregats_enrobes", "libelle": "Agrégats d'enrobés"},
    )},
    {"code": "granulats", "libelle": "Granulats", "categories": (
        {"code": "sables", "libelle": "Sables"},
        {"code": "gravillons", "libelle": "Gravillons"},
        {"code": "graves", "libelle": "Graves"},
        {"code": "fillers", "libelle": "Fillers"},
    )},
    {"code": "liants_hydrauliques", "libelle": "Liants hydrauliques", "categories": (
        {"code": "ciments", "libelle": "Ciments"},
        {"code": "chaux", "libelle": "Chaux"},
        {"code": "liants_hydrauliques_routiers", "libelle": "Liants hydrauliques routiers"},
    )},
    {"code": "betons", "libelle": "Bétons et mortiers", "categories": (
        {"code": "betons", "libelle": "Bétons"},
        {"code": "mortiers", "libelle": "Mortiers"},
        {"code": "coulis", "libelle": "Coulis"},
    )},
    {"code": "sols", "libelle": "Sols", "categories": (
        {"code": "sols_naturels", "libelle": "Sols naturels"},
        {"code": "materiaux_terrassement", "libelle": "Matériaux de terrassement"},
    )},
    {"code": "materiaux_traites", "libelle": "Matériaux traités", "categories": (
        {"code": "sols_traites", "libelle": "Sols traités"},
        {"code": "graves_traitees", "libelle": "Graves traitées"},
    )},
    {"code": "geosynthetiques", "libelle": "Géosynthétiques", "categories": (
        {"code": "geotextiles", "libelle": "Géotextiles"},
        {"code": "geogrilles", "libelle": "Géogrilles"},
        {"code": "geomembranes", "libelle": "Géomembranes"},
        {"code": "geocomposites", "libelle": "Géocomposites"},
    )},
    {"code": "metaux", "libelle": "Métaux", "categories": (
        {"code": "aciers", "libelle": "Aciers"},
        {"code": "armatures", "libelle": "Armatures"},
        {"code": "autres_metaux", "libelle": "Autres métaux"},
    )},
    {"code": "materiaux_alternatifs", "libelle": "Matériaux alternatifs", "categories": (
        {"code": "machefers", "libelle": "Mâchefers"},
        {"code": "laitiers", "libelle": "Laitiers"},
        {"code": "autres_alternatifs", "libelle": "Autres matériaux alternatifs"},
    )},
    {"code": "produits_routiers", "libelle": "Produits et systèmes routiers", "categories": (
        {"code": "enduits_superficiels", "libelle": "Enduits superficiels"},
        {"code": "enrobes_coules_froid", "libelle": "Enrobés coulés à froid"},
        {"code": "produits_scellement", "libelle": "Produits de scellement"},
    )},
    {"code": "adjuvants", "libelle": "Adjuvants et additifs", "categories": (
        {"code": "adjuvants", "libelle": "Adjuvants"},
        {"code": "fibres", "libelle": "Fibres"},
        {"code": "additifs", "libelle": "Additifs"},
        {"code": "regenerants", "libelle": "Régénérants"},
    )},
)


def _p(code, libelle, type_donnee, unite, grandeur, familles, categories=(), synonymes=()):
    return {
        "code": code,
        "libelle": libelle,
        "type_donnee": type_donnee,
        "unite": unite,
        "grandeur": grandeur,
        "familles": familles,
        "categories": categories,
        "synonymes": synonymes,
    }


def synonym_label(synonym) -> str:
    if isinstance(synonym, (tuple, list)):
        return str(synonym[0])
    return str(synonym)


def synonym_method(synonym) -> str:
    if isinstance(synonym, (tuple, list)) and len(synonym) > 1:
        return str(synonym[1])
    return ""


def fold_label(value: str) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(character for character in text if unicodedata.category(character) != "Mn")
    text = text.replace("°", " ").replace("º", " ").lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def label_keys(label: str) -> list[str]:
    folded = fold_label(label)
    stripped = _TEMPERATURE.sub("", folded).strip()
    keys = []
    for item in (folded, stripped):
        if item and item not in keys:
            keys.append(item)
    return keys


def surface_symbol(label: str) -> str:
    """Ctc, Cc et Ctr restent identifiables lorsqu'ils partagent une catégorie."""
    folded = fold_label(label)
    match = re.search(r"\b(ctc|cc|ctr)\b", folded)
    if not match:
        return ""
    return {"ctc": "Ctc", "cc": "Cc", "ctr": "Ctr"}[match.group(1)]


def aggregate_symbol(label: str) -> str:
    raw = str(label or "")
    folded = fold_label(raw)
    if re.search(r"gel", folded) and re.search(r"wa\s*24|absorption", folded):
        return ""
    if re.search(r"pre\s*sech|rhop|\brho\s*p\b", folded) or re.search(r"ρ\s*p", raw, re.IGNORECASE):
        if re.search(r"\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente", folded):
            return ""
        return "masse_volumique_presechee"
    if re.search(r"\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente", folded):
        return ""
    if re.search(r"la\s*\+\s*mde|la\s+mde|lamde|los angeles\s*\+\s*micro", folded) or re.search(r"LA\s*\+\s*MDE", raw):
        return "los_angeles_micro_deval"
    if re.search(r"los angeles", folded) or folded == "la" or re.search(r"\bLA\b", raw):
        return "los_angeles"
    if re.search(r"micro[-\s]?deval", folded) or folded in {"mde", "m de"} or re.search(r"\bMDE\b|\bM\s+DE\b", raw):
        return "micro_deval"
    if re.search(r"polished stone|polissage accelere", folded) or folded == "psv" or re.search(r"\bPSV\b", raw):
        return "psv"
    if re.search(r"aplatissement", folded) or folded == "fi" or re.search(r"\bFI\b", raw):
        return "coefficient_aplatissement"
    if re.search(r"surfaces cassees", folded):
        return "surfaces_cassees"
    if folded in {"ctc", "cc", "ctr"} or re.search(r"\bCtc\b|\bCtr\b|\bCc\b", raw):
        return "categorie_surfaces_cassees"
    if re.search(r"bleu de methylene des fines", folded) or folded == "mbf" or re.search(r"\bMBf\b", raw):
        return "bleu_methylene_fines"
    if (re.search(r"bleu de methylene", folded) and not re.search(r"fines|vbs", folded)) or folded == "mb" or re.search(r"\bMB\b", raw):
        return "bleu_methylene"
    if re.search(r"valeur au bleu", folded) or folded == "vbs" or re.search(r"\bVBS\b", raw):
        return "valeur_bleu"
    if re.search(r"teneur en fines", folded) or folded in {"fines", "f"}:
        return "teneur_fines"
    if re.search(r"granulom", folded):
        return "granulometrie"
    if re.search(r"\bwa\s*24\b|absorption d.eau", folded):
        return "absorption_eau"
    if re.search(r"\bfriabil|\bfs\b", folded):
        return "friabilite_sable"
    if re.search(r"module de finesse|\bfm\b", folded):
        return "module_finesse"
    if re.search(r"\becs\b|ecoulement des sables|\bangularit", folded):
        return "angularite"
    return ""


def is_series_metadata(label: str) -> bool:
    """Une catégorie, un effectif ou une métadonnée n'est pas un paramètre d'essai."""
    folded = fold_label(label)
    if not folded:
        return False
    return bool(re.search(
        r"\bcategorie\b|nb de resultats|nombre de resultats|nombre de valeurs|nombre de preparations|nombre de lames|\beffectif\b",
        folded,
    ))


def characteristic_symbol(label: str) -> str:
    """Reconnaît le paramètre dans la caractéristique, pas dans le seul mot statistique."""
    raw = str(label or "")
    folded = fold_label(raw)
    if re.search(r"\bcategorie\b", folded):
        return ""
    if re.search(r"\bmvrg\b", folded):
        return "masse_volumique_reelle"
    if re.search(r"\bmvre\b", folded):
        return "masse_volumique_reelle_enrobe"
    if re.search(r"\bmvr\b", folded):
        return "masse_volumique_reelle"
    if re.search(r"\bmva\b", folded):
        return "masse_volumique_apparente"
    if re.search(r"\btl\b|teneur en liant", folded) or re.search(r"%\s*liant", raw, re.IGNORECASE):
        return "teneur_liant"
    if re.search(r"\bpene\b|penetrab", folded):
        return "penetrabilite"
    if re.search(r"\btba\b|bille et anneau", folded):
        return "temperature_ramollissement"
    if re.search(r"\bang\b", folded):
        return "angularite"
    return aggregate_symbol(raw)


def is_documentary_label(label: str) -> bool:
    folded = fold_label(label)
    return any(pattern.search(folded) for pattern in _DOCUMENTARY)


def unit_key(symbol: str) -> str:
    return str(symbol or "").strip().casefold().translate(_SUPERSCRIPTS).replace(" ", "")


def unit_known(symbol: str, units: set[str]) -> bool:
    text = str(symbol or "").strip()
    if not text or text in {"-", "—", "s.u.", "su"}:
        return True
    key = unit_key(text)
    known = {unit_key(item) for item in units if item}
    if key in known or key.replace("°", "") in {item.replace("°", "") for item in known}:
        return True
    equivalents = {"t/m3": "mg/m3", "tm3": "mg/m3"}
    if equivalents.get(key) in known:
        return True
    return key.startswith("%") and "%" in known


PARAMETRES = (
    _p("granulometrie", "Granulométrie", "serie", "%", "repartition_granulaire",
       ("bitumineux", "granulats", "sols", "materiaux_traites", "materiaux_alternatifs", "produits_routiers"),
       synonymes=("courbe granulométrique", "analyse granulométrique")),
    _p("teneur_liant", "Teneur en liant", "numerique", "%", "teneur_massique",
       ("bitumineux",), ("enrobes", "agregats_enrobes"),
       ("teneur en bitume", "Liant total", "TL min", "TL min (corrigée par α)")),
    _p("teneur_agregats_enrobes", "Teneur en agrégats d'enrobés", "numerique", "%", "teneur_massique_ae",
       ("bitumineux",), ("enrobes", "agregats_enrobes"), ("taux d'agrégats d'enrobés",)),
    _p("module_richesse", "Module de richesse", "numerique", "", "module_richesse",
       ("bitumineux",), ("enrobes",), ("Module de richesse K",)),
    _p("masse_volumique_reelle", "Masse volumique réelle", "numerique", "Mg/m3", "masse_volumique_reelle",
       ("bitumineux", "granulats", "materiaux_alternatifs"), synonymes=("MVRg",)),
    _p("masse_volumique_reelle_enrobe", "Masse volumique réelle de l'enrobé", "numerique", "Mg/m3", "masse_volumique_reelle_enrobe",
       ("bitumineux",), ("enrobes",), (("MVRe", ""), ("MVRe volumétrique", "Volumétrique"), ("MVRe calculée", "Calcul"))),
    _p("masse_volumique_apparente", "Masse volumique apparente", "numerique", "Mg/m3", "masse_volumique_apparente",
       ("bitumineux", "granulats", "betons", "materiaux_alternatifs"), synonymes=("MVA",)),
    _p("surface_specifique", "Surface spécifique", "numerique", "m²/kg", "surface_specifique",
       ("bitumineux",), ("enrobes",), ("Surface spécifique",)),
    _p("masse_volumique", "Masse volumique", "numerique", "Mg/m3", "masse_volumique",
       ("bitumineux", "liants_hydrauliques", "adjuvants"), ("bitumes", "bitumes_modifies", "emulsions")),
    _p("teneur_vides", "Teneur en vides", "numerique", "%", "teneur_vides", ("bitumineux",), ("enrobes",), ("vides",)),
    _p("vides_pcg", "Vides à la PCG", "numerique", "%", "vides_pcg", ("bitumineux",), ("enrobes",)),
    _p("resistance_ornierage", "Résistance à l'orniérage", "numerique", "%", "ornierage",
       ("bitumineux",), ("enrobes",), ("profondeur d'ornière",)),
    _p("sensibilite_eau_itsr", "Sensibilité à l'eau ITSR", "numerique", "%", "itsr", ("bitumineux",), ("enrobes",), ("ITSR",)),
    _p("resistance_traction_indirecte", "Résistance à la traction indirecte", "numerique", "kPa", "resistance_traction_indirecte",
       ("bitumineux",), ("enrobes",), ("ITS", "ITS_D", "ITS_W")),
    _p("rapport_immersion_compression", "Rapport immersion-compression", "numerique", "", "rapport_immersion_compression",
       ("bitumineux",), ("enrobes",), ("r/R", "i/C")),
    _p("module_rigidite", "Module de rigidité", "numerique", "MPa", "module_rigidite",
       ("bitumineux",), ("enrobes",), ("module complexe",)),
    _p("module_elasticite", "Module d'élasticité", "numerique", "MPa", "module_elasticite",
       ("betons", "materiaux_traites", "metaux"), synonymes=("module élastique",)),
    _p("deformation_fatigue_e6", "Déformation de fatigue ε6", "numerique", "µdef", "deformation_fatigue",
       ("bitumineux",), ("enrobes",), ("epsilon 6", "ε6")),
    _p("pente_fatigue", "Pente de fatigue", "numerique", "", "pente_fatigue", ("bitumineux",), ("enrobes",)),
    _p("temperature_fabrication", "Température de fabrication", "numerique", "°C", "temperature",
       ("bitumineux",), ("enrobes",)),
    _p("temperature_compactage", "Température de compactage", "numerique", "°C", "temperature_compactage",
       ("bitumineux",), ("enrobes",)),
    _p("epaisseur_utilisation", "Épaisseur d'utilisation", "intervalle", "cm", "epaisseur",
       ("bitumineux", "produits_routiers"), ("enrobes",)),
    _p("penetrabilite", "Pénétrabilité", "numerique", "1/10 mm", "penetrabilite",
       ("bitumineux",), ("bitumes", "bitumes_modifies"), ("pénétration", "penetration")),
    _p("penetrabilite_residuelle", "Pénétrabilité résiduelle", "numerique", "1/10 mm", "penetrabilite_residuelle",
       ("bitumineux",), ("bitumes", "bitumes_modifies")),
    _p("temperature_ramollissement", "Température de ramollissement", "numerique", "°C", "temperature_ramollissement",
       ("bitumineux",), ("bitumes", "bitumes_modifies"), ("bille et anneau", "TBA")),
    _p("viscosite_dynamique", "Viscosité dynamique", "numerique", "Pa·s", "viscosite_dynamique",
       ("bitumineux",), ("bitumes", "bitumes_modifies", "emulsions")),
    _p("viscosite_cinematique", "Viscosité cinématique", "numerique", "mm2/s", "viscosite_cinematique",
       ("bitumineux",), ("bitumes", "emulsions")),
    _p("point_fragilite_fraass", "Point de fragilité Fraass", "numerique", "°C", "temperature_fraass",
       ("bitumineux",), ("bitumes", "bitumes_modifies"), ("Fraass",)),
    _p("point_eclair", "Point d'éclair", "numerique", "°C", "temperature_eclair", ("bitumineux",), ("bitumes",)),
    _p("retour_elastique", "Retour élastique", "numerique", "%", "retour_elastique",
       ("bitumineux",), ("bitumes_modifies",)),
    _p("teneur_liant_residuel", "Teneur en liant résiduel", "numerique", "%", "teneur_liant_residuel",
       ("bitumineux",), ("emulsions",)),
    _p("indice_rupture", "Indice de rupture", "numerique", "", "indice_rupture", ("bitumineux",), ("emulsions",)),
    _p("polarite", "Polarité", "classification", "", "polarite", ("bitumineux",), ("emulsions",)),
    _p("stabilite_stockage", "Stabilité au stockage", "numerique", "°C", "stabilite_stockage",
       ("bitumineux",), ("bitumes_modifies", "emulsions")),
    _p("variation_masse_vieillissement", "Variation de masse après vieillissement", "numerique", "%", "variation_masse",
       ("bitumineux",), ("bitumes", "bitumes_modifies")),
    _p("teneur_fines", "Teneur en fines", "numerique", "%", "teneur_fines",
       ("granulats", "bitumineux", "sols"), ("agregats_enrobes",)),
    _p("los_angeles", "Coefficient Los Angeles", "numerique", "", "los_angeles",
       ("granulats", "bitumineux", "materiaux_alternatifs"), ("agregats_enrobes",), synonymes=("LA",)),
    _p("micro_deval", "Coefficient micro-Deval", "numerique", "", "micro_deval",
       ("granulats", "bitumineux", "materiaux_alternatifs"), ("agregats_enrobes",), synonymes=("MDE", "micro-Deval")),
    _p("los_angeles_micro_deval", "LA + MDE", "numerique", "", "los_angeles_micro_deval",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("LA+MDE", "LA + MDE")),
    _p("psv", "Polished Stone Value", "numerique", "", "psv",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("PSV", "coefficient de polissage accéléré")),
    _p("coefficient_aplatissement", "Coefficient d'aplatissement", "numerique", "", "aplatissement",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("FI", "coefficient d'aplatissement")),
    _p("equivalent_sable", "Équivalent de sable", "numerique", "", "equivalent_sable", ("granulats", "sols"), synonymes=("ES",)),
    _p("valeur_bleu", "Valeur au bleu de méthylène", "numerique", "g/kg", "valeur_bleu",
       ("granulats", "sols"), synonymes=("VBS",)),
    _p("bleu_methylene", "Bleu de méthylène MB", "numerique", "g/kg", "bleu_methylene",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("MB",)),
    _p("bleu_methylene_fines", "Bleu de méthylène des fines MBf", "numerique", "g/kg", "bleu_methylene_fines",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("MBf", "MBF")),
    _p("absorption_eau", "Absorption d'eau", "numerique", "%", "absorption_eau",
       ("granulats", "bitumineux", "betons"), ("agregats_enrobes",), synonymes=("WA24", "WA 24")),
    _p("friabilite_sable", "Friabilité des sables", "numerique", "", "friabilite",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("FS", "Friabilité")),
    _p("module_finesse", "Module de finesse", "numerique", "", "module_finesse",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("FM",)),
    _p("masse_volumique_presechee", "Masse volumique préséchée", "numerique", "g/cm3", "masse_volumique_presechee",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("ρp", "masse volumique pré séchée")),
    _p("resistance_gel_degel", "Résistance au gel-dégel", "numerique", "%", "gel_degel", ("granulats",)),
    _p("chlorures", "Teneur en chlorures", "numerique", "%", "chlorures", ("granulats", "betons", "materiaux_alternatifs")),
    _p("sulfates", "Teneur en sulfates", "numerique", "%", "sulfates", ("granulats", "materiaux_alternatifs")),
    _p("angularite", "Angularité", "numerique", "s", "angularite",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("Ecs", "Ecoulement des sables")),
    _p("surfaces_cassees", "Pourcentage de surfaces cassées", "numerique", "%", "surfaces_cassees",
       ("granulats", "bitumineux"), ("agregats_enrobes",)),
    _p("categorie_surfaces_cassees", "Catégorie de surfaces cassées", "classification", "", "surfaces_cassees",
       ("granulats", "bitumineux"), ("agregats_enrobes",), synonymes=("Ctc", "Cc", "Ctr")),
    _p("classification_gtr", "Classification GTR", "classification", "", "classification_gtr", ("sols", "materiaux_traites"),
       synonymes=("classe GTR",)),
    _p("dmax", "Diamètre maximal Dmax", "numerique", "mm", "dmax", ("sols", "granulats", "bitumineux")),
    _p("teneur_eau", "Teneur en eau", "numerique", "%", "teneur_eau",
       ("sols", "materiaux_traites", "betons", "materiaux_alternatifs"), synonymes=("w",)),
    _p("limite_liquidite", "Limite de liquidité", "numerique", "%", "limite_atterberg", ("sols",), synonymes=("WL", "limite de liquidité")),
    _p("limite_plasticite", "Limite de plasticité", "numerique", "%", "limite_plasticite", ("sols",), synonymes=("WP",)),
    _p("indice_plasticite", "Indice de plasticité", "numerique", "%", "indice_plasticite", ("sols",), synonymes=("IP",)),
    _p("limite_retrait", "Limite de retrait", "numerique", "%", "limite_retrait", ("sols",)),
    _p("masse_volumique_proctor_normal", "Masse volumique sèche à l'OPN", "numerique", "Mg/m3", "proctor_normal",
       ("sols", "materiaux_traites"), synonymes=("Proctor normal",)),
    _p("teneur_eau_proctor_normal", "Teneur en eau à l'OPN", "numerique", "%", "teneur_eau_opn", ("sols", "materiaux_traites")),
    _p("masse_volumique_proctor_modifie", "Masse volumique sèche à l'OPM", "numerique", "Mg/m3", "proctor_modifie",
       ("sols", "materiaux_traites"), synonymes=("Proctor modifié",)),
    _p("teneur_eau_proctor_modifie", "Teneur en eau à l'OPM", "numerique", "%", "teneur_eau_opm", ("sols", "materiaux_traites")),
    _p("indice_portant", "Indice portant immédiat", "numerique", "", "indice_portant",
       ("sols", "materiaux_traites"), synonymes=("IPI",)),
    _p("cbr_immediat", "CBR immédiat", "numerique", "", "cbr_immediat", ("sols",), synonymes=("CBR",)),
    _p("cbr_immersion", "CBR après immersion", "numerique", "", "cbr_immersion", ("sols",)),
    _p("gonflement", "Gonflement", "numerique", "%", "gonflement", ("sols",)),
    _p("cohesion", "Cohésion", "numerique", "kPa", "cohesion", ("sols",)),
    _p("angle_frottement", "Angle de frottement interne", "numerique", "°", "angle_frottement", ("sols",), synonymes=("φ",)),
    _p("permeabilite", "Perméabilité", "numerique", "m/s", "permeabilite", ("sols", "materiaux_alternatifs")),
    _p("fragmentabilite", "Fragmentabilité", "numerique", "", "fragmentabilite", ("sols",)),
    _p("degradabilite", "Dégradabilité", "numerique", "", "degradabilite", ("sols",)),
    _p("matieres_organiques", "Teneur en matières organiques", "numerique", "%", "matieres_organiques",
       ("sols", "materiaux_alternatifs")),
    _p("profil_hydrique", "Profil hydrique", "texte", "", "profil_hydrique", ("sols",)),
    _p("affaissement", "Affaissement", "numerique", "mm", "affaissement", ("betons",), ("betons", "mortiers", "coulis"), ("slump",)),
    _p("resistance_compression", "Résistance en compression", "numerique", "MPa", "resistance_compression",
       ("liants_hydrauliques", "betons", "materiaux_traites"), synonymes=("Rc",)),
    _p("resistance_traction", "Résistance à la traction", "numerique", "MPa", "resistance_traction",
       ("betons", "liants_hydrauliques", "metaux"), synonymes=("Rt",)),
    _p("resistance_traction_lineique", "Résistance à la traction linéique", "numerique", "kN/m", "resistance_traction_lineique",
       ("geosynthetiques",), synonymes=("résistance en traction",)),
    _p("teneur_air", "Teneur en air", "numerique", "%", "teneur_air", ("betons",)),
    _p("rapport_eau_liant", "Rapport eau/liant", "numerique", "", "rapport_eau_liant", ("betons", "materiaux_traites")),
    _p("temps_prise", "Temps de prise", "numerique", "min", "temps_prise", ("liants_hydrauliques", "betons")),
    _p("finesse_blaine", "Finesse Blaine", "numerique", "cm2/g", "finesse_blaine", ("liants_hydrauliques",), ("ciments",)),
    _p("stabilite_volume", "Stabilité de volume", "numerique", "mm", "stabilite_volume", ("liants_hydrauliques",)),
    _p("dosage_liant", "Dosage en liant", "numerique", "%", "dosage_liant", ("materiaux_traites",)),
    _p("dosage_liant_surfacique", "Dosage surfacique en liant", "numerique", "kg/m2", "dosage_surfacique",
       ("produits_routiers",), ("enduits_superficiels", "enrobes_coules_froid")),
    _p("allongement_rupture", "Allongement à la rupture", "numerique", "%", "allongement", ("geosynthetiques", "metaux")),
    _p("ouverture_filtration", "Ouverture de filtration", "numerique", "µm", "ouverture_filtration", ("geosynthetiques",), synonymes=("O90",)),
    _p("permittivite", "Permittivité", "numerique", "s-1", "permittivite", ("geosynthetiques",)),
    _p("resistance_poinconnement", "Résistance au poinçonnement", "numerique", "kN", "poinconnement", ("geosynthetiques",)),
    _p("limite_elasticite", "Limite d'élasticité", "numerique", "MPa", "limite_elasticite", ("metaux",), synonymes=("Re",)),
    _p("teneur_imbrules", "Teneur en imbrûlés", "numerique", "%", "teneur_imbrules", ("materiaux_alternatifs",), ("machefers",)),
    _p("temps_rupture", "Temps de rupture", "numerique", "s", "temps_rupture", ("bitumineux",), ("emulsions",)),
    _p("dosage_adjuvant", "Dosage en adjuvant", "numerique", "%", "dosage_adjuvant", ("adjuvants", "betons")),
    _p("extrait_sec", "Extrait sec", "numerique", "%", "extrait_sec", ("adjuvants", "bitumineux"), ("emulsions", "adjuvants")),
    _p("ph", "pH", "numerique", "", "ph", ("adjuvants", "materiaux_alternatifs")),
)


def familles() -> tuple[str, ...]:
    return tuple(item["code"] for item in PROPOSITION)


def categories() -> tuple[dict, ...]:
    found = []
    for family in PROPOSITION:
        for category in family["categories"]:
            found.append({"famille": family["code"], **category})
    return tuple(found)


def parametres() -> tuple[dict, ...]:
    return PARAMETRES
