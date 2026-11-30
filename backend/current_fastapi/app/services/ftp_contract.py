"""Contrat unique ralab5.ftp.import.v2, partagé par le prompt et le contrôle."""
from __future__ import annotations

import json

PROMPT_VERSION = "ralab5.ftp.prompt.v1"
SCHEMA_VERSION = "ralab5.ftp.import.v2"

NATURES = ("mesure", "exigence", "minimale", "maximale", "nominale", "information")
TYPES = ("numerique", "texte", "classification", "booleen", "intervalle")
PRESENCES = ("connue", "absente", "inconnue")
NUMERIC_OPERATORS = ("egal", "superieur", "superieur_egal", "inferieur", "inferieur_egal")
OPERATORS = NUMERIC_OPERATORS + ("intervalle",)
SERIES_FAMILIES = ("granulometrie", "composition", "pcg", "module", "fatigue", "ornierage", "autre")
ABSENT_VALUE_FIELDS = ("valeur", "valeur_min", "valeur_max", "valeur_texte", "valeur_bool")

DOCUMENT_FIELDS = (
    ("revision_id", "entier", "obligatoire, identique à la révision active"),
    ("nom_original", "texte", "obligatoire, identique au document actif"),
    ("empreinte_sha256", "texte", "obligatoire, recopier la valeur fournie par RaLab"),
    ("famille_code", "texte ou null", "facultatif"),
    ("indice", "texte ou null", "facultatif"),
    ("date_emission", "texte ou null", "facultatif"),
)
PRODUCT_FIELDS = (
    ("temp_id", "texte", "obligatoire, unique dans produits"),
    ("designation", "texte", "obligatoire"),
    ("reference", "texte", "facultatif, chaîne vide si absente"),
    ("famille_code", "texte ou null", "facultatif"),
    ("categorie", "texte ou null", "facultatif"),
    ("fabricant", "texte ou null", "facultatif"),
    ("fournisseur", "texte ou null", "facultatif"),
    ("sites", "liste de textes", "obligatoire, éventuellement vide"),
    ("domaines_emploi", "liste de textes", "obligatoire, éventuellement vide"),
    ("formulations", "liste d'objets", "obligatoire, éventuellement vide"),
)
FORMULATION_FIELDS = (
    ("temp_id", "texte", "obligatoire, unique dans le produit"),
    ("designation", "texte", "obligatoire"),
    ("laboratoire_formulateur", "texte ou null", "facultatif, distinct du laboratoire d'essai"),
    ("sites", "liste de textes", "obligatoire, éventuellement vide"),
)
VALUE_FIELDS = (
    ("produit_temp_id", "texte", "obligatoire, temp_id d'un produit"),
    ("formulation_temp_id", "texte ou null", "facultatif, temp_id d'une formulation du produit"),
    ("parametre_code", "texte", "facultatif si libelle est renseigné"),
    ("libelle", "texte", "obligatoire si parametre_code est vide"),
    ("nature", "énumération", "obligatoire"),
    ("type_donnee", "énumération", "obligatoire"),
    ("presence", "énumération", "obligatoire"),
    ("operateur", "énumération ou null", "null si presence vaut absente ou inconnue"),
    ("valeur", "nombre ou null", "seule valeur d'un type numerique connu"),
    ("valeur_min", "nombre ou null", "borne basse d'un intervalle"),
    ("valeur_max", "nombre ou null", "borne haute d'un intervalle"),
    ("valeur_texte", "texte ou null", "seule valeur d'un texte ou d'une classification"),
    ("valeur_bool", "booléen ou null", "seule valeur d'un booléen"),
    ("unite_originale", "texte", "unité écrite dans le document, chaîne vide si absente"),
    ("conditions", "liste d'objets", "obligatoire, éventuellement vide"),
    ("methode", "texte", "facultatif, chaîne vide si absente"),
    ("norme", "texte", "facultatif, chaîne vide si absente"),
    ("page", "entier ou null", "facultatif, entier supérieur ou égal à 1"),
    ("emplacement", "texte", "facultatif, chaîne vide si absent"),
)
CONDITION_FIELDS = (
    ("libelle", "texte", "obligatoire"),
    ("valeur", "texte", "obligatoire"),
    ("unite", "texte", "facultatif, chaîne vide si absente"),
)
SERIES_FIELDS = (
    ("temp_id", "texte", "obligatoire"),
    ("famille_serie", "énumération", "obligatoire"),
    ("libelle", "texte", "facultatif, chaîne vide si absent"),
    ("methode", "texte", "facultatif, chaîne vide si absente"),
    ("norme", "texte", "facultatif, chaîne vide si absente"),
    ("axes", "liste d'objets", "obligatoire, éventuellement vide"),
    ("points", "liste d'objets", "obligatoire, éventuellement vide"),
)
AXIS_FIELDS = (
    ("nom", "texte", "obligatoire"),
    ("unite", "texte", "facultatif, chaîne vide si absente"),
)
POINT_FIELDS = VALUE_FIELDS + (
    ("coordonnees", "objet", "obligatoire, non vide"),
)
LAB_FIELDS = (
    ("nom", "texte", "obligatoire"),
    ("portee", "énumération", "obligatoire, seule valeur essai"),
)
CONTRADICTION_FIELDS = (
    ("sujet", "texte", "obligatoire"),
    ("detail", "texte", "obligatoire"),
)
ROOT_FIELDS = (
    ("schema_version", "texte", "obligatoire, ralab5.ftp.import.v2"),
    ("prompt_version", "texte", "obligatoire, ralab5.ftp.prompt.v1"),
    ("document", "objet", "obligatoire"),
    ("produits", "liste d'objets", "obligatoire"),
    ("resultats", "liste d'objets", "obligatoire"),
    ("series", "liste d'objets", "obligatoire"),
    ("laboratoires_essais", "liste d'objets", "obligatoire"),
    ("auteurs", "liste de textes", "obligatoire, éventuellement vide"),
    ("organisations_emettrices", "liste de textes", "obligatoire, éventuellement vide"),
    ("avertissements", "liste de textes", "obligatoire, éventuellement vide"),
    ("contradictions", "liste d'objets", "obligatoire, éventuellement vide"),
)


