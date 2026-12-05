"""Importation d'un catalogue de production.

Le document original passe par le dépôt existant. Le PDF réutilise le
prompt documentaire : RaLab5 ne contacte pas Copilot. Excel est lu
localement. La validation crée ou rattache une FTP de base, sans
version publiée et sans disponibilité déduite.
"""
from __future__ import annotations

import json
import unicodedata
from io import BytesIO

from openpyxl import load_workbook

from app.services.ftp_annuaire import (
    _commit,
    _date,
    _event,
    _execute,
    _one,
    _rows,
    _text,
    catalogue_sheet,
    create_catalogue,
    link_document,
)
from app.services.ftp_catalogue import fold_label
from app.services.ftp_classification import ENROBE_TYPES
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_informations import expand_informations, group_for, information_entry

HEADER_FIELDS = {
    "code": "code",
    "code de production": "code",
    "code production": "code",
    "designation": "designation_produit",
    "designation du produit": "designation_produit",
    "appellation": "designation_produit",
    "appellation francaise": "appellation_francaise",
    "designation francaise": "appellation_francaise",
    "codification norme francaise": "appellation_francaise",
    "codification francaise": "appellation_francaise",
    "appellation europeenne": "appellation_europeenne",
    "designation europeenne": "appellation_europeenne",
    "codification norme europeenne": "appellation_europeenne",
    "codification europeenne": "appellation_europeenne",
    "designation commerciale": "designation_commerciale",
    "famille": "famille",
    "categorie": "categorie",
    "type": "type_produit",
    "type de produit": "type_produit",
    "type produit": "type_produit",
    "libelle documentaire": "libelle_documentaire",
    "groupe": "groupe",
    "gamme": "groupe",
    "groupe ou gamme": "groupe",
    "granularite": "granularite",
    "classe": "classe",
    "liant": "liant",
    "type de liant": "liant_type",
    "type et grade": "liant",
    "type et grade de liant": "liant",
    "grade": "liant_grade",
    "grade de liant": "liant_grade",
    "taux de recyclage": "taux_recyclage",
    "recyclage": "taux_recyclage",
    "taux recyclage": "taux_recyclage",
    "fraisat": "fraisat",
    "niveau": "niveau_etude",
    "niveau de formulation": "niveau_etude",
    "niveau d etude": "niveau_etude",
    "norme": "reference_normative",
    "reference normative": "reference_normative",
    "informations complementaires": "complement",
    "information complementaire": "complement",
    "complement": "complement",
    "site": "site",
    "site de production": "site",
    "centrale": "site",
}

JSON_FIELDS = {
    "code": "code",
    "designation": "designation_produit",
    "designation_produit": "designation_produit",
    "designation_du_produit": "designation_produit",
    "appellation": "designation_produit",
    "appellation_francaise": "appellation_francaise",
    "designation_francaise": "appellation_francaise",
    "codification_norme_francaise": "appellation_francaise",
    "codification_francaise": "appellation_francaise",
    "designation_nf": "appellation_francaise",
    "appellation_europeenne": "appellation_europeenne",
    "designation_europeenne": "appellation_europeenne",
    "codification_norme_europeenne": "appellation_europeenne",
    "codification_europeenne": "appellation_europeenne",
    "designation_en": "appellation_europeenne",
    "designation_commerciale": "designation_commerciale",
    "famille": "famille",
    "categorie": "categorie",
    "type": "type_produit",
    "type_produit": "type_produit",
    "type_de_produit": "type_produit",
    "libelle_documentaire": "libelle_documentaire",
    "groupe": "groupe",
    "gamme": "groupe",
    "granularite": "granularite",
    "classe": "classe",
    "liant": "liant",
    "type_liant": "liant_type",
    "grade_liant": "liant_grade",
    "taux_recyclage": "taux_recyclage",
    "fraisat": "fraisat",
    "niveau_formulation": "niveau_etude",
    "niveau_etude": "niveau_etude",
    "norme": "reference_normative",
    "reference_normative": "reference_normative",
    "complement": "complement",
    "site": "site",
    "site_id": "site_id",
}

STORED_FIELDS = (
    "appellation_francaise",
    "appellation_europeenne",
    "designation_commerciale",
    "famille",
    "categorie",
    "groupe",
    "granularite",
    "classe",
    "liant",
    "taux_recyclage",
    "niveau_etude",
    "reference_normative",
    "complement",
)


