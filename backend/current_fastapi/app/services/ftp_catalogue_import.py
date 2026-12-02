"""Importation d'un catalogue de production.

Le document original passe par le dépôt existant. Le PDF réutilise le
prompt documentaire : RaLab5 ne contacte pas Copilot. Excel est lu
localement. Aucune FTP publiée n'est créée et aucune disponibilité
n'est déduite.
"""
from __future__ import annotations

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
from app.services.ftp_document_depot import FtpDocumentError

HEADER_FIELDS = {
    "code": "code",
    "code de production": "code",
    "code production": "code",
    "designation": "appellation_francaise",
    "appellation": "appellation_francaise",
    "appellation francaise": "appellation_francaise",
    "designation commerciale": "designation_commerciale",
    "famille": "famille",
    "categorie": "categorie",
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
    "designation": "appellation_francaise",
    "appellation_francaise": "appellation_francaise",
    "designation_commerciale": "designation_commerciale",
    "famille": "famille",
    "categorie": "categorie",
    "groupe": "groupe",
    "gamme": "groupe",
    "granularite": "granularite",
    "classe": "classe",
    "liant": "liant",
    "type_liant": "liant_type",
    "grade_liant": "liant_grade",
    "taux_recyclage": "taux_recyclage",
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


def _blank(value) -> str:
    text = _text(value)
    if text.casefold() in {"null", "none"}:
        return ""
    return text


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


def _known_sites(connection) -> list[tuple[int, str]]:
    return [(int(item[0]), item[1]) for item in _rows(connection, "SELECT id, nom FROM referentiel.site ORDER BY nom")]


def _match_site(sites: list[tuple[int, str]], label: str) -> int | None:
    folded = _fold(label)
    if not folded:
        return None
    for site_id, nom in sites:
        if _fold(nom) == folded:
            return site_id
    return None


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
        site_id = _match_site(sites, site_label) if site_label else None
        if site_label and site_id is None:
            warnings.append(f"Ligne {line} : le site « {site_label} » n'est pas reconnu. Aucun site n'a été créé.")
    else:
        site_id = int(site_id)
    reference = {"code": code, "site_id": site_id, "site": site_label}
    for key in STORED_FIELDS:
        reference[key] = _liant(raw) if key == "liant" else _blank(raw.get(key))
    return reference


def _identity(connection, payload: dict, warnings: list[str]) -> dict:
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
        if found is None and _blank(label):
            warnings.append(f"Le site « {_blank(label)} » n'est pas reconnu. Aucun site n'a été créé.")
        elif found is not None:
            site_ids.append(found)
    date_edition = ""
    if _blank(payload.get("date_edition")):
        try:
            parsed = _date(payload.get("date_edition"))
        except ValueError:
            warnings.append("La date d'édition n'est pas une date. Elle n'a pas été inventée.")
            parsed = None
        date_edition = parsed.isoformat() if parsed else ""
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
    for cell in header:
        label = _fold(cell)
        field = HEADER_FIELDS.get(label)
        fields.append(field)
        if not label:
            continue
        if field:
            recognised.append(str(cell).strip())
        else:
            ignored.append(str(cell).strip())
    if "code" not in fields:
        raise FtpDocumentError("La colonne du code de production est absente. Aucune référence n'a été importée.")
    warnings = [f"Colonne ignorée : {name}." for name in ignored]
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
        if reference:
            references.append(reference)
    workbook.close()
    return {
        "references": references,
        "avertissements": warnings,
        "colonnes_reconnues": recognised,
        "colonnes_ignorees": ignored,
        "identite": _identity(connection, {}, warnings),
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
    unknown = set()
    for index, item in enumerate(references_in, start=1):
        if not isinstance(item, dict):
            warnings.append(f"Référence {index} ignorée : ce n'est pas un objet.")
            continue
        raw = {}
        for key, value in item.items():
            mapped = JSON_FIELDS.get(str(key)) or JSON_FOLDED.get(_fold(key))
            if mapped is None:
                unknown.add(str(key))
                continue
            raw[mapped] = value
        reference = _reference_from_map(raw, sites, warnings, index)
        if reference:
            references.append(reference)
    for key in sorted(unknown):
        warnings.append(f"Champ ignoré : {key}.")
    return {
        "references": references,
        "avertissements": warnings,
        "colonnes_reconnues": [],
        "colonnes_ignorees": [],
        "identite": _identity(connection, payload, warnings),
    }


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
    for reference in payload.get("references") or []:
        code = _production_code(reference.get("code"))
        if not code:
            continue
        site_id = reference.get("site_id")
        site_id = None if site_id in (None, "") else int(site_id)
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
            _execute(
                connection,
                """
                INSERT INTO referentiel.reference_production (
                    catalogue_id, site_id, code, appellation_francaise, designation_commerciale,
                    famille, categorie, groupe, granularite, classe, liant, taux_recyclage,
                    niveau_etude, reference_normative, complement, disponible
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false)
                """,
                (int(catalogue_id), site_id, code, *values),
            )
        else:
            _execute(
                connection,
                """
                UPDATE referentiel.reference_production
                SET appellation_francaise = %s, designation_commerciale = %s, famille = %s,
                    categorie = %s, groupe = %s, granularite = %s, classe = %s, liant = %s,
                    taux_recyclage = %s, niveau_etude = %s, reference_normative = %s, complement = %s
                WHERE id = %s
                """,
                (*values, int(existing[0])),
            )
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
