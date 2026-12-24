"""Vérification humaine et publication explicite d'une extraction FTP.

Ouvrir une extraction ne publie rien. Une correspondance proposée reste
à l'état proposé. Une information absente peut rester absente.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from app.services.ftp_catalogue import aggregate_symbol, surface_symbol
from app.services.ftp_documentary_validity import engagement_status
from app.services.ftp_catalogue_store import add_parameter, add_synonym, proposals_for
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_annuaire import _documentary_number, ftp_identifiant
from app.services.ftp_extraction import list_extractions

LC2_CODES = {"lc2", "lc²", "lc2 nge"}


def _execute(connection, sql: str, params=None):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql, params or ())
    return connection.execute(sql, params or ())


def _one(connection, sql: str, params=None):
    row = _execute(connection, sql, params).fetchone()
    return None if row is None else row[0]


def _rollback(connection) -> None:
    if hasattr(connection, "rollback"):
        connection.rollback()


def _is_lc2(name: str) -> bool:
    folded = str(name or "").strip().casefold().replace(" ", "")
    return folded in LC2_CODES or "lc²" in str(name or "").casefold() or folded in {"lc2", "lc²"}


def _sections(interpretation: dict) -> dict:
    products = interpretation.get("produits") or []
    results = []
    for index, item in enumerate(interpretation.get("resultats") or []):
        known = item.get("resolution") == "connu" and item.get("parametre_code")
        results.append({
            "cle": f"resultats[{index}]",
            "original": item,
            "corrige": {},
            "resolution": "connu" if known else "attente",
            "parametre_code": item.get("parametre_code") or "",
            "propositions": [] if known else proposals_for(item.get("libelle") or item.get("parametre_code")),
            "motif": "",
            "auteur": "",
            "corrige_le": "",
        })
    series = []
    for index, item in enumerate(interpretation.get("series") or []):
        points = []
        for point_index, point in enumerate(item.get("points") or []):
            known = point.get("resolution") == "connu" and point.get("parametre_code")
            points.append({
                "cle": f"series[{index}].points[{point_index}]",
                "original": point,
                "corrige": {},
                "resolution": "connu" if known else "attente",
                "parametre_code": point.get("parametre_code") or "",
                "propositions": [] if known else proposals_for(point.get("libelle") or ""),
                "motif": "",
            })
        series.append({"cle": f"series[{index}]", "original": item, "points": points, "resolution": "connu"})
    actors = []
    for product in products:
        for role, key in (("fabricant", "fabricant"), ("fournisseur", "fournisseur")):
            if product.get(key):
                actors.append({"role": role, "nom": product[key], "action": "attente", "organisation_id": None})
        for site in product.get("sites") or []:
            actors.append({"role": "site", "nom": site, "action": "attente", "organisation_id": None, "site_id": None})
    for name in interpretation.get("organisations_emettrices") or []:
        actors.append({"role": "emetteur", "nom": name, "action": "attente", "organisation_id": None})
    for lab in interpretation.get("laboratoires_essais") or []:
        actors.append({"role": "laboratoire_essais", "nom": lab.get("nom") or "", "action": "attente", "laboratoire_id": None, "externe": None})
    family_names = [product.get("famille_code") or "" for product in products]
    extracted = next((item for item in family_names if item), "")
    return {
        "identification": {
            "designation": products[0]["designation"] if products else "",
            "reference": products[0].get("reference") if products else "",
        },
        "famille": {
            "extrait": extracted,
            "famille_code": "",
            "categorie_code": "",
            "statut": "attente",
            "propositions": proposals_for(extracted),
        },
        "produit": {"action": "", "produit_id": None, "nom": products[0]["designation"] if products else "", "origine_recyclee": None, "origine_statut": "inconnue"},
        "acteurs": actors,
        "formulations": [
            formulation
            for product in products
            for formulation in product.get("formulations") or []
        ],
        "domaines_emploi": [domain for product in products for domain in product.get("domaines_emploi") or []],
        "resultats": results,
        "series": series,
        "contradictions": interpretation.get("contradictions") or [],
        "avertissements": interpretation.get("avertissements") or [],
        "auteurs": interpretation.get("auteurs") or [],
        "produits": products,
    }


def open_verification(connection, revision_id: int, extraction_id: int | None = None) -> dict:
    extractions = list_extractions(connection, revision_id)
    if not extractions:
        raise FtpDocumentError("Aucune extraction enregistrée pour cette révision.")
    selected = None
    if extraction_id is not None:
        selected = next((item for item in extractions if item["extraction_id"] == int(extraction_id)), None)
        if selected is None:
            raise FtpDocumentError("Extraction introuvable.")
    else:
        selected = extractions[-1]
    draft = _execute(
        connection,
        """
        SELECT auteur, enregistre_le, contenu
        FROM referentiel.verification_brouillon
        WHERE extraction_id = %s
        """,
        (int(selected["extraction_id"]),),
    ).fetchone()
    contenu = draft[2] if draft else _sections(selected.get("interpretation") or {})
    if isinstance(contenu, str):
        contenu = json.loads(contenu)
    from app.services.ftp_annuaire import ensure_complement
    contenu = ensure_complement(contenu)
    contenu["_situation"] = document_situation(connection, int(revision_id), contenu)
    return {
        "revision_id": int(revision_id),
        "extraction": selected,
        "extractions": [
            {"id": item["extraction_id"], "statut": item["statut"], "importe_le": item["importe_le"]}
            for item in extractions
        ],
        "brouillon": None if draft is None else {
            "auteur": draft[0],
            "enregistre_le": draft[1].isoformat() if draft[1] is not None else "",
        },
        "contenu": contenu,
        "publie": _published_product(connection, int(revision_id)) is not None,
        "produit_id": _published_product(connection, int(revision_id)),
    }


def save_draft(connection, revision_id: int, extraction_id: int, auteur: str, contenu: dict) -> dict:
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la correction absent.")
    if not isinstance(contenu, dict):
        raise FtpDocumentError("Le brouillon doit être un objet.")
    exists = _one(
        connection,
        "SELECT id FROM referentiel.extraction WHERE id = %s AND revision_id = %s",
        (int(extraction_id), int(revision_id)),
    )
    if exists is None:
        raise FtpDocumentError("Extraction introuvable.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.verification_brouillon (extraction_id, revision_id, auteur, contenu)
        VALUES (%s, %s, %s, %s::jsonb)
        ON CONFLICT (extraction_id) DO UPDATE
        SET auteur = EXCLUDED.auteur,
            enregistre_le = now(),
            contenu = EXCLUDED.contenu
        """,
        (int(extraction_id), int(revision_id), author, json.dumps(contenu, ensure_ascii=False)),
    )
    connection.commit()
    return open_verification(connection, revision_id, extraction_id)


def _merged(item: dict) -> dict:
    value = dict(item.get("original") or {})
    value.update(item.get("corrige") or {})
    return value


def _human_correction(item: dict) -> bool:
    corrected = item.get("corrige") or {}
    if any(key in corrected for key in ("valeur", "valeur_texte", "valeur_min", "valeur_max", "unite_originale", "operateur", "methode", "conditions")):
        return True
    return any(corrected.get(key) not in (None, "", {}, []) for key in ("coordonnees",))


_HUMAN_RESOLUTION = {"associe", "connu", "synonyme", "cree", "ecarte", "documentaire"}


def _context_text(item: dict) -> str:
    original = item.get("original") or {}
    coordinates = original.get("coordonnees") or {}
    return " ".join(
        str(part)
        for part in (
            coordinates.get("caracteristique") or "",
            coordinates.get("essai") or "",
            coordinates.get("indicateur") or "",
            coordinates.get("statistique") or "",
            original.get("libelle") or "",
        )
        if str(part).strip()
    )


def _psv_information_zero(item: dict) -> bool:
    original = item.get("original") or {}
    if original.get("nature") != "information":
        return False
    from app.services.ftp_catalogue import characteristic_symbol

    if characteristic_symbol(original.get("libelle") or "") != "psv":
        return False
    return original.get("valeur") in {0, 0.0, "0", "0,0", "0.0"}


def _classification_token(item: dict) -> bool:
    original = item.get("original") or {}
    raw = original.get("valeur")
    if raw not in (None, ""):
        try:
            float(str(raw).replace(",", "."))
            return False
        except ValueError:
            return False
    return re.fullmatch(r"BNS|B\d+|TL\d*", str(original.get("valeur_texte") or "").strip(), re.IGNORECASE) is not None


def _recognized_code(item: dict, series: dict | None = None, connection=None) -> str:
    from app.services.ftp_catalogue import characteristic_symbol, is_documentary_label, is_series_metadata
    from app.services.ftp_catalogue_store import proposals_for

    original = item.get("original") or {}
    label = original.get("libelle") or ""
    context = _context_text(item)
    if is_documentary_label(label) or is_series_metadata(context) or _psv_information_zero(item):
        return ""
    symbol = characteristic_symbol(context)
    if symbol:
        return symbol
    family = str(((series or {}).get("original") or {}).get("famille_serie") or "")
    if family == "granulometrie":
        return "granulometrie"
    if series is not None:
        return ""
    proposals = [proposal for proposal in proposals_for(label, connection) if proposal.get("code")]
    if len(proposals) == 1:
        return str(proposals[0]["code"])
    return ""


def _family_allows(code: str, family: str, connection=None) -> bool:
    from app.services.ftp_catalogue import PARAMETRES

    if not family or not code:
        return True
    item = next((entry for entry in PARAMETRES if entry["code"] == code), None)
    if item is not None:
        if not item["familles"]:
            return True
        return family in item["familles"]
    if connection is None:
        return True
    linked = [
        str(row[0])
        for row in _execute(
            connection,
            """
            SELECT f.code
            FROM referentiel.parametre p
            JOIN referentiel.parametre_famille lien ON lien.parametre_id = p.id
            JOIN referentiel.famille f ON f.id = lien.famille_id
            WHERE p.code = %s
            """,
            (code,),
        ).fetchall()
    ]
    if not linked:
        return True
    return family in linked


def _refresh_item(item: dict, family: str, series: dict | None = None, connection=None) -> None:
    from app.services.ftp_catalogue import is_documentary_label, is_series_metadata
    from app.services.ftp_catalogue_store import proposals_for

    if (item.get("resolution") or "attente") in _HUMAN_RESOLUTION or _human_correction(item):
        return
    original = item.get("original") or {}
    label = original.get("libelle") or ""
    if is_documentary_label(label) or is_series_metadata(_context_text(item)) or _psv_information_zero(item) or _classification_token(item):
        item["resolution"] = "documentaire"
        item["parametre_code"] = ""
        item["propositions"] = []
        return
    code = _recognized_code(item, series, connection)
    item["propositions"] = [proposal for proposal in proposals_for(label, connection) if proposal.get("code")]
    if not code:
        if item.get("resolution") == "hors_famille":
            item["resolution"] = "attente"
        return
    item["parametre_code"] = code
    if not _family_allows(code, family, connection):
        item["resolution"] = "hors_famille"
        return
    item["resolution"] = "reconnue"


def refresh_correspondences(contenu: dict, connection=None) -> dict:
    """Recalcule les correspondances sans confirmer le résultat et sans toucher au JSON source.

    Une correspondance reconnue n'est pas une validation humaine.
    Une information documentaire ne reçoit pas un paramètre d'essai.
    Les synonymes et paramètres enregistrés dans PostgreSQL sont relus ici.
    """
    fresh = json.loads(json.dumps(contenu, ensure_ascii=False))
    family = str((fresh.get("famille") or {}).get("famille_code") or "")
    for item in fresh.get("resultats") or []:
        _refresh_item(item, family, connection=connection)
    for series in fresh.get("series") or []:
        for point in series.get("points") or []:
            _refresh_item(point, family, series, connection)
    kept = []
    for warning in fresh.get("avertissements") or []:
        text = warning if isinstance(warning, str) else str(warning.get("message") or "")
        if text.startswith("Paramètre hors famille :") and family:
            code = text.split(":", 1)[-1].strip().rstrip(".")
            if _family_allows(code, family):
                continue
        kept.append(warning)
    fresh["avertissements"] = kept
    return fresh