def _keys(fields: tuple) -> frozenset:
    return frozenset(name for name, _kind, _note in fields)


DOCUMENT_KEYS = _keys(DOCUMENT_FIELDS)
PRODUCT_KEYS = _keys(PRODUCT_FIELDS)
FORMULATION_KEYS = _keys(FORMULATION_FIELDS)
VALUE_KEYS = _keys(VALUE_FIELDS)
CONDITION_KEYS = _keys(CONDITION_FIELDS)
SERIES_KEYS = _keys(SERIES_FIELDS)
AXIS_KEYS = _keys(AXIS_FIELDS)
POINT_KEYS = _keys(POINT_FIELDS)
LAB_KEYS = _keys(LAB_FIELDS)
CONTRADICTION_KEYS = _keys(CONTRADICTION_FIELDS)
ROOT_KEYS = _keys(ROOT_FIELDS)


def _join(values: tuple) -> str:
    return ", ".join(values)


def _field_lines(fields: tuple) -> str:
    return "\n".join(f"- {name} ({kind}) : {note}." for name, kind, note in fields)


def _result(**overrides) -> dict:
    base = {
        "produit_temp_id": "P1",
        "formulation_temp_id": None,
        "parametre_code": "",
        "libelle": "Libellé du document",
        "nature": "mesure",
        "type_donnee": "numerique",
        "presence": "connue",
        "operateur": "egal",
        "valeur": 42,
        "valeur_min": None,
        "valeur_max": None,
        "valeur_texte": None,
        "valeur_bool": None,
        "unite_originale": "",
        "conditions": [{"libelle": "température", "valeur": "25", "unite": "°C"}],
        "methode": "",
        "norme": "",
        "page": 1,
        "emplacement": "",
    }
    base.update(overrides)
    return {name: base[name] for name, _kind, _note in VALUE_FIELDS}


def result_examples() -> dict[str, dict]:
    return {
        "numerique": _result(),
        "texte": _result(
            type_donnee="texte", operateur="egal", valeur=None, valeur_texte="BBSG",
            conditions=[],
        ),
        "classification": _result(
            type_donnee="classification", operateur="egal", valeur=None, valeur_texte="classe 2",
            conditions=[],
        ),
        "booleen": _result(
            type_donnee="booleen", operateur="egal", valeur=None, valeur_bool=True,
            unite_originale="", conditions=[],
        ),
        "intervalle": _result(
            type_donnee="intervalle", operateur="intervalle", valeur=None,
            valeur_min=20, valeur_max=30, conditions=[],
        ),
        "absente": _result(
            presence="absente", operateur=None, valeur=None, unite_originale="", conditions=[],
        ),
        "inconnue": _result(
            presence="inconnue", operateur=None, valeur=None, unite_originale="", conditions=[],
            page=None,
        ),
    }