def _fold(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode().lower().replace("_", " ").replace("-", " ")
    return " ".join(text.split())


JSON_FOLDED = {_fold(key): field for key, field in JSON_FIELDS.items()}

_MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}
_IDENTITY_ALIASES = {
    "date": "date_edition",
    "date_catalogue": "date_edition",
    "date_document": "date_edition",
    "index": "indice",
    "revision": "indice",
    "indice_revision": "indice",
    "organisation": "emetteur",
    "organisation_emettrice": "emetteur",
    "emetteur_catalogue": "emetteur",
}
_BITUMEN_FAMILY = {fold_label("bitumineux"), fold_label("Matériaux bitumineux")}
_ENROBE_CATEGORY = {fold_label("enrobes"), fold_label("Enrobés"), fold_label("enrobe")}
_TYPE_BY_FOLD = {}
for _code, _label, _established, _synonyms in ENROBE_TYPES:
    _TYPE_BY_FOLD[fold_label(_code)] = _code
    _TYPE_BY_FOLD[fold_label(_label)] = _code
    for _synonym in _synonyms:
        _TYPE_BY_FOLD[fold_label(_synonym)] = _code


def edition_date(value) -> str:
    """Date écrite dans le catalogue, sans en inventer une."""
    text = _blank(value)
    if not text:
        return ""
    head = text[:10]
    if len(head) == 10 and head[4] == "-" and head[7] == "-":
        try:
            return _date(head).isoformat()
        except ValueError:
            return ""
    for separator in ("/", "-", "."):
        parts = text.split(separator)
        if len(parts) == 3 and all(part.isdigit() for part in parts):
            day, month, year = (int(part) for part in parts)
            if year < 100:
                year += 2000
            try:
                return _date(f"{year:04d}-{month:02d}-{day:02d}").isoformat()
            except ValueError:
                return ""
    words = fold_label(text).split()
    if len(words) >= 3 and words[0].isdigit() and words[-1].isdigit():
        month = _MONTHS.get(words[1])
        if month:
            try:
                return _date(f"{int(words[-1]):04d}-{month:02d}-{int(words[0]):02d}").isoformat()
            except ValueError:
                return ""
    return ""


def _type_code(value) -> str:
    folded = fold_label(value)
    if not folded:
        return ""
    if folded in _TYPE_BY_FOLD:
        return _TYPE_BY_FOLD[folded]
    token = folded.split(" ", 1)[0]
    return _TYPE_BY_FOLD.get(token, "")


def classify_reference(raw: dict) -> dict:
    """Famille, catégorie et type restent trois niveaux. Le libellé d'origine est conservé."""
    original_family = _blank(raw.get("famille"))
    original_category = _blank(raw.get("categorie"))
    original_type = _blank(raw.get("type_produit"))
    documentary = _blank(raw.get("libelle_documentaire")) or original_type or original_family
    type_code = _type_code(original_type) or _type_code(original_family) or _type_code(original_category)
    family_fold = fold_label(original_family)
    category_fold = fold_label(original_category)
    bituminous = bool(type_code) or family_fold in _BITUMEN_FAMILY or category_fold in _ENROBE_CATEGORY
    if not bituminous:
        return raw
    prepared = dict(raw)
    if type_code or family_fold in _BITUMEN_FAMILY:
        prepared["famille"] = "Matériaux bitumineux"
    if not original_category or _type_code(original_category) or category_fold in _ENROBE_CATEGORY:
        prepared["categorie"] = "Enrobés"
    if type_code:
        prepared["type_produit"] = type_code
        prepared["libelle_documentaire"] = documentary
    return prepared


def _identity_payload(payload: dict) -> dict:
    data = dict(payload or {})
    for source, target in _IDENTITY_ALIASES.items():
        if not _blank(data.get(target)) and _blank(data.get(source)):
            data[target] = data.get(source)
    return data


def _blank(value) -> str:
    text = _text(value)
    if text.casefold() in {"null", "none"}:
        return ""
    return text


def _same(left, right) -> bool:
    return bool(_blank(left)) and fold_label(left) == fold_label(right)