def create_manual_sheet(connection, auteur: str, designation: str) -> dict:
    """Ouvre une fiche saisie à la main. L'interprétation source reste vide."""
    from app.services.ftp_document_depot import _snapshot

    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la fiche absent.")
    name = str(designation or "").strip() or "Fiche technique"
    fingerprint = hashlib.sha256(f"manuel:{uuid.uuid4()}".encode("utf-8")).hexdigest()
    interpretation = {
        "produits": [],
        "resultats": [],
        "series": [],
        "laboratoires_essais": [],
        "auteurs": [],
        "organisations_emettrices": [],
        "contradictions": [],
        "avertissements": [],
        "publie": False,
    }
    document_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.document (titre, origine, confidentialite, diffusion)
        VALUES (%s, 'interne', 'interne', '')
        RETURNING id
        """,
        (name,),
    ).fetchone()[0])
    revision_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.revision_documentaire (
            document_id, numero, empreinte_sha256, stockage_chemin,
            nom_original, type_mime, taille_octets, depose_par, indice_texte
        ) VALUES (%s, 1, %s, '', %s, '', 0, %s, '')
        RETURNING id
        """,
        (document_id, fingerprint, name, author),
    ).fetchone()[0])
    extraction_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.extraction (
            revision_id, statut, interpretation, empreinte_import, importe_par, importe_le, avertissements
        ) VALUES (%s, 'interpretee', %s::jsonb, %s, %s, now(), '[]'::jsonb)
        RETURNING id
        """,
        (revision_id, json.dumps(interpretation, ensure_ascii=False), fingerprint, author),
    ).fetchone()[0])
    contenu = _sections(interpretation)
    contenu["origine"] = "manuelle"
    contenu["produit"]["nom"] = name
    contenu["identification"]["designation"] = name
    _execute(
        connection,
        """
        INSERT INTO referentiel.evenement (revision_id, type_evenement, auteur, detail)
        VALUES (%s, 'saisie_manuelle', %s, %s)
        """,
        (revision_id, author, name),
    )
    save_draft(connection, revision_id, extraction_id, author, contenu)
    return {"dossier": _snapshot(connection, revision_id), "verification": open_verification(connection, revision_id, extraction_id)}


def begin_manual_transcription(connection, revision_id: int, auteur: str) -> dict:
    """Ouvre la saisie manuelle d'une révision qui a déjà son PDF original."""
    from app.services.ftp_document_depot import _snapshot

    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la saisie absent.")
    row = _execute(
        connection,
        """
        SELECT COALESCE(stockage_chemin, ''), COALESCE(taille_octets, 0),
               COALESCE(nom_original, ''), COALESCE(empreinte_sha256, '')
        FROM referentiel.revision_documentaire
        WHERE id = %s
        """,
        (int(revision_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Révision introuvable.")
    if not str(row[0] or "").strip() or int(row[1] or 0) <= 0:
        raise FtpDocumentError("Le document original doit être déposé avant la saisie.")
    existing = _execute(
        connection,
        """
        SELECT id
        FROM referentiel.extraction
        WHERE revision_id = %s AND statut = 'interpretee'
        ORDER BY id DESC
        LIMIT 1
        """,
        (int(revision_id),),
    ).fetchone()
    if existing is not None:
        return {
            "dossier": _snapshot(connection, int(revision_id)),
            "verification": open_verification(connection, int(revision_id), int(existing[0])),
        }
    name = str(row[2] or "").strip() or "Document"
    fingerprint = str(row[3] or "")
    interpretation = {
        "produits": [],
        "resultats": [],
        "series": [],
        "laboratoires_essais": [],
        "auteurs": [],
        "organisations_emettrices": [],
        "contradictions": [],
        "avertissements": [],
        "publie": False,
    }
    extraction_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.extraction (
            revision_id, statut, interpretation, empreinte_import, importe_par, importe_le, avertissements
        ) VALUES (%s, 'interpretee', %s::jsonb, %s, %s, now(), '[]'::jsonb)
        RETURNING id
        """,
        (int(revision_id), json.dumps(interpretation, ensure_ascii=False), fingerprint, author),
    ).fetchone()[0])
    contenu = _sections(interpretation)
    contenu["origine"] = "manuelle"
    contenu["produit"]["nom"] = name
    contenu["identification"]["designation"] = name
    _execute(
        connection,
        """
        INSERT INTO referentiel.evenement (revision_id, type_evenement, auteur, detail)
        VALUES (%s, 'saisie_manuelle', %s, %s)
        """,
        (int(revision_id), author, name),
    )
    save_draft(connection, int(revision_id), extraction_id, author, contenu)
    return {
        "dossier": _snapshot(connection, int(revision_id)),
        "verification": open_verification(connection, int(revision_id), extraction_id),
    }


def delete_unpublished_draft(connection, revision_id: int, auteur: str) -> dict:
    """Retire un brouillon sans document original et sans usage publié."""
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la suppression absent.")
    row = _execute(
        connection,
        """
        SELECT r.document_id, COALESCE(r.stockage_chemin, ''), COALESCE(r.taille_octets, 0)
        FROM referentiel.revision_documentaire r
        WHERE r.id = %s
        """,
        (int(revision_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Brouillon introuvable.")
    if str(row[1] or "").strip() or int(row[2] or 0) > 0:
        raise FtpDocumentError("Un document original ne peut pas être supprimé par cette action.")
    if _one(connection, "SELECT 1 FROM referentiel.revision_version WHERE revision_id = %s", (int(revision_id),)):
        raise FtpDocumentError("Ce document est déjà relié à une fiche publiée.")
    if _one(connection, "SELECT 1 FROM referentiel.document_lien WHERE revision_id = %s", (int(revision_id),)):
        raise FtpDocumentError("Ce brouillon est utilisé par une référence ou un catalogue.")
    document_id = int(row[0])
    _execute(connection, "DELETE FROM referentiel.verification_brouillon WHERE revision_id = %s", (int(revision_id),))
    _execute(connection, "DELETE FROM referentiel.evenement WHERE revision_id = %s", (int(revision_id),))
    _execute(connection, "DELETE FROM referentiel.extraction WHERE revision_id = %s", (int(revision_id),))
    _execute(connection, "DELETE FROM referentiel.revision_documentaire WHERE id = %s", (int(revision_id),))
    remaining = int(_one(
        connection,
        "SELECT COUNT(*) FROM referentiel.revision_documentaire WHERE document_id = %s",
        (document_id,),
    ) or 0)
    if remaining == 0:
        _execute(connection, "DELETE FROM referentiel.document WHERE id = %s AND usage = 'ftp'", (document_id,))
    connection.commit()
    return {"supprime": True, "revision_id": int(revision_id)}


def _outside_catalogue(item: dict) -> bool:
    return str(item.get("section") or "") in {"documentaire", "condition", "applicabilite"}


def _item_label(item: dict, fallback: str = "Information") -> str:
    label = ((item.get("original") or {}).get("libelle") or fallback or "Information").strip()
    return label or "Information"


def needs_confirmation(item: dict) -> bool:
    if _outside_catalogue(item):
        return False
    resolution = item.get("resolution") or "attente"
    if resolution != "attente":
        return False
    original = item.get("original") or {}
    if original.get("presence") in {"absente", "inconnue"} and original.get("nature") not in {"exigence", "minimale", "maximale"}:
        return False
    return True


_SERIES_CONFIRMATION = {
    "granulometrie": "La courbe granulométrique reste à confirmer.",
    "composition": "La composition reste à confirmer.",
    "pcg": "La série PCG reste à confirmer.",
    "ornierage": "La série d'orniérage reste à confirmer.",
    "module": "La série de module reste à confirmer.",
    "fatigue": "La série de fatigue reste à confirmer.",
}


def _require_ready(item: dict, label: str) -> None:
    if _outside_catalogue(item):
        return
    resolution = item.get("resolution") or "attente"
    if resolution == "documentaire":
        return
    if resolution == "attente":
        raise FtpDocumentError(
            f"« {label} » est encore en attente. Associez un paramètre du catalogue, classez-la comme information d'applicabilité de son essai, ou écartez-la."
        )
    if resolution == "ecarte" and not str(item.get("motif") or "").strip():
        raise FtpDocumentError(f"« {label} » est écartée sans motif. Indiquez le motif, ou annulez l'écart.")
    if resolution == "cree" and not isinstance(item.get("nouveau_parametre"), dict):
        raise FtpDocumentError(f"« {label} » n'a pas de paramètre à créer. Ouvrez Modifier et créez le paramètre, ou choisissez-en un dans le catalogue.")
    if resolution in {"connu", "associe", "synonyme"} and not str(item.get("parametre_code") or "").strip():
        raise FtpDocumentError(f"« {label} » n'est pas associée à un paramètre. Ouvrez Modifier et choisissez le paramètre du catalogue.")


def _parameter_id(connection, item: dict, auteur: str) -> int | None:
    resolution = item.get("resolution")
    if _outside_catalogue(item) or resolution == "documentaire":
        return None
    if resolution == "ecarte":
        code = str(item.get("parametre_code") or "").strip()
        if not code:
            return None
    elif resolution == "cree":
        created = add_parameter(connection, item["nouveau_parametre"])
        code = created["code"]
        item["parametre_code"] = code
    elif resolution == "synonyme":
        code = str(item["parametre_code"]).strip()
        synonym = item.get("synonyme") or {}
        add_synonym(
            connection,
            code,
            synonym.get("libelle") or _merged(item).get("libelle") or "",
            synonym.get("famille") or "",
            synonym.get("categorie") or "",
            synonym.get("methode") or _merged(item).get("methode") or "",
        )
    else:
        code = str(item.get("parametre_code") or "").strip()
    if not code:
        return None
    found = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (code,))
    if found is None:
        raise FtpDocumentError(f"« {_item_label(item)} » indique le paramètre {code}, qui est introuvable. Choisissez un paramètre du catalogue.")
    return int(found)


def _plain(value) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _measured_signature(value: dict) -> str:
    return json.dumps(
        {
            "operateur": value.get("operateur") or "",
            "valeur": value.get("valeur"),
            "valeur_texte": value.get("valeur_texte"),
            "valeur_min": value.get("valeur_min"),
            "valeur_max": value.get("valeur_max"),
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


def _context(value: dict) -> str:
    """Empreinte identique à la contrainte d'unicité de referentiel.resultat.

    Le paramètre et la nature ne suffisent pas. La méthode, la norme et
    les conditions distinguent deux résultats. La page et l'emplacement
    documentaire situent la valeur, mais ne suffisent pas à eux seuls à
    établir une différence technique. Un point de série est en plus
    distingué par ses coordonnées et, à coordonnées égales, par son libellé.
    """
    identity = {}
    conditions = value.get("conditions") or []
    coordinates = value.get("coordonnees") or {}
    if conditions:
        identity["conditions"] = conditions
    if coordinates:
        identity["coordonnees"] = coordinates
        label = str(value.get("libelle") or "").strip()
        if label:
            identity["libelle"] = label
    for key in ("methode", "norme"):
        text = _plain(value.get(key))
        if text:
            identity[key] = text
    symbol = surface_symbol(" ".join((str(value.get("libelle") or ""), str(value.get("valeur_texte") or ""))))
    if symbol:
        identity["symbole_documentaire"] = symbol
    role = _statistic_role(value)
    if role:
        identity["role_statistique"] = role
    provenance = _provenance_token(value)
    if provenance:
        identity["provenance"] = provenance
    if not identity:
        return ""
    raw = json.dumps(identity, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _statistic_role(value: dict) -> str:
    coordinates = value.get("coordonnees") or {}
    chunks = [str(value.get("libelle") or "")]
    for key in ("statistique", "indicateur", "role"):
        if coordinates.get(key):
            chunks.append(str(coordinates.get(key)))
    text = _plain(" ".join(chunks))
    if re.search(r"ecart[- ]type", text):
        return "ecart_type"
    if "etendue" in text:
        return "etendue"
    if re.search(r"nombre de valeurs|nb de valeurs|nb valeurs|effectif", text):
        return "effectif"
    if re.search(r"\bmoyenne\b|\bmoy\b", text):
        return "moyenne"
    if re.search(r"\bminimum\b|\bmini\b|\bmin\b", text):
        return "minimum"
    if re.search(r"\bmaximum\b|\bmaxi\b|\bmax\b", text):
        return "maximum"
    if "nominale" in text:
        return "nominale"
    if re.search(r"limite de quantification|\blq\b", text):
        return "limite_quantification"
    return ""


def _provenance_token(value: dict) -> str:
    text = _plain(value.get("libelle"))
    for token in ("synthese", "normatif", "production", "detail", "individuel"):
        if token in text:
            return token
    return ""


def _has_measured_value(value: dict) -> bool:
    if value.get("valeur_bool") is True or value.get("valeur_bool") is False:
        return True
    for key in ("valeur", "valeur_texte", "valeur_min", "valeur_max"):
        item = value.get(key)
        if item is not None and str(item).strip() != "":
            return True
    return False


def _collision_messages(items: list[dict]) -> list[str]:
    grouped: dict[tuple, list[tuple[str, str]]] = {}
    for item in items:
        resolution = item.get("resolution") or "attente"
        if _outside_catalogue(item) or resolution in {"attente", "documentaire"}:
            continue
        code = str(item.get("parametre_code") or "").strip()
        if resolution == "ecarte" and not code:
            continue
        if resolution == "cree":
            code = str((item.get("nouveau_parametre") or {}).get("code") or code).strip()
        if not code:
            continue
        value = _merged(item)
        if not _has_measured_value(value):
            continue
        key = (
            code,
            value.get("nature") or "information",
            _statistic_role(value),
            _provenance_token(value),
            _context(value),
        )
        grouped.setdefault(key, []).append((_item_label(item), _measured_signature(value)))
    messages = []
    for key, entries in grouped.items():
        code = key[0]
        if len(entries) < 2:
            continue
        shown = " et ".join(f"« {label} »" for label, _signature in entries)
        if len({signature for _label, signature in entries}) > 1:
            messages.append(
                f"{shown} se contredisent pour le paramètre {code} : même méthode, même norme "
                "et mêmes conditions, mais des valeurs différentes."
            )
        else:
            messages.append(
                f"{shown} sont le même résultat pour le paramètre {code} : même méthode, même norme "
                "et mêmes conditions."
            )
    return messages


def _proposal_codes(item: dict) -> set[str]:
    return {str(proposal.get("code") or "").strip() for proposal in (item.get("propositions") or []) if proposal.get("code")}


_DENSITY_CODES = {
    "masse_volumique",
    "masse_volumique_reelle",
    "masse_volumique_reelle_enrobe",
    "masse_volumique_apparente",
    "masse_volumique_proctor_normal",
    "masse_volumique_proctor_modifie",
}


def _name_key(value) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _effective_parameter(item: dict) -> tuple[str, str]:
    """Correspondance utilisée à la publication, sans réécrire l'extraction.

    Le code stocké reste la trace lorsqu'il diffère. Un symbole de série
    ne fusionne pas les populations : les coordonnées restent celles du point.
    """
    stored = str(item.get("parametre_code") or "").strip()
    original = item.get("original") or {}
    sources = [original.get("libelle") or item.get("libelle") or ""]
    coordinates = original.get("coordonnees") or item.get("coordonnees") or {}
    for key in ("essai", "caracteristique"):
        if coordinates.get(key):
            sources.append(str(coordinates.get(key)))
    symbol = ""
    for source in sources:
        found = aggregate_symbol(source)
        if found:
            symbol = found
            break
    if symbol == "masse_volumique_presechee" and stored in _DENSITY_CODES:
        return symbol, stored
    if stored:
        return stored, ""
    if symbol:
        return symbol, ""
    return "", ""


def catalogue_copy(item: dict) -> dict | None:
    """Prépare une copie pour le dictionnaire, sans modifier l'extraction conservée.

    Une correspondance n'est retenue que si elle est déjà explicite, unique,
    ou reconnue par le symbole technique du document.
    """
    resolution = item.get("resolution") or "attente"
    if resolution in {"ecarte", "documentaire"} or _outside_catalogue(item):
        return None
    code = str(item.get("parametre_code") or "").strip()
    effective, stocke = _effective_parameter(item)
    if resolution == "reconnue" and (effective or code):
        return {**item, "parametre_code": effective or code, "correspondance_stockee": stocke, "resolution": "reconnue"}
    if resolution in {"associe", "connu", "synonyme", "cree"} and (code or resolution == "cree"):
        if effective and effective != code:
            return {**item, "parametre_code": effective, "correspondance_stockee": stocke or code}
        return item
    if effective and resolution == "attente":
        return {**item, "parametre_code": effective, "resolution": "associe", "correspondance_stockee": stocke}
    codes = _proposal_codes(item)
    if resolution == "attente" and len(codes) == 1:
        return {**item, "parametre_code": next(iter(codes)), "resolution": "associe"}
    return None


def publication_problems(contenu: dict) -> list[str]:
    problems = []
    family = contenu.get("famille") or {}
    if family.get("statut") != "valide" or not family.get("categorie_code") or not family.get("famille_code"):
        problems.append("La famille et la catégorie doivent être validées. Ouvrez Modifier dans Classification, puis enregistrez le brouillon.")
    situation = contenu.get("_situation") or {}
    confirmation = str((contenu.get("produit") or {}).get("confirmation") or "")
    if situation.get("type") == "identique" and confirmation != "identique":
        problems.append(
            f"Le document de « {situation.get('nom') or 'cette fiche'} » est déjà publié. "
            "Confirmez qu'il s'agit du même document. Aucune seconde fiche n'est créée."
        )
    elif situation.get("type") == "revision" and confirmation not in {"revision", "distincte"}:
        problems.append(
            f"Une fiche publiée porte déjà le nom « {situation.get('nom')} ». "
            "Confirmez s'il s'agit d'une nouvelle révision de cette fiche ou d'un produit distinct."
        )
    ready = []
    for item in contenu.get("resultats") or []:
        prepared = catalogue_copy(item)
        if prepared is None:
            continue
        ready.append(prepared)
        try:
            _require_ready(prepared, _item_label(item, item.get("cle") or "Résultat"))
        except FtpDocumentError as exc:
            problems.append(exc.message)
    problems.extend(_collision_messages(ready))
    for series in contenu.get("series") or []:
        points = []
        for point in series.get("points") or []:
            prepared = catalogue_copy(point)
            if prepared is None:
                continue
            points.append(prepared)
            try:
                _require_ready(prepared, _item_label(point, point.get("cle") or "Point de série"))
            except FtpDocumentError as exc:
                problems.append(exc.message)
        problems.extend(_collision_messages(points))
    return problems


def _insert_result(connection, version_id: int, revision_id: int, parameter_id: int, item: dict, auteur: str, serie_id=None) -> int:
    value = _merged(item)
    presence = value.get("presence") or "inconnue"
    kind = value.get("type_donnee") or "numerique"
    if kind == "numerique" and value.get("valeur") == "":
        value["valeur"] = None
        presence = "absente"
    if kind in {"texte", "classification"} and value.get("valeur_texte") == "":
        value["valeur_texte"] = None
        presence = "absente"
    if kind == "serie":
        kind = "numerique"
    operator = value.get("operateur")
    if presence != "connue":
        operator = None
    status = "ecartee" if item.get("resolution") == "ecarte" else "verifiee"
    now = datetime.now(timezone.utc)
    row = _execute(
        connection,
        """
        INSERT INTO referentiel.resultat (
            version_id, parametre_id, revision_id, serie_id, nature_valeur, type_donnee,
            operateur, presence, statut, valeur_numerique, valeur_min, valeur_max,
            valeur_texte, valeur_bool, empreinte_contexte, parametre_code_fige,
            parametre_libelle_fige, unite_symbole_fige, methode_figee, norme_figee,
            validee_par, date_validation
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            version_id, parameter_id, revision_id, serie_id,
            value.get("nature") or "information",
            kind,
            operator,
            presence,
            status,
            value.get("valeur") if presence == "connue" and kind == "numerique" else None,
            value.get("valeur_min") if presence == "connue" and kind == "intervalle" else None,
            value.get("valeur_max") if presence == "connue" and kind == "intervalle" else None,
            value.get("valeur_texte") if presence == "connue" and kind in {"texte", "classification"} else None,
            value.get("valeur_bool") if presence == "connue" and kind == "booleen" else None,
            _context(value),
            str(item.get("parametre_code") or value.get("parametre_code") or ""),
            str(value.get("libelle") or item.get("parametre_code") or ""),
            str(value.get("unite_originale") or ""),
            str(value.get("methode") or ""),
            str(value.get("norme") or ""),
            auteur,
            now,
        ),
    ).fetchone()
    result_id = int(row[0])
    for condition in value.get("conditions") or []:
        _execute(
            connection,
            """
            INSERT INTO referentiel.resultat_condition
                (resultat_id, code_fige, libelle_fige, valeur_texte)
            VALUES (%s, %s, %s, %s)
            """,
            (result_id, str(condition.get("libelle") or "condition"), str(condition.get("libelle") or ""), str(condition.get("valeur") or "")),
        )
    if item.get("resolution") == "reconnue":
        _execute(
            connection,
            """
            INSERT INTO referentiel.resultat_condition
                (resultat_id, code_fige, libelle_fige, valeur_texte)
            VALUES (%s, %s, %s, %s)
            """,
            (result_id, "correspondance", "Correspondance technique reconnue", "reconnue"),
        )
    return result_id


def _certain_match(rows, name: str) -> tuple[int | None, int]:
    key = _name_key(name)
    if not key:
        return None, 0
    matches = [row for row in rows if _name_key(row[1]) == key]
    if len(matches) == 1:
        return int(matches[0][0]), 1
    return None, len(matches)


def _org_site_pair(name, organisations, sites) -> tuple[int | None, int | None]:
    """Organisation et site certains lorsque le texte est « Organisation Site »."""
    key = _name_key(name)
    if not key:
        return None, None
    candidates = []
    for row in organisations:
        org_key = _name_key(row[1])
        if org_key and (key == org_key or key.startswith(org_key + " ")):
            candidates.append((len(org_key), row, key[len(org_key):].strip()))
    if not candidates:
        return None, None
    best = max(item[0] for item in candidates)
    candidates = [item for item in candidates if item[0] == best]
    if len(candidates) != 1:
        return None, None
    _length, org, remainder = candidates[0]
    if not remainder:
        return int(org[0]), None
    site_matches = [site for site in sites if _name_key(site[1]) == remainder]
    if len(site_matches) != 1:
        return int(org[0]), None
    return int(org[0]), int(site_matches[0][0])


def _role_label(role: str) -> str:
    return {"fabricant": "fabricant", "fournisseur": "fournisseur", "site": "site"}.get(role, role)


def attachment_problems(connection, contenu: dict) -> list[str]:
    """Rattachements à résoudre avant toute écriture de publication."""
    problems = []
    organisations = _execute(connection, "SELECT id, nom FROM referentiel.organisation").fetchall()
    sites = _execute(connection, "SELECT id, nom FROM referentiel.site").fetchall()
    for actor in contenu.get("acteurs") or []:
        name = str(actor.get("nom") or "").strip()
        action = actor.get("action") or "attente"
        if not name or action == "ecarter":
            continue
        role = actor.get("role")
        if role == "site":
            explicit = actor.get("site_id")
            if explicit:
                if _one(connection, "SELECT id FROM referentiel.site WHERE id = %s", (int(explicit),)) is None:
                    problems.append(f"Le site « {name} » désigne un identifiant absent du référentiel.")
                continue
            _chosen, count = _certain_match(sites, name)
            if count == 1:
                continue
            _org_id, paired_site = _org_site_pair(name, organisations, sites)
            if paired_site is not None:
                continue
            if count > 1:
                problems.append(
                    f"Le site « {name} » correspond à plusieurs sites. Choisissez-le dans Organisations et provenance. Aucun doublon n'est créé."
                )
            else:
                problems.append(
                    f"Le site « {name} » n'est pas rattaché. Sélectionnez un site existant ou créez-le. Un site n'est pas une organisation."
                )
        elif role in {"fabricant", "fournisseur"}:
            explicit = actor.get("organisation_id")
            if explicit:
                if _one(connection, "SELECT id FROM referentiel.organisation WHERE id = %s", (int(explicit),)) is None:
                    problems.append(f"Le {_role_label(role)} « {name} » désigne une organisation absente du référentiel.")
                continue
            _chosen, count = _certain_match(organisations, name)
            if count > 1:
                problems.append(
                    f"Le {_role_label(role)} « {name} » correspond à plusieurs organisations. Choisissez l'organisation. Aucun doublon n'est créé."
                )
                continue
            if count == 1 or action == "creer":
                continue
            paired_org, _paired_site = _org_site_pair(name, organisations, sites)
            if paired_org is not None:
                continue
            problems.append(
                f"Le {_role_label(role)} « {name} » n'est pas rattaché à une organisation. "
                "Sélectionnez une organisation existante ou créez-la. Le site de production n'est pas une organisation."
            )
    return problems


def _linked_organisation(connection, actor: dict) -> int:
    explicit = actor.get("organisation_id")
    if explicit:
        found = _one(connection, "SELECT id FROM referentiel.organisation WHERE id = %s", (int(explicit),))
        if found is None:
            raise FtpDocumentError(f"L'organisation « {actor.get('nom') or ''} » est introuvable.")
        _organisation(connection, {**actor, "action": "attente", "nom": _one(connection, "SELECT nom FROM referentiel.organisation WHERE id = %s", (int(found),))})
        return int(found)
    rows = _execute(connection, "SELECT id, nom FROM referentiel.organisation").fetchall()
    chosen, count = _certain_match(rows, actor.get("nom"))
    if count > 1:
        raise FtpDocumentError(f"« {actor.get('nom')} » correspond à plusieurs organisations.")
    if chosen is not None:
        nom = next(row[1] for row in rows if int(row[0]) == chosen)
        _organisation(connection, {**actor, "action": "attente", "nom": nom})
        return chosen
    sites = _execute(connection, "SELECT id, nom FROM referentiel.site").fetchall()
    paired_org, _paired_site = _org_site_pair(actor.get("nom"), rows, sites)
    if paired_org is not None:
        nom = next(row[1] for row in rows if int(row[0]) == paired_org)
        _organisation(connection, {**actor, "action": "attente", "nom": nom})
        return paired_org
    if actor.get("action") == "creer":
        created = _organisation(connection, {**actor, "action": "creer"})
        if created is None:
            raise FtpDocumentError(f"L'organisation « {actor.get('nom')} » n'a pas été créée.")
        return int(created)
    raise FtpDocumentError(
        f"Le {_role_label(actor.get('role') or '')} « {actor.get('nom')} » n'est pas rattaché à une organisation."
    )


def _linked_site(connection, actor: dict) -> int:
    explicit = actor.get("site_id")
    if explicit:
        found = _one(connection, "SELECT id FROM referentiel.site WHERE id = %s", (int(explicit),))
        if found is None:
            raise FtpDocumentError(f"Le site « {actor.get('nom') or ''} » est introuvable.")
        return int(found)
    rows = _execute(connection, "SELECT id, nom FROM referentiel.site").fetchall()
    chosen, count = _certain_match(rows, actor.get("nom"))
    if count > 1:
        raise FtpDocumentError(f"Le site « {actor.get('nom')} » correspond à plusieurs sites.")
    if chosen is None:
        organisations = _execute(connection, "SELECT id, nom FROM referentiel.organisation").fetchall()
        _paired_org, paired_site = _org_site_pair(actor.get("nom"), organisations, rows)
        if paired_site is None:
            raise FtpDocumentError(f"Le site « {actor.get('nom')} » n'est pas rattaché.")
        return paired_site
    return chosen


def _organisation(connection, actor: dict) -> int | None:
    name = str(actor.get("nom") or "").strip()
    if not name:
        return None
    action = actor.get("action") or "attente"
    if action == "ecarter":
        return None
    found = _execute(
        connection,
        "SELECT id FROM referentiel.organisation WHERE lower(nom) = lower(%s)",
        (name,),
    ).fetchone()
    if found is None and action != "creer":
        return None
    if found is None:
        found = _execute(
            connection,
            "INSERT INTO referentiel.organisation (nom) VALUES (%s) RETURNING id",
            (name,),
        ).fetchone()
    organisation_id = int(found[0])
    role = actor.get("role")
    if role in {"fabricant", "fournisseur", "producteur", "distributeur"}:
        stored = "producteur" if role == "fabricant" else role
        if stored == "fabricant":
            stored = "fabricant"
        if role == "fabricant":
            stored = "fabricant"
        _execute(
            connection,
            """
            INSERT INTO referentiel.organisation_role (organisation_id, role)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (organisation_id, "fabricant" if role == "fabricant" else stored),
        )
    return organisation_id


def _laboratory(connection, actor: dict) -> tuple[int | None, int | None]:
    name = str(actor.get("nom") or "").strip()
    if not name:
        return None, None
    action = actor.get("action") or "attente"
    if action == "ecarter":
        return None, None
    explicit = actor.get("laboratoire_id")
    if explicit:
        interne = actor.get("laboratoire_interne")
        if interne is not False:
            found = _one(connection, "SELECT id FROM core.laboratoires WHERE id = %s", (int(explicit),))
            if found is not None:
                return int(found), None
        if interne is not True:
            found = _one(connection, "SELECT id FROM referentiel.laboratoire_externe WHERE id = %s", (int(explicit),))
            if found is not None:
                return None, int(found)
        raise FtpDocumentError(f"Le laboratoire « {name} » est introuvable.")
    if _is_lc2(name):
        row = _execute(
            connection,
            """
            SELECT id FROM core.laboratoires
            WHERE lower(replace(code, '²', '2')) = 'lc2'
               OR lower(replace(nom, '²', '2')) = 'lc2'
            ORDER BY id
            LIMIT 1
            """,
        ).fetchone()
        if row is None:
            raise FtpDocumentError("Le LC² reste à intégrer dans core.laboratoires. Aucune identité temporaire n'est créée.")
        return int(row[0]), None
    internal = _execute(
        connection,
        "SELECT id FROM core.laboratoires WHERE lower(nom) = lower(%s) OR lower(code) = lower(%s)",
        (name, name),
    ).fetchone()
    if internal is not None:
        return int(internal[0]), None
    if action != "creer":
        return None, None
    created = _execute(
        connection,
        "INSERT INTO referentiel.laboratoire_externe (nom) VALUES (%s) RETURNING id",
        (name,),
    ).fetchone()
    return None, int(created[0])


def document_situation(connection, revision_id: int, contenu: dict) -> dict:
    """Signale un document déjà publié ou une fiche de même nom. Ne crée rien."""
    fingerprint = _one(
        connection,
        "SELECT empreinte_sha256 FROM referentiel.revision_documentaire WHERE id = %s",
        (int(revision_id),),
    )
    if fingerprint:
        identical = _execute(
            connection,
            """
            SELECT p.id, p.nom
            FROM referentiel.revision_documentaire revision
            JOIN referentiel.revision_version lien ON lien.revision_id = revision.id
            JOIN referentiel.version_technique version ON version.id = lien.version_id
            JOIN referentiel.produit p ON p.id = version.produit_id
            WHERE revision.empreinte_sha256 = %s
              AND revision.id <> %s
              AND version.statut = 'publiee'
            ORDER BY p.id
            LIMIT 1
            """,
            (fingerprint, int(revision_id)),
        ).fetchone()
        if identical is not None:
            return {"type": "identique", "produit_id": int(identical[0]), "nom": identical[1]}
    name = str((contenu.get("produit") or {}).get("nom") or (contenu.get("identification") or {}).get("designation") or "").strip()
    if name:
        same = _execute(
            connection,
            """
            SELECT p.id, p.nom
            FROM referentiel.produit p
            JOIN referentiel.version_technique version ON version.produit_id = p.id AND version.statut = 'publiee'
            WHERE lower(p.nom) = lower(%s)
            ORDER BY p.id
            LIMIT 1
            """,
            (name,),
        ).fetchone()
        if same is not None:
            return {"type": "revision", "produit_id": int(same[0]), "nom": same[1]}
    return {"type": "nouvelle", "produit_id": None, "nom": name}


def bind_document_reference(connection, revision_id: int, product_id: int, version_id: int) -> bool:
    """Rattache la référence du dépôt à la fiche publiée.

    Le lien documentaire est le contexte durable. Une seule référence, non
    déjà liée à une autre fiche, est mise à jour. Aucune fiche ni version
    n'est créée.
    """
    rows = _execute(
        connection,
        """
        SELECT DISTINCT reference_id
        FROM referentiel.document_lien
        WHERE revision_id = %s AND reference_id IS NOT NULL
        """,
        (int(revision_id),),
    ).fetchall()
    if len(rows) != 1:
        return False
    reference_id = int(rows[0][0])
    current = _execute(
        connection,
        """
        SELECT produit_id, version_id
        FROM referentiel.reference_production
        WHERE id = %s
        """,
        (reference_id,),
    ).fetchone()
    if current is None:
        return False
    linked_product = None if current[0] is None else int(current[0])
    linked_version = None if current[1] is None else int(current[1])
    if linked_product not in (None, int(product_id)):
        return False
    if linked_version not in (None, int(version_id)):
        return False
    if linked_product == int(product_id) and linked_version == int(version_id):
        return False
    updated = _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET produit_id = %s, version_id = %s
        WHERE id = %s
          AND (produit_id IS NULL OR produit_id = %s)
          AND (version_id IS NULL OR version_id = %s)
        """,
        (int(product_id), int(version_id), reference_id, int(product_id), int(version_id)),
    )
    return bool(getattr(updated, "rowcount", 0))


def repair_established_associations(connection) -> int:
    """Répare les références dont le document publié identifie déjà la fiche."""
    rows = _execute(
        connection,
        """
        SELECT lien.revision_id, version.produit_id, version.id
        FROM referentiel.document_lien lien
        JOIN referentiel.revision_version lien_version ON lien_version.revision_id = lien.revision_id
        JOIN referentiel.version_technique version ON version.id = lien_version.version_id
        WHERE lien.reference_id IS NOT NULL
          AND version.statut = 'publiee'
        """,
    ).fetchall()
    grouped: dict[int, set[tuple[int, int]]] = {}
    for revision_id, linked_product, linked_version in rows:
        grouped.setdefault(int(revision_id), set()).add((int(linked_product), int(linked_version)))
    repaired = 0
    for revision_id, pairs in grouped.items():
        if len(pairs) != 1:
            continue
        linked_product, linked_version = next(iter(pairs))
        if bind_document_reference(connection, revision_id, linked_product, linked_version):
            repaired += 1
    return repaired


def publish(connection, revision_id: int, extraction_id: int, auteur: str) -> dict:
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la publication absent.")
    stored = _execute(
        connection,
        """
        SELECT COALESCE(stockage_chemin, ''), COALESCE(taille_octets, 0)
        FROM referentiel.revision_documentaire
        WHERE id = %s
        """,
        (int(revision_id),),
    ).fetchone()
    opened = open_verification(connection, revision_id, extraction_id)
    manual = str((opened.get("contenu") or {}).get("origine") or "") == "manuelle"
    has_original = stored is not None and str(stored[0] or "").strip() and int(stored[1] or 0) > 0
    if stored is None or (not has_original and not manual):
        raise FtpDocumentError("La publication exige le document original déposé.")
    if opened["brouillon"] is None:
        raise FtpDocumentError("Aucun brouillon de vérification.")
    if opened.get("publie"):
        raise FtpDocumentError(
            "Cette vérification est déjà publiée. Consultez la fiche publiée, ou préparez une nouvelle version technique."
        )
    contenu = opened["contenu"]
    situation = document_situation(connection, int(revision_id), contenu)
    contenu = {**contenu, "_situation": situation}
    problems = publication_problems(contenu)
    if problems:
        raise FtpDocumentError("\n".join(problems))
    family = contenu.get("famille") or {}
    product_choice = dict(contenu.get("produit") or {})
    confirmation = str(product_choice.get("confirmation") or "")
    if situation.get("type") == "identique" and confirmation == "identique":
        version_id = _one(
            connection,
            """
            SELECT version.id
            FROM referentiel.version_technique version
            WHERE version.produit_id = %s AND version.statut = 'publiee'
            ORDER BY version.numero DESC
            LIMIT 1
            """,
            (int(situation["produit_id"]),),
        )
        product_id = int(situation["produit_id"])
        rattache = False
        if version_id is not None:
            try:
                rattache = bind_document_reference(connection, int(revision_id), product_id, int(version_id))
                connection.commit()
            except Exception:
                _rollback(connection)
                raise
        return {
            "produit_id": product_id,
            "version_id": int(version_id),
            "publie": True,
            "identique": True,
            "rattache": rattache,
        }
    if situation.get("type") == "revision" and confirmation == "revision":
        product_choice["action"] = "rattacher"
        product_choice["produit_id"] = situation["produit_id"]
    linked_product = _reference_product(connection, int(revision_id))
    if linked_product is not None:
        product_choice["action"] = "rattacher"
        product_choice["produit_id"] = linked_product
    elif product_choice.get("action") != "rattacher":
        product_choice["action"] = "creer"
    links = attachment_problems(connection, contenu)
    if links:
        raise FtpDocumentError("\n".join(links))
    try:
        category_id = _one(
            connection,
            """
            SELECT c.id
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = %s AND c.code = %s
            """,
            (family["famille_code"], family["categorie_code"]),
        )
        if category_id is None:
            raise FtpDocumentError("Catégorie introuvable.")
        if product_choice["action"] == "rattacher":
            product_id = int(product_choice.get("produit_id") or 0)
            if _one(connection, "SELECT id FROM referentiel.produit WHERE id = %s", (product_id,)) is None:
                raise FtpDocumentError("Produit introuvable.")
        else:
            name = str(product_choice.get("nom") or contenu.get("identification", {}).get("designation") or "").strip()
            if not name:
                raise FtpDocumentError("Nom de produit absent.")
            product_id = int(_execute(
                connection,
                """
                INSERT INTO referentiel.produit (categorie_id, nom, origine_recyclee)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (category_id, name, bool(product_choice.get("origine_recyclee"))),
            ).fetchone()[0])
        formulation_id = None
        formulations = contenu.get("formulations") or []
        if formulations:
            label = str(formulations[0].get("designation") or "").strip()
            if label:
                created = _execute(
                    connection,
                    """
                    INSERT INTO referentiel.formulation (produit_id, nom)
                    VALUES (%s, %s)
                    ON CONFLICT (produit_id, nom) DO NOTHING
                    RETURNING id
                    """,
                    (product_id, label),
                ).fetchone()
                formulation_id = int(created[0]) if created else int(_one(
                    connection,
                    "SELECT id FROM referentiel.formulation WHERE produit_id = %s AND nom = %s",
                    (product_id, label),
                ))
        for actor in contenu.get("acteurs") or []:
            if not str(actor.get("nom") or "").strip():
                continue
            if actor.get("action") == "ecarter":
                continue
            if actor.get("role") in {"laboratoire_essais", "laboratoire_formulateur", "laboratoire_controle", "laboratoire_emetteur"}:
                internal, external = _laboratory(connection, actor)
                if actor.get("role") == "laboratoire_essais" and (internal is not None or external is not None):
                    _execute(
                        connection,
                        """
                        INSERT INTO referentiel.laboratoire_intervention
                            (portee, revision_id, laboratoire_id, laboratoire_externe_id)
                        VALUES ('document', %s, %s, %s)
                        """,
                        (int(revision_id), internal, external),
                    )
                actor["_interne"] = internal
                actor["_externe"] = external
            elif actor.get("role") == "site":
                site_id = _linked_site(connection, actor)
                _execute(
                    connection,
                    """
                    INSERT INTO referentiel.produit_site (produit_id, site_id)
                    VALUES (%s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    (product_id, site_id),
                )
            elif actor.get("role") in {"fabricant", "fournisseur"}:
                organisation_id = _linked_organisation(connection, actor)
                role = "fabricant" if actor["role"] == "fabricant" else "fournisseur"
                _execute(
                    connection,
                    """
                    INSERT INTO referentiel.produit_organisation (produit_id, organisation_id, role)
                    VALUES (%s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    (product_id, organisation_id, role),
                )
            else:
                _organisation(connection, actor)
        numero = int(_one(
            connection,
            "SELECT COALESCE(MAX(numero), 0) + 1 FROM referentiel.version_technique WHERE produit_id = %s",
            (product_id,),
        ))
        version_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.version_technique (produit_id, formulation_id, numero, statut)
            VALUES (%s, %s, %s, 'brouillon')
            RETURNING id
            """,
            (product_id, formulation_id, numero),
        ).fetchone()[0])
        now = datetime.now(timezone.utc)
        _execute(
            connection,
            """
            INSERT INTO referentiel.version_validateur (version_id, personne_email, valide_le)
            VALUES (%s, %s, %s)
            """,
            (version_id, author, now),
        )
        _write_measures(connection, version_id, int(revision_id), contenu, author)
        _execute(
            connection,
            """
            INSERT INTO referentiel.revision_version (revision_id, version_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (int(revision_id), version_id),
        )
        from app.services.ftp_exploitation import persist_published_snapshot
        persist_published_snapshot(connection, version_id, int(revision_id), contenu, author)
        _execute(
            connection,
            """
            UPDATE referentiel.version_technique
            SET statut = 'publiee', publiee_par = %s, date_publication = %s, date_validation = %s
            WHERE id = %s
            """,
            (author, now, now, version_id),
        )
        _execute(
            connection,
            """
            INSERT INTO referentiel.evenement (version_id, revision_id, type_evenement, auteur, detail)
            VALUES (%s, %s, 'publication', %s, %s)
            """,
            (version_id, int(revision_id), author, "Publication explicite de la vérification."),
        )
        from app.services.ftp_annuaire import LAB_ROLES, apply_complement
        for actor in contenu.get("acteurs") or []:
            mapped = LAB_ROLES.get(actor.get("role"))
            if not mapped or (actor.get("_interne") is None and actor.get("_externe") is None):
                continue
            _execute(
                connection,
                """
                INSERT INTO referentiel.version_laboratoire
                    (version_id, role, laboratoire_id, laboratoire_externe_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT ON CONSTRAINT version_laboratoire_identite_uq DO NOTHING
                """,
                (version_id, mapped, actor.get("_interne"), actor.get("_externe")),
            )
        apply_complement(connection, product_id, version_id, int(revision_id), formulation_id, contenu, author)
        if product_choice.get("action") == "rattacher":
            _execute(
                connection,
                """
                UPDATE referentiel.version_technique
                SET statut = 'archivee'
                WHERE produit_id = %s AND statut = 'publiee' AND id <> %s
                """,
                (product_id, version_id),
            )
        rattache = bind_document_reference(connection, int(revision_id), product_id, version_id)
        connection.commit()
    except Exception:
        _rollback(connection)
        raise
    return {"produit_id": product_id, "version_id": version_id, "publie": True, "rattache": rattache}


def _published_product(connection, revision_id: int) -> int | None:
    found = _one(
        connection,
        """
        SELECT version.produit_id
        FROM referentiel.revision_version lien
        JOIN referentiel.version_technique version ON version.id = lien.version_id
        WHERE lien.revision_id = %s AND version.statut = 'publiee'
        ORDER BY version.numero DESC
        LIMIT 1
        """,
        (int(revision_id),),
    )
    return None if found is None else int(found)


def _revision_products(connection, revision_id: int) -> list:
    row = _execute(
        connection,
        """
        SELECT contenu
        FROM referentiel.verification_brouillon
        WHERE revision_id = %s
        ORDER BY enregistre_le DESC
        LIMIT 1
        """,
        (int(revision_id),),
    ).fetchone()
    contenu = row[0] if row else None
    if isinstance(contenu, str):
        contenu = json.loads(contenu)
    if isinstance(contenu, dict) and contenu.get("produits"):
        return list(contenu.get("produits") or [])
    interpreted = _execute(
        connection,
        """
        SELECT interpretation
        FROM referentiel.extraction
        WHERE revision_id = %s AND statut = 'interpretee'
        ORDER BY id DESC
        LIMIT 1
        """,
        (int(revision_id),),
    ).fetchone()
    data = interpreted[0] if interpreted else None
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, dict):
        return list(data.get("produits") or [])
    return []


def treatment_complete(products: list, published_count: int) -> bool:
    """Une révision à plusieurs produits reste ouverte tant qu'une décision manque."""
    if published_count < 1:
        return False
    items = list(products or [])
    if len(items) <= 1:
        return True
    decided = {"creer", "rattacher", "ecarter", "publie"}
    needing_publication = 0
    for product in items:
        action = str((product or {}).get("action") or (product or {}).get("decision") or "")
        if action not in decided:
            return False
        if action in {"creer", "rattacher", "publie"}:
            needing_publication += 1
    return published_count >= needing_publication


def treatment_statut(connection, revision_id: int, extraction_statut: str) -> str:
    if extraction_statut == "ecartee":
        return "ecartee"
    if extraction_statut != "interpretee":
        return extraction_statut or "recue"
    published = int(_one(
        connection,
        """
        SELECT COUNT(*)
        FROM referentiel.revision_version lien
        JOIN referentiel.version_technique version ON version.id = lien.version_id
        WHERE lien.revision_id = %s AND version.statut = 'publiee'
        """,
        (int(revision_id),),
    ) or 0)
    if treatment_complete(_revision_products(connection, revision_id), published):
        return "traitee"
    return "interpretee"


def _stored_scalar(value):
    if isinstance(value, Decimal):
        return float(value)
    return value


def _draft_context(connection, revision_id: int) -> dict:
    row = _execute(
        connection,
        """
        SELECT contenu
        FROM referentiel.verification_brouillon
        WHERE revision_id = %s
        ORDER BY enregistre_le DESC
        LIMIT 1
        """,
        (int(revision_id),),
    ).fetchone()
    contenu = row[0] if row else {}
    if isinstance(contenu, str):
        contenu = json.loads(contenu)
    return contenu if isinstance(contenu, dict) else {}


def _documentary_point(item: dict, index: int, family: str) -> dict | None:
    if catalogue_copy(item) is not None or item.get("resolution") == "ecarte":
        return None
    value = _merged(item)
    if value.get("presence") in {"absente", "inconnue"} and value.get("nature") not in {"exigence", "minimale", "maximale"}:
        return None
    if value.get("valeur") in (None, "") and not value.get("valeur_texte") and value.get("nature") not in {"exigence", "minimale", "maximale"}:
        label = str(value.get("libelle") or "").strip()
        if not label:
            return None
    return {
        "id": f"documentaire-{family}-{index}",
        "libelle": value.get("libelle") or "",
        "nature": value.get("nature") or "information",
        "presence": value.get("presence") or "connue",
        "statut": "documentaire",
        "valeur": value.get("valeur") if value.get("valeur") not in (None, "") else value.get("valeur_texte"),
        "unite": value.get("unite_originale") or value.get("unite") or "",
        "methode": value.get("methode") or "",
        "norme": value.get("norme") or "",
        "operateur": value.get("operateur"),
        "conditions": value.get("conditions") or [],
        "coordonnees": value.get("coordonnees") or {},
        "parametre_code": "",
    }


def documentary_condition_labels(draft: dict) -> set[str]:
    """Libellés classés condition ou en-tête dans la représentation documentaire."""
    labels = set()
    for item in (draft or {}).get("resultats") or []:
        original = item.get("original") or {}
        corrected = item.get("corrige") or {}
        section = str(item.get("section") or "")
        nature = str(corrected.get("nature") or original.get("nature") or "")
        if section not in {"documentaire", "condition", "applicabilite"} and nature not in {"condition_essai", "en_tete"}:
            continue
        label = str(corrected.get("libelle") or original.get("libelle") or "").strip()
        if label:
            labels.add(label)
    return labels


def documentary_results(draft: dict) -> list:
    """Valeurs fidèles au document qui ne sont pas devenues des paramètres."""
    found = []
    for index, item in enumerate((draft or {}).get("resultats") or []):
        section = str(item.get("section") or "")
        nature = str(((item.get("corrige") or {}).get("nature") or (item.get("original") or {}).get("nature") or ""))
        if section in {"documentaire", "condition", "applicabilite"} or nature in {"condition_essai", "en_tete"}:
            continue
        point = _documentary_point(item, index, "resultat")
        if point is not None:
            found.append(point)
    return found


def documentary_series(draft: dict) -> list:
    """Relit les points documentaires conservés dans le brouillon, sans les transformer en paramètres."""
    found = []
    for item in (draft or {}).get("series") or []:
        original = item.get("original") or {}
        points = []
        for index, point in enumerate(item.get("points") or []):
            if point.get("resolution") == "ecarte" or catalogue_copy(point) is not None:
                continue
            value = _merged(point)
            if value.get("presence") in {"absente", "inconnue"}:
                points.append({
                    "id": f"documentaire-{original.get('famille_serie') or 'serie'}-{index}",
                    "libelle": value.get("libelle") or "",
                    "presence": value.get("presence"),
                    "valeur": None,
                    "unite": value.get("unite_originale") or value.get("unite") or "",
                    "coordonnees": value.get("coordonnees") or {},
                })
                continue
            boolean = value.get("valeur_bool")
            has_boolean = boolean is not None or value.get("type_donnee") == "booleen"
            if value.get("valeur") in (None, "") and not value.get("valeur_texte") and not has_boolean:
                continue
            shown = value.get("valeur")
            if shown in (None, ""):
                shown = value.get("valeur_texte")
            if shown in (None, "") and has_boolean:
                shown = "Oui" if boolean else "Non"
            kept = {
                "id": f"documentaire-{original.get('famille_serie') or 'serie'}-{index}",
                "libelle": value.get("libelle") or "",
                "presence": value.get("presence") or "connue",
                "valeur": shown,
                "unite": value.get("unite_originale") or value.get("unite") or "",
                "coordonnees": value.get("coordonnees") or {},
            }
            if value.get("operateur"):
                kept["operateur"] = value.get("operateur")
            points.append(kept)
        if points:
            found.append({
                "famille_serie": original.get("famille_serie") or "autre",
                "libelle": original.get("libelle") or "",
                "points": points,
            })
    return found


def published_representation(draft: dict | None) -> dict:
    """Représentation publiée, distincte d'une correction en cours."""
    if not isinstance(draft, dict):
        return {}
    correction = draft.get("_correction") or {}
    if correction.get("active") and isinstance(correction.get("origine"), dict):
        return copy.deepcopy(correction["origine"])
    return {key: value for key, value in draft.items() if key != "_correction"}


_PERFORMANCE_SERIES = {"pcg", "ornierage", "module", "fatigue"}


def _measured_series(series: list) -> list:
    kept = []
    for item in series:
        if item.get("famille_serie") not in _PERFORMANCE_SERIES:
            kept.append(item)
            continue
        if any(point.get("valeur") not in (None, "") for point in item.get("points") or []):
            kept.append(item)
    return kept


def _latest_extraction_id(connection, revision_id):
    if not revision_id:
        return None
    value = _one(
        connection,
        "SELECT id FROM referentiel.extraction WHERE revision_id = %s ORDER BY id DESC LIMIT 1",
        (int(revision_id),),
    )
    return None if value is None else int(value)


def _availability(connection, version_id: int) -> str:
    if not _column_ready(connection, "version_technique", "disponibilite"):
        return "disponible"
    value = _one(
        connection,
        "SELECT disponibilite FROM referentiel.version_technique WHERE id = %s",
        (int(version_id),),
    )
    return value or "disponible"


def _documented_rate(value):
    """Le taux du catalogue est un texte. Une chaine vide n'est pas un zero."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _production_context(connection, product_id: int) -> dict:
    type_name = "''"
    type_join = ""
    if _column_ready(connection, "reference_production", "type_produit_id"):
        type_name = "COALESCE(tp.libelle, '')"
        type_join = "LEFT JOIN referentiel.type_produit tp ON tp.id = r.type_produit_id"
    rate_name = "NULL"
    if _column_ready(connection, "reference_production", "taux_recyclage"):
        rate_name = "r.taux_recyclage"
    row = _execute(
        connection,
        f"""
        SELECT r.id, r.code, r.catalogue_id, s.id, s.nom,
               CASE
                   WHEN o.id IS NULL THEN ''
                   WHEN btrim(COALESCE(o.sigle, '')) <> '' THEN o.sigle
                   ELSE o.nom
               END,
               o.id,
               COALESCE(r.appellation_francaise, ''),
               COALESCE(r.appellation_europeenne, ''),
               COALESCE(r.designation_commerciale, ''),
               COALESCE(r.famille, ''),
               COALESCE(r.categorie, ''),
               {type_name},
               COALESCE(c.titre, ''),
               {rate_name}
        FROM referentiel.reference_production r
        LEFT JOIN referentiel.site s ON s.id = r.site_id
        LEFT JOIN LATERAL (
            SELECT so.organisation_id
            FROM referentiel.site_organisation so
            WHERE so.site_id = r.site_id
            ORDER BY CASE so.role WHEN 'exploitant' THEN 0 ELSE 1 END, so.organisation_id
            LIMIT 1
        ) site_org ON true
        LEFT JOIN referentiel.catalogue_production c ON c.id = r.catalogue_id
        LEFT JOIN referentiel.organisation o ON o.id = COALESCE(c.organisation_id, site_org.organisation_id)
        {type_join}
        WHERE r.produit_id = %s
        ORDER BY r.code, r.id
        LIMIT 1
        """,
        (int(product_id),),
    ).fetchone()
    if row is None:
        return {}
    return {
        "reference_id": int(row[0]),
        "code": row[1] or "",
        "catalogue_id": None if row[2] is None else int(row[2]),
        "site_id": None if row[3] is None else int(row[3]),
        "site": row[4] or "",
        "organisation": row[5] or "",
        "organisation_id": None if row[6] is None else int(row[6]),
        "appellation_francaise": row[7] or "",
        "appellation_europeenne": row[8] or "",
        "designation_commerciale": row[9] or "",
        "famille": row[10] or "",
        "categorie": row[11] or "",
        "type": row[12] or "",
        "catalogue": row[13] or "",
        "taux_recyclage": _documented_rate(row[14]),
    }


def _reference_product(connection, revision_id: int) -> int | None:
    """Produit déjà créé pour la référence déposée. La publication le complète."""
    found = _one(
        connection,
        """
        SELECT r.produit_id
        FROM referentiel.document_lien lien
        JOIN referentiel.reference_production r ON r.id = lien.reference_id
        WHERE lien.revision_id = %s AND r.produit_id IS NOT NULL
        ORDER BY r.id
        LIMIT 1
        """,
        (int(revision_id),),
    )
    return None if found is None else int(found)


def _column_ready(connection, table: str, column: str) -> bool:
    return _one(
        connection,
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    ) is not None


def _base_product_sheet(connection, row) -> dict:
    """FTP de base : identité seule, sans document original ni version publiée."""
    product_id = int(row[0])
    from app.services.ftp_annuaire import _product_organisations
    sites = [{"id": int(item[0]), "nom": item[1]} for item in _execute(
        connection,
        """
        SELECT s.id, s.nom FROM referentiel.produit_site lien
        JOIN referentiel.site s ON s.id = lien.site_id
        WHERE lien.produit_id = %s
        ORDER BY s.nom
        """,
        (product_id,),
    ).fetchall()]
    return {
        "id": product_id,
        "nom": row[1],
        "statut": row[2],
        "origine_recyclee": bool(row[3]),
        "famille_code": row[4],
        "famille_libelle": row[5],
        "categorie_code": row[6],
        "categorie_libelle": row[7],
        "reference": "",
        "numero_document": "",
        "domaine": "",
        "numero_ftp": None if row[11] is None else int(row[11]),
        "identifiant": "",
        "base": True,
        "publiee": False,
        "revision_id": None,
        "representation": {},
        "correction_en_cours": False,
        "disponibilite": "",
        "contexte": _production_context(connection, product_id),
        "version": None,
        "fabricants": _product_organisations(connection, product_id, "fabricant"),
        "fournisseurs": _product_organisations(connection, product_id, "fournisseur"),
        "sites": sites,
        "emetteurs": [],
        "formulations": [],
        "resultats": [],
        "series": [],
        "documents": [],
        "versions": [],
        "historique": [],
        "complements": [],
    }


def product_sheet(connection, product_id: int) -> dict:
    row = _execute(
        connection,
        """
        SELECT p.id, p.nom, p.statut, p.origine_recyclee, f.code, f.libelle, c.code, c.libelle,
               v.id, v.numero, v.statut, p.numero_ftp
        FROM referentiel.produit p
        JOIN referentiel.categorie c ON c.id = p.categorie_id
        JOIN referentiel.famille f ON f.id = c.famille_id
        LEFT JOIN LATERAL (
            SELECT id, numero, statut
            FROM referentiel.version_technique
            WHERE produit_id = p.id AND statut = 'publiee'
            ORDER BY numero DESC
            LIMIT 1
        ) v ON true
        WHERE p.id = %s
        """,
        (int(product_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Fiche publiée introuvable.")
    if row[8] is None:
        return _base_product_sheet(connection, row)
    version_id = int(row[8])
    revision_id = _one(
        connection,
        "SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s ORDER BY revision_id DESC LIMIT 1",
        (version_id,),
    )
    stored = _draft_context(connection, int(revision_id)) if revision_id else {}
    draft = published_representation(stored)
    correction_en_cours = bool((stored or {}).get("_correction", {}).get("active"))
    identification = draft.get("identification") or {}
    from app.services.ftp_exploitation import complements_by_code, documentary_from_complements, version_validity
    from datetime import date
    grouped = complements_by_code(connection, version_id)
    if grouped.get("reference"):
        identification = {**identification, "reference": grouped["reference"][-1]}
    if grouped.get("numero_document") and not (identification.get("numero_document") or identification.get("numero_ftp")):
        identification = {**identification, "numero_document": grouped["numero_document"][-1]}
    if "designation_commerciale" in grouped:
        identification = {**identification, "designation_commerciale": grouped["designation_commerciale"][-1]}
    from app.services.ftp_annuaire import _product_organisations
    fabricants = _product_organisations(connection, int(product_id), "fabricant")
    fournisseurs = _product_organisations(connection, int(product_id), "fournisseur")
    sites = [{"id": int(item[0]), "nom": item[1]} for item in _execute(
        connection,
        """
        SELECT s.id, s.nom FROM referentiel.produit_site lien
        JOIN referentiel.site s ON s.id = lien.site_id
        WHERE lien.produit_id = %s
        ORDER BY s.nom
        """,
        (int(product_id),),
    ).fetchall()]
    for actor in draft.get("acteurs") or []:
        if actor.get("action") in {"attente", "ecarter"} or not str(actor.get("nom") or "").strip():
            continue
        name = str(actor["nom"]).strip()
        if actor.get("role") == "fabricant" and name not in [item["nom"] for item in fabricants]:
            fabricants.append({"id": None, "nom": name})
        elif actor.get("role") == "fournisseur" and name not in [item["nom"] for item in fournisseurs]:
            fournisseurs.append({"id": None, "nom": name})
        elif actor.get("role") == "site" and name not in [item["nom"] for item in sites]:
            sites.append({"id": None, "nom": name})
    formulations = [
        {"id": int(item[0]), "nom": item[1]}
        for item in _execute(
            connection,
            "SELECT id, nom FROM referentiel.formulation WHERE produit_id = %s ORDER BY nom",
            (int(product_id),),
        ).fetchall()
    ]
    known_formulations = {item["nom"] for item in formulations}
    for item in (draft.get("resultats") or []):
        label = str((item.get("original") or {}).get("libelle") or "").strip()
        folded = label.lower()
        if "formulation de niveau" not in folded and "niveau de formulation" not in folded:
            continue
        if label and label not in known_formulations:
            formulations.append({"id": 0, "nom": label})
            known_formulations.add(label)
    if not formulations:
        formulations = [
            {"id": index + 1, "nom": item.get("designation") or item.get("nom") or "Formulation"}
            for index, item in enumerate(draft.get("formulations") or [])
            if item.get("designation") or item.get("nom")
        ]
    results = []
    for item in _execute(
        connection,
        """
        SELECT r.id, r.parametre_libelle_fige, r.nature_valeur, r.presence, r.statut,
               r.valeur_numerique, r.valeur_texte, r.unite_symbole_fige, r.methode_figee, r.norme_figee,
               r.operateur, r.type_donnee, r.valeur_min, r.valeur_max,
               COALESCE(r.parametre_code_fige, ''), COALESCE(parametre.code, '')
        FROM referentiel.resultat r
        LEFT JOIN referentiel.parametre parametre ON parametre.id = r.parametre_id
        WHERE r.version_id = %s AND r.serie_id IS NULL
        ORDER BY r.id
        """,
        (version_id,),
    ).fetchall():
        conditions = [
            {"libelle": condition[0], "valeur": condition[1]}
            for condition in _execute(
                connection,
                """
                SELECT libelle_fige, valeur_texte
                FROM referentiel.resultat_condition
                WHERE resultat_id = %s
                ORDER BY id
                """,
                (int(item[0]),),
            ).fetchall()
        ]
        results.append({
            "id": int(item[0]),
            "libelle": item[1],
            "nature": item[2],
            "presence": item[3],
            "statut": item[4],
            "valeur": _stored_scalar(item[5]) if item[5] is not None else item[6],
            "unite": item[7],
            "methode": item[8],
            "norme": item[9],
            "operateur": item[10],
            "type_donnee": item[11],
            "valeur_min": _stored_scalar(item[12]) if item[12] is not None else None,
            "valeur_max": _stored_scalar(item[13]) if item[13] is not None else None,
            "parametre_code_fige": item[14] or "",
            "parametre_code": item[15] or item[14] or "",
            "conditions": conditions,
        })
    known = {(item["libelle"], item["valeur"]) for item in results}
    extras = documentary_from_complements(grouped) or documentary_results(draft)
    for extra in extras:
        if (extra["libelle"], extra["valeur"]) in known:
            continue
        results.append(extra)
        known.add((extra["libelle"], extra["valeur"]))
    conditions = documentary_condition_labels(draft)
    results = [item for item in results if str(item.get("libelle") or "").strip() not in conditions]
    series = []
    for item in _execute(
        connection,
        """
        SELECT id, famille_serie, libelle, methode_figee, norme_figee
        FROM referentiel.serie
        WHERE version_id = %s
        ORDER BY id
        """,
        (version_id,),
    ).fetchall():
        axes = [
            {"nom": axis[0], "unite": axis[1]}
            for axis in _execute(
                connection,
                "SELECT nom, unite_symbole_fige FROM referentiel.serie_axe WHERE serie_id = %s ORDER BY ordre",
                (int(item[0]),),
            ).fetchall()
        ]
        points = []
        for point in _execute(
            connection,
            """
            SELECT resultat.id, resultat.parametre_libelle_fige, resultat.presence, resultat.valeur_numerique,
                   resultat.valeur_texte, resultat.unite_symbole_fige, resultat.type_donnee, resultat.valeur_min,
                   resultat.valeur_max, resultat.operateur, COALESCE(resultat.parametre_code_fige, ''),
                   COALESCE(parametre.code, '')
            FROM referentiel.resultat resultat
            LEFT JOIN referentiel.parametre parametre ON parametre.id = resultat.parametre_id
            WHERE resultat.serie_id = %s
            ORDER BY resultat.id
            """,
            (int(item[0]),),
        ).fetchall():
            coordinates = {}
            for coordinate in _execute(
                connection,
                """
                SELECT axe.nom, coord.valeur_numerique, coord.valeur_texte
                FROM referentiel.resultat_coordonnee coord
                JOIN referentiel.serie_axe axe ON axe.id = coord.axe_id
                WHERE coord.resultat_id = %s
                ORDER BY axe.ordre
                """,
                (int(point[0]),),
            ).fetchall():
                coordinates[coordinate[0]] = _stored_scalar(coordinate[1]) if coordinate[1] is not None else coordinate[2]
            points.append({
                "id": int(point[0]),
                "libelle": point[1],
                "presence": point[2],
                "valeur": _stored_scalar(point[3]) if point[3] is not None else point[4],
                "unite": point[5],
                "type_donnee": point[6],
                "valeur_min": _stored_scalar(point[7]) if point[7] is not None else None,
                "valeur_max": _stored_scalar(point[8]) if point[8] is not None else None,
                "operateur": point[9],
                "parametre_code_fige": point[10] or "",
                "parametre_code": point[11] or point[10] or "",
                "coordonnees": coordinates,
            })
        series.append({
            "id": int(item[0]),
            "famille_serie": item[1],
            "libelle": item[2],
            "methode": item[3],
            "norme": item[4],
            "axes": axes,
            "points": points,
        })
    for extra in documentary_series(draft):
        current = next(
            (
                item for item in series
                if item["famille_serie"] == extra["famille_serie"] and item["libelle"] == extra["libelle"] and not item["points"]
            ),
            None,
        )
        if current is not None:
            current["points"] = extra["points"]
        else:
            series.append({
                "id": extra["libelle"] or extra["famille_serie"],
                "famille_serie": extra["famille_serie"],
                "libelle": extra["libelle"],
                "methode": "",
                "norme": "",
                "axes": [],
                "points": extra["points"],
            })
    documents = []
    if revision_id:
        document = _execute(
            connection,
            """
            SELECT r.id, r.nom_original, r.numero, d.titre, COALESCE(r.indice_texte, ''), COALESCE(r.empreinte_sha256, '')
            FROM referentiel.revision_documentaire r
            JOIN referentiel.document d ON d.id = r.document_id
            WHERE r.id = %s
            """,
            (int(revision_id),),
        ).fetchone()
        if document:
            documents.append({
                "id": int(document[0]),
                "nom_original": document[1],
                "numero": int(document[2]),
                "titre": document[3],
                "indice_texte": document[4] or "",
                "empreinte_sha256": document[5] or "",
            })
    versions = [
        {
            "id": int(item[0]),
            "numero": int(item[1]),
            "statut": item[2],
            "date_publication": item[3].isoformat() if item[3] is not None else "",
            "identifiant": ftp_identifiant(row[11], item[1]),
        }
        for item in _execute(
            connection,
            """
            SELECT id, numero, statut, date_publication
            FROM referentiel.version_technique
            WHERE produit_id = %s
            ORDER BY numero
            """,
            (int(product_id),),
        ).fetchall()
    ]
    historique = []
    if revision_id:
        historique = [
            {
                "type": item[0],
                "auteur": item[1],
                "survenu_le": item[2].isoformat() if item[2] is not None else "",
                "detail": item[3],
            }
            for item in _execute(
                connection,
                """
                SELECT type_evenement, auteur, survenu_le, detail
                FROM referentiel.evenement
                WHERE revision_id = %s OR version_id = %s
                ORDER BY survenu_le, id
                """,
                (int(revision_id), version_id),
            ).fetchall()
        ]
    payload = {
        "id": int(row[0]),
        "nom": row[1],
        "statut": row[2],
        "origine_recyclee": bool(row[3]),
        "famille_code": row[4],
        "famille_libelle": row[5],
        "categorie_code": row[6],
        "categorie_libelle": row[7],
        "reference": identification.get("reference") or "",
        "designation_commerciale": (grouped.get("designation_commerciale") or [identification.get("designation_commerciale") or ""])[-1].strip(),
        "numero_document": _documentary_number(
            identification.get("numero_ftp") or identification.get("numero_document") or "",
            row[11],
            row[9],
        ),
        "domaine": " ; ".join(grouped.get("domaine_emploi") or [str(item) for item in (draft.get("domaines_emploi") or []) if str(item).strip()]),
        "numero_ftp": int(row[11]),
        "identifiant": ftp_identifiant(row[11], row[9]),
        "revision_id": None if revision_id is None else int(revision_id),
        "extraction_id": _latest_extraction_id(connection, revision_id),
        "engagement": version_validity(connection, version_id, date.today().isoformat()) if (version_validity(connection, version_id, date.today().isoformat()).get("fin") or grouped.get("engagement")) else engagement_status(draft),
        "empreinte_sha256": documents[0]["empreinte_sha256"] if documents else "",
        "representation": draft if draft else None,
        "correction_en_cours": correction_en_cours,
        "disponibilite": _availability(connection, version_id),
        "contexte": _production_context(connection, int(product_id)),
        "version": {
            "id": version_id,
            "numero": int(row[9]),
            "statut": row[10],
            "identifiant": ftp_identifiant(row[11], row[9]),
            "disponibilite": _availability(connection, version_id),
        },
        "fabricants": fabricants,
        "fournisseurs": fournisseurs,
        "sites": sites,
        "emetteurs": [
            str(actor.get("nom")).strip()
            for actor in (draft.get("acteurs") or [])
            if actor.get("role") == "emetteur" and actor.get("action") not in {"attente", "ecarter"} and str(actor.get("nom") or "").strip()
        ],
        "formulations": formulations,
        "resultats": results,
        "series": _measured_series(series),
        "documents": documents,
        "versions": versions,
        "historique": historique,
        "complements": [
            {
                "code": item[0],
                "valeur": item[1],
                "provenance": item[2],
                "auteur": item[3],
                "enregistre_le": item[4].isoformat() if item[4] is not None else "",
                "source": item[5],
            }
            for item in _execute(
                connection,
                """
                SELECT code, valeur, provenance, auteur, enregistre_le, source
                FROM referentiel.information_complementaire
                WHERE version_id = %s
                ORDER BY id
                """,
                (version_id,),
            ).fetchall()
        ],
    }
    if not sheet_draft_ready(draft):
        from app.services.ftp_exploitation import business_representation
        payload["representation"] = business_representation(payload)
    return payload


def sheet_draft_ready(draft: dict | None) -> bool:
    if not isinstance(draft, dict) or not draft:
        return False
    return bool(draft.get("resultats") or draft.get("series") or draft.get("identification") or draft.get("produit"))


def withdrawal_preview(connection, product_id: int) -> dict:
    product = _execute(
        connection,
        "SELECT id, nom FROM referentiel.produit WHERE id = %s",
        (int(product_id),),
    ).fetchone()
    if product is None:
        raise FtpDocumentError("Fiche introuvable.")
    versions = [
        {"id": int(item[0]), "numero": int(item[1])}
        for item in _execute(
            connection,
            """
            SELECT id, numero FROM referentiel.version_technique
            WHERE produit_id = %s AND statut = 'publiee'
            ORDER BY numero
            """,
            (int(product_id),),
        ).fetchall()
    ]
    documents = [
        {"revision_id": int(item[0]), "nom_original": item[1], "empreinte_sha256": item[2]}
        for item in _execute(
            connection,
            """
            SELECT revision.id, revision.nom_original, revision.empreinte_sha256
            FROM referentiel.revision_version lien
            JOIN referentiel.revision_documentaire revision ON revision.id = lien.revision_id
            JOIN referentiel.version_technique version ON version.id = lien.version_id
            WHERE version.produit_id = %s
            ORDER BY revision.id
            """,
            (int(product_id),),
        ).fetchall()
    ]
    references = [
        {"id": int(item[0]), "code": item[1], "catalogue_id": int(item[2])}
        for item in _execute(
            connection,
            """
            SELECT id, code, catalogue_id
            FROM referentiel.reference_production
            WHERE produit_id = %s
            ORDER BY id
            """,
            (int(product_id),),
        ).fetchall()
    ]
    return {
        "produit_id": int(product[0]),
        "nom": product[1],
        "versions": versions,
        "documents": documents,
        "references": references,
        "bloquant": [],
    }


def withdraw_published(connection, product_id: int, auteur: str, motif: str) -> dict:
    author = str(auteur or "").strip()
    reason = str(motif or "").strip()
    if not author:
        raise FtpDocumentError("Auteur du retrait absent.")
    if not reason:
        raise FtpDocumentError("Le motif du retrait est requis.")
    preview = withdrawal_preview(connection, product_id)
    if preview["bloquant"]:
        raise FtpDocumentError("\n".join(preview["bloquant"]))
    if not preview["versions"]:
        raise FtpDocumentError("Aucune fiche publiée à retirer.")
    try:
        for version in preview["versions"]:
            revision_id = _one(
                connection,
                "SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s ORDER BY revision_id DESC LIMIT 1",
                (version["id"],),
            )
            _execute(
                connection,
                "UPDATE referentiel.version_technique SET statut = 'archivee' WHERE id = %s AND statut = 'publiee'",
                (version["id"],),
            )
            _execute(
                connection,
                """
                INSERT INTO referentiel.evenement (version_id, revision_id, type_evenement, auteur, detail)
                VALUES (%s, %s, 'retrait', %s, %s)
                """,
                (version["id"], revision_id, author, reason),
            )
        _execute(
            connection,
            """
            UPDATE referentiel.reference_production
            SET produit_id = NULL, version_id = NULL
            WHERE produit_id = %s
            """,
            (int(product_id),),
        )
        connection.commit()
    except Exception:
        _rollback(connection)
        raise
    return {**preview, "retire": True, "motif": reason}


def _write_measures(connection, version_id: int, revision_id: int, contenu: dict, author: str) -> None:
    for item in contenu.get("resultats") or []:
        prepared = catalogue_copy(item)
        if prepared is None:
            continue
        parameter_id = _parameter_id(connection, prepared, author)
        if parameter_id is None:
            continue
        _insert_result(connection, version_id, int(revision_id), parameter_id, prepared, author)
    for series_item in contenu.get("series") or []:
        original = series_item.get("original") or {}
        retained = [point for point in (series_item.get("points") or []) if catalogue_copy(point) is not None]
        if not retained:
            continue
        serie_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.serie (version_id, famille_serie, libelle, methode_figee, norme_figee)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                version_id,
                original.get("famille_serie") or "autre",
                original.get("libelle") or "",
                original.get("methode") or "",
                original.get("norme") or "",
            ),
        ).fetchone()[0])
        axes = {}
        for order, axis in enumerate(original.get("axes") or [], start=1):
            axis_id = int(_execute(
                connection,
                """
                INSERT INTO referentiel.serie_axe (serie_id, ordre, nom, unite_symbole_fige)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (serie_id, order, axis.get("nom") or f"axe{order}", axis.get("unite") or ""),
            ).fetchone()[0])
            axes[axis.get("nom")] = axis_id
        for point in retained:
            prepared = catalogue_copy(point)
            if prepared is None:
                continue
            parameter_id = _parameter_id(connection, prepared, author)
            if parameter_id is None:
                continue
            result_id = _insert_result(connection, version_id, int(revision_id), parameter_id, prepared, author, serie_id)
            for name, coordinate in (_merged(point).get("coordonnees") or {}).items():
                if name not in axes:
                    continue
                numeric = coordinate if isinstance(coordinate, (int, float)) else None
                text = None if numeric is not None else str(coordinate)
                _execute(
                    connection,
                    """
                    INSERT INTO referentiel.resultat_coordonnee
                        (resultat_id, axe_id, valeur_numerique, valeur_texte)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (result_id, axes[name], numeric, text),
                )


def _published_version(connection, product_id: int):
    current = _execute(
        connection,
        """
        SELECT id, numero, formulation_id
        FROM referentiel.version_technique
        WHERE produit_id = %s AND statut = 'publiee'
        ORDER BY numero DESC
        LIMIT 1
        """,
        (int(product_id),),
    ).fetchone()
    if current is None:
        raise FtpDocumentError("Aucune version publiée.")
    revision_id = _one(
        connection,
        "SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s ORDER BY revision_id DESC LIMIT 1",
        (int(current[0]),),
    )
    if revision_id is None:
        raise FtpDocumentError("La révision documentaire d'origine est introuvable.")
    return current, int(revision_id)


def begin_correction(connection, product_id: int, auteur: str) -> dict:
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la correction absent.")
    _current, revision_id = _published_version(connection, product_id)
    before = int(_one(
        connection,
        "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s",
        (int(product_id),),
    ) or 0)
    opened = open_verification(connection, revision_id)
    contenu = opened["contenu"]
    extraction_id = int(opened["extraction"]["extraction_id"])
    if not (contenu.get("_correction") or {}).get("active"):
        snapshot = copy.deepcopy({key: value for key, value in contenu.items() if key != "_correction"})
        contenu = {**snapshot, "_correction": {"active": True, "origine": snapshot, "auteur": author}}
        save_draft(connection, revision_id, extraction_id, author, contenu)
    after = int(_one(
        connection,
        "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s",
        (int(product_id),),
    ) or 0)
    if after != before:
        raise FtpDocumentError("Ouvrir une correction ne crée pas de version.")
    return {
        "produit_id": int(product_id),
        "revision_id": revision_id,
        "extraction_id": extraction_id,
        "versions": after,
    }


def abandon_correction(connection, product_id: int, auteur: str) -> dict:
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de l'abandon absent.")
    _current, revision_id = _published_version(connection, product_id)
    opened = open_verification(connection, revision_id)
    correction = (opened["contenu"] or {}).get("_correction") or {}
    if not correction.get("active") or not isinstance(correction.get("origine"), dict):
        raise FtpDocumentError("Aucune correction en cours.")
    extraction_id = int(opened["extraction"]["extraction_id"])
    save_draft(connection, revision_id, extraction_id, author, correction["origine"])
    return {"produit_id": int(product_id), "revision_id": revision_id, "abandonnee": True}


def publish_correction(connection, product_id: int, auteur: str, motif: str) -> dict:
    author = str(auteur or "").strip()
    reason = str(motif or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la correction absent.")
    if not reason:
        raise FtpDocumentError("Le motif de correction est requis.")
    current, revision_id = _published_version(connection, product_id)
    opened = open_verification(connection, revision_id)
    contenu = opened["contenu"]
    if not (contenu.get("_correction") or {}).get("active"):
        raise FtpDocumentError("Aucune correction en cours. La version publiée n'est pas modifiée.")
    cleaned = {key: value for key, value in contenu.items() if key != "_correction"}
    problems = publication_problems({**cleaned, "_situation": {"type": "correction"}})
    if problems:
        raise FtpDocumentError("\n".join(problems))
    extraction_id = int(opened["extraction"]["extraction_id"])
    documents_before = int(_one(
        connection,
        "SELECT count(*) FROM referentiel.revision_documentaire WHERE id = %s",
        (revision_id,),
    ) or 0)
    extractions_before = int(_one(
        connection,
        "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s",
        (revision_id,),
    ) or 0)
    try:
        numero = int(_one(
            connection,
            "SELECT COALESCE(MAX(numero), 0) + 1 FROM referentiel.version_technique WHERE produit_id = %s",
            (int(product_id),),
        ))
        version_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.version_technique
                (produit_id, formulation_id, numero, statut, precedente_id, motif_revision)
            VALUES (%s, %s, %s, 'brouillon', %s, %s)
            RETURNING id
            """,
            (int(product_id), current[2], numero, int(current[0]), reason),
        ).fetchone()[0])
        _write_measures(connection, version_id, revision_id, cleaned, author)
        _execute(
            connection,
            """
            INSERT INTO referentiel.revision_version (revision_id, version_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (revision_id, version_id),
        )
        from app.services.ftp_exploitation import persist_published_snapshot
        persist_published_snapshot(connection, version_id, revision_id, cleaned, author)
        now = datetime.now(timezone.utc)
        _execute(
            connection,
            """
            UPDATE referentiel.version_technique
            SET statut = 'publiee', publiee_par = %s, date_publication = %s, date_validation = %s
            WHERE id = %s
            """,
            (author, now, now, version_id),
        )
        _execute(
            connection,
            "UPDATE referentiel.version_technique SET statut = 'archivee' WHERE id = %s AND statut = 'publiee'",
            (int(current[0]),),
        )
        _execute(
            connection,
            """
            UPDATE referentiel.reference_production
            SET version_id = %s
            WHERE produit_id = %s AND (version_id IS NULL OR version_id = %s)
            """,
            (version_id, int(product_id), int(current[0])),
        )
        _execute(
            connection,
            """
            INSERT INTO referentiel.evenement (version_id, revision_id, type_evenement, auteur, detail)
            VALUES (%s, %s, 'correction', %s, %s)
            """,
            (version_id, revision_id, author, reason),
        )
        save_draft(connection, revision_id, extraction_id, author, cleaned)
    except Exception:
        _rollback(connection)
        raise
    if int(_one(connection, "SELECT count(*) FROM referentiel.revision_documentaire WHERE id = %s", (revision_id,)) or 0) != documents_before:
        raise FtpDocumentError("La correction a modifié la révision documentaire.")
    if int(_one(connection, "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s", (revision_id,)) or 0) != extractions_before:
        raise FtpDocumentError("La correction a modifié l'extraction originale.")
    return {
        "produit_id": int(product_id),
        "version_id": version_id,
        "numero": numero,
        "revision_id": revision_id,
        "precedente_id": int(current[0]),
        "publie": True,
    }


def set_availability(connection, product_id: int, auteur: str, motif: str, suspended: bool) -> dict:
    author = str(auteur or "").strip()
    reason = str(motif or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la suspension absent.")
    if not reason:
        raise FtpDocumentError("Le motif est requis.")
    if not _column_ready(connection, "version_technique", "disponibilite"):
        raise FtpDocumentError("La suspension n'est pas disponible sur cette base.")
    current, revision_id = _published_version(connection, product_id)
    value = "suspendue" if suspended else "disponible"
    _execute(
        connection,
        "UPDATE referentiel.version_technique SET disponibilite = %s WHERE id = %s AND statut = 'publiee'",
        (value, int(current[0])),
    )
    _execute(
        connection,
        """
        INSERT INTO referentiel.evenement (version_id, revision_id, type_evenement, auteur, detail)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (int(current[0]), revision_id, "suspension" if suspended else "retablissement", author, reason),
    )
    connection.commit()
    return {"produit_id": int(product_id), "version_id": int(current[0]), "disponibilite": value}


def prepare_next_version(connection, product_id: int, auteur: str) -> dict:
    author = str(auteur or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de la nouvelle version absent.")
    current = _execute(
        connection,
        """
        SELECT id, numero
        FROM referentiel.version_technique
        WHERE produit_id = %s AND statut = 'publiee'
        ORDER BY numero DESC
        LIMIT 1
        """,
        (int(product_id),),
    ).fetchone()
    if current is None:
        raise FtpDocumentError("Aucune version publiée à conserver.")
    revision_id = _one(
        connection,
        "SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s ORDER BY revision_id DESC LIMIT 1",
        (int(current[0]),),
    )
    numero = int(_one(
        connection,
        "SELECT COALESCE(MAX(numero), 0) + 1 FROM referentiel.version_technique WHERE produit_id = %s",
        (int(product_id),),
    ))
    version_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.version_technique
            (produit_id, numero, statut, precedente_id, motif_revision)
        VALUES (%s, %s, 'brouillon', %s, %s)
        RETURNING id
        """,
        (int(product_id), numero, int(current[0]), "Correction ultérieure, sans modification de la version publiée."),
    ).fetchone()[0])
    _execute(
        connection,
        """
        INSERT INTO referentiel.evenement (version_id, revision_id, type_evenement, auteur, detail)
        VALUES (%s, %s, 'nouvelle_version', %s, %s)
        """,
        (version_id, revision_id, author, f"Version technique {numero} préparée sans modifier la version publiée."),
    )
    connection.commit()
    return {"produit_id": int(product_id), "version_id": version_id, "numero": numero, "statut": "brouillon"}


def list_products(connection) -> list[dict]:
    rows = _execute(
        connection,
        """
        SELECT p.id, p.nom, p.statut, p.origine_recyclee, f.code, f.libelle, c.code, c.libelle,
               v.numero, v.statut, v.id, p.numero_ftp
        FROM referentiel.produit p
        JOIN referentiel.categorie c ON c.id = p.categorie_id
        JOIN referentiel.famille f ON f.id = c.famille_id
        JOIN LATERAL (
            SELECT numero, statut, id
            FROM referentiel.version_technique
            WHERE produit_id = p.id AND statut = 'publiee'
            ORDER BY numero DESC
            LIMIT 1
        ) v ON true
        ORDER BY p.numero_ftp, p.nom
        """,
    ).fetchall()
    products = []
    for row in rows:
        product_id = int(row[0])
        version_id = int(row[10])
        identifiant = ftp_identifiant(row[11], row[8])
        revision_id = _one(
            connection,
            "SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s ORDER BY revision_id DESC LIMIT 1",
            (version_id,),
        )
        draft = _draft_context(connection, int(revision_id)) if revision_id else {}
        identification = draft.get("identification") or {}
        formulations = [
            item[0]
            for item in _execute(connection, "SELECT nom FROM referentiel.formulation WHERE produit_id = %s ORDER BY nom", (product_id,)).fetchall()
        ]
        sites = [
            {"id": int(item[0]), "nom": item[1]}
            for item in _execute(
                connection,
                """
                SELECT s.id, s.nom FROM referentiel.produit_site lien
                JOIN referentiel.site s ON s.id = lien.site_id
                WHERE lien.produit_id = %s ORDER BY s.nom
                """,
                (product_id,),
            ).fetchall()
        ]
        from app.services.ftp_annuaire import _product_organisations
        fabricants = _product_organisations(connection, product_id, "fabricant")
        fournisseurs = _product_organisations(connection, product_id, "fournisseur")
        context = _production_context(connection, product_id)
        documentary = _documentary_number(
            identification.get("numero_document") or identification.get("numero_ftp"),
            row[11],
            row[8],
        )
        products.append({
            "id": product_id,
            "nom": row[1],
            "statut": row[2],
            "origine_recyclee": bool(row[3]),
            "famille_code": row[4],
            "famille_libelle": row[5],
            "categorie_code": row[6],
            "categorie_libelle": row[7],
            "version": row[8],
            "version_statut": row[9],
            "numero_ftp": int(row[11]),
            "identifiant": identifiant,
            "reference": identification.get("reference") or context.get("code") or "",
            "code": context.get("code") or identification.get("reference") or "",
            "organisation": context.get("organisation") or "",
            "numero_document": documentary,
            "formulation": " · ".join(formulations),
            "centrale": " · ".join(item["nom"] for item in sites) or context.get("site") or "",
            "fournisseur": " · ".join(item["libelle"] for item in fournisseurs),
            "fabricants": fabricants,
            "fournisseurs": fournisseurs,
            "sites": sites,
        })
    return products


def list_organisations(connection) -> dict:
    organisations = _execute(
        connection,
        """
        SELECT o.id, o.nom, o.actif, COALESCE(r.role, '')
        FROM referentiel.organisation o
        LEFT JOIN referentiel.organisation_role r ON r.organisation_id = o.id
        ORDER BY o.nom, r.role
        """,
    ).fetchall()
    grouped: dict[int, dict] = {}
    for row in organisations:
        item = grouped.setdefault(int(row[0]), {"id": int(row[0]), "nom": row[1], "actif": bool(row[2]), "roles": []})
        if row[3]:
            item["roles"].append(row[3])
    sites = _execute(
        connection,
        """
        SELECT s.id, s.nom, COALESCE(o.nom, ''), s.type_site, COALESCE(o.sigle, ''), s.organisation_id, COALESCE(s.adresse, '')
        FROM referentiel.site s
        LEFT JOIN referentiel.organisation o ON o.id = s.organisation_id
        ORDER BY s.nom
        """,
    ).fetchall()
    links: dict[int, list] = {}
    for row in _execute(
        connection,
        """
        SELECT lien.site_id, o.id, o.nom, COALESCE(o.sigle, ''), lien.role
        FROM referentiel.site_organisation lien
        JOIN referentiel.organisation o ON o.id = lien.organisation_id
        ORDER BY lien.site_id, lien.role, o.nom
        """,
    ).fetchall():
        links.setdefault(int(row[0]), []).append({
            "id": int(row[1]),
            "nom": row[2],
            "sigle": row[3] or "",
            "role": row[4] or "",
        })
    laboratories = _execute(
        connection,
        """
        SELECT id, code, nom, true FROM core.laboratoires
        UNION ALL
        SELECT id, COALESCE(code, ''), nom, false FROM referentiel.laboratoire_externe
        ORDER BY 3
        """,
    ).fetchall()
    sites_payload = []
    for row in sites:
        attached = list(links.get(int(row[0]), []))
        organisation_id = None if row[5] is None else int(row[5])
        if organisation_id and not any(item["id"] == organisation_id for item in attached):
            attached.insert(0, {
                "id": organisation_id,
                "nom": row[2],
                "sigle": row[4] or "",
                "role": "",
            })
        sites_payload.append({
            "id": int(row[0]),
            "nom": row[1],
            "organisation": row[2],
            "type_site": row[3],
            "sigle": row[4] or "",
            "organisation_id": organisation_id,
            "organisations": attached,
            "adresse": row[6] or "",
        })
    return {
        "organisations": list(grouped.values()),
        "sites": sites_payload,
        "laboratoires": [
            {"id": int(row[0]), "code": row[1] or "", "nom": row[2], "interne": bool(row[3])}
            for row in laboratories
        ],
    }