def series_example() -> dict:
    point = _result(libelle="Passant", valeur=85, unite_originale="%", conditions=[])
    point["coordonnees"] = {"tamis": 10}
    return {
        "temp_id": "S1",
        "famille_serie": "granulometrie",
        "libelle": "Passants",
        "methode": "",
        "norme": "",
        "axes": [{"nom": "tamis", "unite": "mm"}],
        "points": [point],
    }


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def contract_document() -> str:
    examples = result_examples()
    model = {
        "schema_version": SCHEMA_VERSION,
        "prompt_version": PROMPT_VERSION,
        "document": {
            "revision_id": 0,
            "nom_original": "",
            "empreinte_sha256": "",
            "famille_code": None,
            "indice": None,
            "date_emission": None,
        },
        "produits": [{
            "temp_id": "P1",
            "designation": "",
            "reference": "",
            "famille_code": None,
            "categorie": None,
            "fabricant": None,
            "fournisseur": None,
            "sites": [],
            "domaines_emploi": [],
            "formulations": [{
                "temp_id": "F1",
                "designation": "",
                "laboratoire_formulateur": None,
                "sites": [],
            }],
        }],
        "resultats": [examples["numerique"]],
        "series": [series_example()],
        "laboratoires_essais": [{"nom": "", "portee": "essai"}],
        "auteurs": [],
        "organisations_emettrices": [],
        "avertissements": [],
        "contradictions": [{"sujet": "", "detail": ""}],
    }
    example_blocks = "\n\n".join(
        f"EXEMPLE {name}\n{_dump(example)}" for name, example in examples.items()
    )
    return "\n\n".join([
        f"CONTRAT {SCHEMA_VERSION}",
        "Tous les champs du modèle sont présents. Une information facultative s'écrit null ou par une liste vide. Elle ne s'écrit pas en omettant le champ. N'ajoute aucun champ.",
        "RACINE\n" + _field_lines(ROOT_FIELDS),
        "DOCUMENT\n" + _field_lines(DOCUMENT_FIELDS),
        "PRODUIT\n" + _field_lines(PRODUCT_FIELDS),
        "FORMULATION\n" + _field_lines(FORMULATION_FIELDS),
        "RÉSULTAT\n" + _field_lines(VALUE_FIELDS),
        "CONDITION DE MESURE\n" + _field_lines(CONDITION_FIELDS),
        "SÉRIE\n" + _field_lines(SERIES_FIELDS),
        "AXE\n" + _field_lines(AXIS_FIELDS),
        "POINT DE SÉRIE\n" + _field_lines(POINT_FIELDS),
        "Les clés de coordonnees portent le nom des axes. Chaque valeur est un nombre ou un texte. Une coordonnée nulle, booléenne, objet ou liste est refusée. Un point sans coordonnée est refusé.",
        "LABORATOIRE D'ESSAI\n" + _field_lines(LAB_FIELDS),
        "CONTRADICTION\n" + _field_lines(CONTRADICTION_FIELDS),
        "ÉNUMÉRATIONS AUTORISÉES",
        f"- nature : {_join(NATURES)}.",
        f"- type_donnee : {_join(TYPES)}.",
        f"- presence : {_join(PRESENCES)}.",
        f"- operateur, liste exhaustive : {_join(OPERATORS)}.",
        f"- operateur d'un numerique connu : {_join(NUMERIC_OPERATORS)}.",
        "- operateur d'un intervalle : intervalle.",
        "- operateur d'un texte, d'une classification ou d'un booleen : egal.",
        f"- famille_serie : {_join(SERIES_FAMILIES)}.",
        "- portee : essai.",
        "VALEURS CONNUES",
        "Une presence connue de type numerique porte operateur parmi la liste numérique, une valeur numérique, et valeur_min, valeur_max, valeur_texte, valeur_bool à null.",
        "Une presence connue de type intervalle porte operateur intervalle, valeur_min et valeur_max numériques avec valeur_min inférieure ou égale à valeur_max, et valeur, valeur_texte, valeur_bool à null.",
        "Une presence connue de type booleen porte operateur egal, valeur_bool vrai ou faux, et les autres champs de valeur à null.",
        "Une presence connue de type texte ou classification porte operateur egal, valeur_texte non vide, et les autres champs de valeur à null.",
        "VALEURS ABSENTES OU INCONNUES",
        "Si presence vaut absente ou inconnue, operateur est null. valeur, valeur_min, valeur_max, valeur_texte et valeur_bool sont null. Zéro ne remplace pas une absence.",
        "MODÈLE JSON",
        _dump(model),
        example_blocks,
        "EXEMPLE SERIE\n" + _dump(series_example()),
    ])