def _assign_designations(raw: dict) -> dict:
    """Sépare les codifications sans recopier l'une dans l'autre ni en inventer."""
    prepared = dict(raw)
    product = _blank(prepared.get("designation_produit"))
    french = _blank(prepared.get("appellation_francaise"))
    european = _blank(prepared.get("appellation_europeenne"))
    commercial = _blank(prepared.get("designation_commerciale"))
    explicit_french = bool(french)
    if explicit_french and _same(product, french):
        product = ""
    if not explicit_french:
        french = product
        product = ""
    if _same(commercial, european) or _same(commercial, french) or _same(commercial, product):
        commercial = ""
    if _same(prepared.get("complement"), european):
        prepared["complement"] = ""
    prepared["appellation_francaise"] = french
    prepared["appellation_europeenne"] = european
    prepared["designation_commerciale"] = commercial
    prepared["designation_produit"] = product
    prepared["designation_francaise_identifiee"] = explicit_french
    return prepared


def _prefer_dedicated(reference: dict, raw: dict) -> None:
    """La colonne dédiée alimente le champ. Une autre valeur reste dans le détail."""
    dedicated = _blank(raw.get("fraisat"))
    if not dedicated:
        return
    current = _blank(reference.get("taux_recyclage"))
    reference.setdefault("informations", [])
    if current and not _same(current, dedicated):
        reference["informations"].append(
            information_entry("Taux de recyclage", current, groupe="composition")
        )
    reference["informations"].append(
        information_entry("fraisat", dedicated, groupe="constituant")
    )
    reference["taux_recyclage"] = dedicated


def _general_informations(payload: dict) -> list[dict]:
    entries = []
    for key in ("informations", "legendes", "definitions", "notes"):
        if key not in payload:
            continue
        title = "Information" if key == "informations" else key
        entries.extend(expand_informations(title, payload.get(key)))
    return entries


def _strip_general(reference: dict, general: list[dict]) -> None:
    keys = {
        (item.get("intitule"), item.get("valeur"), item.get("unite") or "")
        for item in general
    }
    reference["informations"] = [
        item for item in reference.get("informations") or []
        if (item.get("intitule"), item.get("valeur"), item.get("unite") or "") not in keys
    ]


def _correspondances(connection, references, organisation_id) -> list[dict]:
    from app.services.ftp_base import plan_reference
    return [plan_reference(connection, item, organisation_id) for item in references]


def _documentary_label(reference: dict) -> str:
    """Le libellé d'origine n'est conservé que s'il diffère du type retenu."""
    label = _blank(reference.get("libelle_documentaire"))
    retained = _blank(reference.get("type_produit"))
    if label and retained and _same(label, retained):
        return ""
    return label


def _production_code(value) -> str:
    """Conserve le code tel qu'il est extrait : espaces, lettres, chiffres et suffixes."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    else:
        text = str(value)
    if text.casefold() in {"null", "none"}:
        return ""
    if text.strip() == "":
        return ""
    return text


def _liant(raw: dict) -> str:
    explicit = _blank(raw.get("liant"))
    if explicit:
        return explicit
    return " ".join(part for part in (_blank(raw.get("liant_type")), _blank(raw.get("liant_grade"))) if part)


def _known_sites(connection) -> list[dict]:
    return [
        {
            "id": int(item[0]),
            "nom": item[1],
            "type_site": item[2] or "",
            "organisation_id": None if item[3] is None else int(item[3]),
        }
        for item in _rows(
            connection,
            "SELECT id, nom, type_site, organisation_id FROM referentiel.site ORDER BY nom",
        )
    ]


def _match_site(sites: list[dict], label: str) -> int | None | str:
    """Site de production. Une carrière d'origine des granulats n'est pas retenue."""
    folded = _fold(label)
    if not folded:
        return None
    hits = [site for site in sites if _fold(site["nom"]) == folded]
    if not hits:
        return None
    plants = [site for site in hits if site.get("type_site") != "carriere"]
    if not plants:
        return "carriere"
    identities = {int(site["id"]) for site in plants}
    if len(identities) != 1:
        return None
    return int(plants[0]["id"])


def _match_organisation(connection, label: str) -> int | None:
    folded = _fold(label)
    if not folded:
        return None
    for item in _rows(connection, "SELECT id, nom, sigle, raison_sociale FROM referentiel.organisation"):
        if folded in {_fold(item[1]), _fold(item[2]), _fold(item[3])}:
            return int(item[0])
    return None


def _propose_organisations(connection, label: str) -> list[dict]:
    """Propose des organisations existantes sans les associer."""
    folded = _fold(label)
    if not folded:
        return []
    proposals = []
    for item in _rows(
        connection,
        "SELECT id, nom, COALESCE(sigle, ''), COALESCE(raison_sociale, '') FROM referentiel.organisation ORDER BY nom",
    ):
        fields = [part for part in (_fold(item[1]), _fold(item[2]), _fold(item[3])) if len(part) >= 3]
        if any(part == folded for part in fields):
            continue
        if any(part in folded or folded in part for part in fields):
            proposals.append({
                "id": int(item[0]),
                "nom": item[1],
                "sigle": item[2] or "",
                "raison_sociale": item[3] or "",
            })
    return proposals


def _reference_from_map(raw: dict, sites: list[tuple[int, str]], warnings: list[str], line: int) -> dict | None:
    code = _production_code(raw.get("code"))
    if not code:
        warnings.append(f"Ligne {line} ignorée : code de production absent.")
        return None
    site_label = _blank(raw.get("site"))
    site_id = raw.get("site_id")
    if site_id in ("", None):
        matched = _match_site(sites, site_label) if site_label else None
        if matched == "carriere":
            warnings.append(
                f"Ligne {line} : « {site_label} » est une carrière d'origine des granulats, pas le site de production. Aucun site n'a été affecté."
            )
            site_id = None
        else:
            site_id = matched
            if site_label and site_id is None:
                warnings.append(f"Ligne {line} : le site « {site_label} » n'est pas reconnu. Aucun site n'a été créé.")
    else:
        site_id = int(site_id)
    prepared = classify_reference(_assign_designations(raw))
    reference = {"code": code, "site_id": site_id, "site": site_label}
    for key in STORED_FIELDS:
        reference[key] = _liant(prepared) if key == "liant" else _blank(prepared.get(key))
    reference["type_produit"] = _blank(prepared.get("type_produit"))
    reference["libelle_documentaire"] = _blank(prepared.get("libelle_documentaire"))
    reference["designation_produit"] = _blank(prepared.get("designation_produit"))
    reference["designation_francaise_identifiee"] = bool(prepared.get("designation_francaise_identifiee"))
    return reference


def _identity(connection, payload: dict, warnings: list[str]) -> dict:
    payload = _identity_payload(payload)
    proposed = _blank(payload.get("identification_proposee"))
    if proposed:
        warnings.append(
            f"Identification proposée à confirmer : {proposed}. Elle n'est pas retenue comme émetteur ni comme site."
        )
    emetteur = _blank(payload.get("emetteur"))
    organisation_id = _match_organisation(connection, emetteur) if emetteur else None
    proposals = [] if organisation_id or not emetteur else _propose_organisations(connection, emetteur)
    if emetteur and organisation_id is None:
        warnings.append(f"L'émetteur « {emetteur} » n'est pas reconnu. Aucune organisation n'a été créée.")
    sites = _known_sites(connection)
    site_ids = []
    for label in payload.get("sites") or []:
        if isinstance(label, int) or (isinstance(label, str) and label.isdigit()):
            site_ids.append(int(label))
            continue
        found = _match_site(sites, _blank(label))
        if found == "carriere" and _blank(label):
            warnings.append(
                f"« {_blank(label)} » est une carrière d'origine des granulats, pas le site de production du catalogue."
            )
        elif found is None and _blank(label):
            warnings.append(f"Le site « {_blank(label)} » n'est pas reconnu. Aucun site n'a été créé.")
        elif isinstance(found, int):
            site_ids.append(found)
    date_edition = ""
    if _blank(payload.get("date_edition")):
        date_edition = edition_date(payload.get("date_edition"))
        if not date_edition:
            warnings.append("La date d'édition n'est pas une date. Elle n'a pas été inventée.")
    return {
        "titre": _blank(payload.get("titre")),
        "indice": _blank(payload.get("indice")),
        "date_edition": date_edition,
        "emetteur": emetteur,
        "organisation_id": organisation_id,
        "propositions_organisation": proposals,
        "sites": site_ids,
    }


def preview_excel(connection, content: bytes) -> dict:
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise FtpDocumentError("Le fichier Excel n'a pas pu être lu.") from exc
    sheet = workbook.worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, None)
    if not header:
        raise FtpDocumentError("Le fichier Excel ne contient pas de ligne d'en-tête.")
    fields = []
    recognised = []
    ignored = []
    conserved = []
    for cell in header:
        label = _fold(cell)
        field = HEADER_FIELDS.get(label)
        fields.append(field)
        if not label:
            continue
        if field:
            recognised.append(str(cell).strip())
        else:
            heading = str(cell).strip()
            ignored.append(heading)
            conserved.append((len(fields) - 1, heading))
    if "code" not in fields:
        raise FtpDocumentError("La colonne du code de production est absente. Aucune référence n'a été importée.")
    warnings = [f"Colonne conservée dans le détail : {name}." for name in ignored]
    sites = _known_sites(connection)
    references = []
    for index, row in enumerate(rows, start=2):
        if row is None or all(cell in (None, "") for cell in row):
            continue
        raw = {}
        for field, cell in zip(fields, row):
            if field:
                raw[field] = "" if cell is None else cell
        reference = _reference_from_map(raw, sites, warnings, index)
        if reference is not None:
            reference["informations"] = [
                item
                for index_cell, heading in conserved
                for item in [information_entry(heading, "" if index_cell >= len(row) or row[index_cell] is None else row[index_cell])]
                if item
            ]
            _prefer_dedicated(reference, raw)
        if reference:
            references.append(reference)
    workbook.close()
    return {
        "references": references,
        "avertissements": warnings,
        "colonnes_reconnues": recognised,
        "colonnes_ignorees": ignored,
        "identite": _identity(connection, {}, warnings),
        "informations": [],
        "correspondances": _correspondances(connection, references, None),
    }


def control_catalogue_json(connection, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise FtpDocumentError("Le résultat doit être un objet JSON.")
    warnings = []
    if payload.get("produits") or payload.get("formulations"):
        warnings.append("Le résultat décrit une FTP. Aucun produit ni aucune version technique n'est créé.")
    references_in = payload.get("references")
    if references_in is None:
        raise FtpDocumentError("Le résultat ne contient pas de références de production.")
    if not isinstance(references_in, list):
        raise FtpDocumentError("Les références doivent être une liste.")
    sites = _known_sites(connection)
    references = []
    for index, item in enumerate(references_in, start=1):
        if not isinstance(item, dict):
            warnings.append(f"Référence {index} ignorée : ce n'est pas un objet.")
            continue
        raw = {}
        extras = []
        for key, value in item.items():
            if _fold(key) == "informations":
                extras.extend(expand_informations("Information", value, "document"))
                continue
            mapped = JSON_FIELDS.get(str(key)) or JSON_FOLDED.get(_fold(key))
            if mapped is None:
                extras.extend(expand_informations(str(key), value, group_for(str(key))))
                continue
            raw[mapped] = value
        reference = _reference_from_map(raw, sites, warnings, index)
        if reference:
            reference["informations"] = extras
            _prefer_dedicated(reference, raw)
            references.append(reference)
    identity = _identity(connection, payload, warnings)
    general = _general_informations(payload)
    for reference in references:
        _strip_general(reference, general)
    return {
        "references": references,
        "avertissements": warnings,
        "colonnes_reconnues": [],
        "colonnes_ignorees": [],
        "identite": identity,
        "informations": general,
        "correspondances": _correspondances(connection, references, identity.get("organisation_id")),
    }


def _column_ready(connection, table: str, column: str) -> bool:
    found = _one(
        connection,
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return found is not None


def _persist_catalogue_informations(connection, catalogue_id: int, payload: dict) -> None:
    if not _column_ready(connection, "catalogue_production", "donnees_documentaires"):
        return
    entries = payload.get("informations") or []
    _execute(
        connection,
        """
        UPDATE referentiel.catalogue_production
        SET donnees_documentaires = %s::jsonb
        WHERE id = %s
        """,
        (json.dumps({"informations": entries}, ensure_ascii=False), int(catalogue_id)),
    )


def _persist_informations(connection, reference_id: int, reference: dict) -> None:
    if not _column_ready(connection, "reference_production", "donnees_documentaires"):
        return
    payload = {"informations": reference.get("informations") or []}
    _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET donnees_documentaires = %s::jsonb
        WHERE id = %s
        """,
        (json.dumps(payload, ensure_ascii=False), int(reference_id)),
    )


def _persist_documentary(connection, reference_id: int, reference: dict) -> None:
    if not _column_ready(connection, "reference_production", "libelle_documentaire"):
        return
    _execute(
        connection,
        "UPDATE referentiel.reference_production SET libelle_documentaire = %s WHERE id = %s",
        (_documentary_label(reference), int(reference_id)),
    )


def _bind_classification(connection, reference_id: int, reference: dict) -> None:
    """Relie la référence au référentiel commun lorsque les colonnes existent. Le texte d'origine reste."""
    if not _column_ready(connection, "reference_production", "type_produit_id"):
        return
    if _blank(reference.get("famille")) != "Matériaux bitumineux":
        return
    family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = 'bitumineux'")
    category_id = _one(
        connection,
        """
        SELECT c.id
        FROM referentiel.categorie c
        JOIN referentiel.famille f ON f.id = c.famille_id
        WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
        """,
    )
    type_id = None
    type_code = _blank(reference.get("type_produit"))
    if type_code and category_id:
        type_id = _one(
            connection,
            """
            SELECT id FROM referentiel.type_produit
            WHERE categorie_id = %s AND code = %s
            """,
            (int(category_id), type_code),
        )
    _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET famille_id = %s, categorie_id = %s, type_produit_id = %s
        WHERE id = %s
        """,
        (family_id, category_id, type_id, int(reference_id)),
    )


def _require_catalogue(connection, catalogue_id: int) -> None:
    if _one(connection, "SELECT id FROM referentiel.catalogue_production WHERE id = %s", (int(catalogue_id),)) is None:
        raise FtpDocumentError("Catalogue introuvable.")


def commit_catalogue_import(connection, catalogue_id: int, payload: dict, auteur: str) -> dict:
    _require_catalogue(connection, catalogue_id)
    warnings = []
    identity = _identity(connection, payload, warnings)
    if identity["titre"]:
        _execute(
            connection,
            "UPDATE referentiel.catalogue_production SET titre = %s WHERE id = %s",
            (identity["titre"], int(catalogue_id)),
        )
    before = _execute(
        connection,
        "SELECT indice, date_edition FROM referentiel.catalogue_production WHERE id = %s",
        (int(catalogue_id),),
    ).fetchone()
    if "indice" in payload:
        _execute(
            connection,
            "UPDATE referentiel.catalogue_production SET indice = %s WHERE id = %s",
            (identity["indice"], int(catalogue_id)),
        )
    if "date_edition" in payload:
        parsed = None
        if identity["date_edition"]:
            parsed = _date(identity["date_edition"])
        _execute(
            connection,
            "UPDATE referentiel.catalogue_production SET date_edition = %s WHERE id = %s",
            (parsed, int(catalogue_id)),
        )
    if identity["organisation_id"]:
        _execute(
            connection,
            "UPDATE referentiel.catalogue_production SET organisation_id = %s WHERE id = %s",
            (identity["organisation_id"], int(catalogue_id)),
        )
    for site_id in payload.get("sites") or identity["sites"]:
        _execute(
            connection,
            "INSERT INTO referentiel.catalogue_site (catalogue_id, site_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (int(catalogue_id), int(site_id)),
        )
    after = _execute(
        connection,
        "SELECT indice, date_edition FROM referentiel.catalogue_production WHERE id = %s",
        (int(catalogue_id),),
    ).fetchone()
    if before and after and (before[0], before[1]) != (after[0], after[1]):
        _execute(
            connection,
            """
            INSERT INTO referentiel.catalogue_edition (catalogue_id, indice, date_edition, detail)
            VALUES (%s, %s, %s, %s)
            """,
            (int(catalogue_id), after[0] or "", after[1], "Édition importée."),
        )
    created_ids: set[int] = set()
    from app.services.ftp_base import rattacher_ftp_base
    for reference in payload.get("references") or []:
        code = _production_code(reference.get("code"))
        if not code:
            continue
        site_id = reference.get("site_id")
        site_id = None if site_id in (None, "") else int(site_id)
        product = _blank(reference.get("designation_produit"))
        french = _blank(reference.get("appellation_francaise"))
        if product and not french:
            reference = dict(reference)
            reference["appellation_francaise"] = product
        elif product and french and not _same(product, french):
            warnings.append(
                f"Référence {code} : la désignation du produit « {product} » diffère de la désignation française. Elle n'a pas été fusionnée."
            )
        existing = _execute(
            connection,
            """
            SELECT id FROM referentiel.reference_production
            WHERE catalogue_id = %s AND code = %s AND site_id IS NOT DISTINCT FROM %s
            """,
            (int(catalogue_id), code, site_id),
        ).fetchone()
        values = [_blank(reference.get(key)) for key in STORED_FIELDS]
        if existing is None:
            inserted = _execute(
                connection,
                """
                INSERT INTO referentiel.reference_production (
                    catalogue_id, site_id, code, appellation_francaise, appellation_europeenne,
                    designation_commerciale, famille, categorie, groupe, granularite, classe, liant,
                    taux_recyclage, niveau_etude, reference_normative, complement, disponible
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false)
                RETURNING id
                """,
                (int(catalogue_id), site_id, code, *values),
            ).fetchone()
            reference_id = int(inserted[0])
        else:
            reference_id = int(existing[0])
            _execute(
                connection,
                """
                UPDATE referentiel.reference_production
                SET appellation_francaise = %s, appellation_europeenne = %s,
                    designation_commerciale = %s, famille = %s, categorie = %s, groupe = %s,
                    granularite = %s, classe = %s, liant = %s, taux_recyclage = %s,
                    niveau_etude = %s, reference_normative = %s, complement = %s
                WHERE id = %s
                """,
                (*values, reference_id),
            )
        _persist_documentary(connection, reference_id, reference)
        _persist_informations(connection, reference_id, reference)
        _bind_classification(connection, reference_id, reference)
        note = rattacher_ftp_base(
            connection, int(catalogue_id), reference_id, reference, payload.get("resolutions") or [], created_ids,
        )
        if note:
            warnings.append(note)
    _persist_catalogue_informations(connection, int(catalogue_id), payload)
    _event(connection, auteur, "Importation de catalogue validée.", catalogue_id=int(catalogue_id))
    _commit(connection)
    sheet = catalogue_sheet(connection, int(catalogue_id))
    sheet["avertissements"] = warnings
    return sheet


def _chosen_organisation(connection, payload: dict, identity: dict, warnings: list[str]):
    if identity["organisation_id"]:
        return identity["organisation_id"]
    raw = payload.get("organisation_id")
    if raw in (None, ""):
        return None
    found = _one(connection, "SELECT id FROM referentiel.organisation WHERE id = %s", (int(raw),))
    if found is None:
        warnings.append("L'émetteur choisi n'existe pas. Aucune organisation n'a été créée.")
        return None
    return int(found)


def begin_catalogue_import(connection, payload: dict, auteur: str) -> dict:
    """Crée le catalogue au moment de la validation, sans fiche vide préalable."""
    warnings = []
    identity = _identity(connection, payload, warnings)
    titre = identity["titre"] or _blank(payload.get("titre"))
    if not titre:
        raise FtpDocumentError("Titre de catalogue absent. Aucun titre n'a été inventé.")
    site_ids = []
    for raw_id in [*(payload.get("sites") or []), *identity["sites"]]:
        if raw_id in (None, ""):
            continue
        site_id = int(raw_id)
        if site_id not in site_ids:
            site_ids.append(site_id)
    created = create_catalogue(connection, {
        "titre": titre,
        "indice": identity["indice"],
        "date_edition": identity["date_edition"],
        "organisation_id": _chosen_organisation(connection, payload, identity, warnings),
        "sites": site_ids,
        "statut": "brouillon",
        "disponible": False,
    }, auteur)
    saved = commit_catalogue_import(connection, created["id"], {
        "references": payload.get("references") or [],
        "sites": site_ids,
        "informations": payload.get("informations") or [],
        "resolutions": payload.get("resolutions") or [],
    }, auteur)
    revision_id = payload.get("revision_id")
    if revision_id not in (None, ""):
        try:
            link_document(connection, {
                "revision_id": int(revision_id),
                "catalogue_id": created["id"],
                "nature": "catalogue_production",
            }, auteur)
            saved = catalogue_sheet(connection, created["id"])
        except FtpDocumentError as exc:
            warnings.append(exc.message)
    saved["avertissements"] = warnings + list(saved.get("avertissements") or [])
    return saved
