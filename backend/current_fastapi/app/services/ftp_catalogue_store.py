"""Chargement et administration du catalogue FTP.

Les insertions de référence ignorent un code déjà présent. Elles ne
modifient ni le libellé, ni l'unité, ni les résultats déjà figés.
"""
from __future__ import annotations

from app.services.ftp_catalogue import (
    CORRESPONDANCES,
    NOTE,
    ORIGINE_RECYCLEE,
    PARAMETRES,
    PROPOSITION,
    aggregate_symbol,
    fold_label,
    surface_symbol,
    label_keys,
    synonym_label,
    synonym_method,
)
from app.services.ftp_document_depot import FtpDocumentError

TYPES = {"numerique", "texte", "classification", "booleen", "intervalle", "serie"}


def _execute(connection, sql: str, params=None):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql, params or ())
    return connection.execute(sql, params or ())


def _one(connection, sql: str, params=None):
    row = _execute(connection, sql, params).fetchone()
    return None if row is None else row[0]


def seed_reference(connection) -> dict:
    families = 0
    categories = 0
    parameters = 0
    for family in PROPOSITION:
        inserted = _one(
            connection,
            """
            INSERT INTO referentiel.famille (code, libelle)
            VALUES (%s, %s)
            ON CONFLICT (code) DO NOTHING
            RETURNING id
            """,
            (family["code"], family["libelle"]),
        )
        family_id = inserted or _one(
            connection, "SELECT id FROM referentiel.famille WHERE code = %s", (family["code"],)
        )
        if inserted:
            families += 1
        for category in family["categories"]:
            created = _one(
                connection,
                """
                INSERT INTO referentiel.categorie (famille_id, code, libelle)
                VALUES (%s, %s, %s)
                ON CONFLICT (famille_id, code) DO NOTHING
                RETURNING id
                """,
                (family_id, category["code"], category["libelle"]),
            )
            if created:
                categories += 1
    for item in PARAMETRES:
        created = _one(
            connection,
            """
            INSERT INTO referentiel.parametre
                (code, libelle, grandeur, type_donnee, unite_reference, actif)
            VALUES (%s, %s, %s, %s, %s, true)
            ON CONFLICT (code) DO NOTHING
            RETURNING id
            """,
            (item["code"], item["libelle"], item["grandeur"], item["type_donnee"], item["unite"]),
        )
        parameter_id = created or _one(
            connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (item["code"],)
        )
        if created:
            parameters += 1
        if item["unite"]:
            _execute(
                connection,
                """
                INSERT INTO referentiel.unite (symbole, grandeur)
                VALUES (%s, %s)
                ON CONFLICT (symbole, grandeur) DO NOTHING
                """,
                (item["unite"], item["grandeur"]),
            )
            unite_id = _one(
                connection,
                "SELECT id FROM referentiel.unite WHERE symbole = %s AND grandeur = %s",
                (item["unite"], item["grandeur"]),
            )
            _execute(
                connection,
                """
                INSERT INTO referentiel.parametre_unite (parametre_id, unite_id, est_reference)
                VALUES (%s, %s, true)
                ON CONFLICT (parametre_id, unite_id) DO NOTHING
                """,
                (parameter_id, unite_id),
            )
        for family_code in item["familles"]:
            family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (family_code,))
            if family_id is None:
                continue
            _execute(
                connection,
                """
                INSERT INTO referentiel.parametre_famille (parametre_id, famille_id)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                """,
                (parameter_id, family_id),
            )
        for category_code in item["categories"]:
            category_id = _one(
                connection,
                """
                SELECT c.id
                FROM referentiel.categorie c
                JOIN referentiel.famille f ON f.id = c.famille_id
                WHERE c.code = %s AND f.code = ANY(%s)
                """,
                (category_code, list(item["familles"])),
            )
            if category_id is None:
                continue
            _execute(
                connection,
                """
                INSERT INTO referentiel.parametre_categorie (parametre_id, categorie_id)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                """,
                (parameter_id, category_id),
            )
        for synonym in item["synonymes"]:
            _insert_synonym_if_free(connection, parameter_id, item["code"], synonym)
    retire_erroneous_synonyms(connection)
    from app.services.ftp_classification import ensure_product_types

    types = ensure_product_types(connection)
    return {"familles": families, "categories": categories, "parametres": parameters, "types": types, "note": NOTE}


REFERENCE_CODES = (
    "bleu_methylene",
    "bleu_methylene_fines",
    "los_angeles_micro_deval",
    "categorie_surfaces_cassees",
)


def _synonym_owners(connection, label: str) -> list[str]:
    rows = _execute(
        connection,
        """
        SELECT parametre.code
        FROM referentiel.parametre_synonyme AS synonyme
        JOIN referentiel.parametre AS parametre ON parametre.id = synonyme.parametre_id
        WHERE lower(synonyme.libelle) = lower(%s)
        """,
        (label,),
    ).fetchall()
    return sorted({str(row[0]) for row in rows})


def _insert_synonym_if_free(connection, parameter_id: int, code: str, synonym) -> bool:
    """Ajoute un synonyme seulement s'il n'appartient pas déjà à un autre paramètre."""
    label = synonym_label(synonym)
    if any(owner != code for owner in _synonym_owners(connection, label)):
        return False
    _execute(
        connection,
        """
        INSERT INTO referentiel.parametre_synonyme (parametre_id, libelle, methode)
        VALUES (%s, %s, %s)
        ON CONFLICT (parametre_id, libelle, famille_id, categorie_id, methode) DO NOTHING
        """,
        (parameter_id, label, synonym_method(synonym)),
    )
    return True


def _link_reference(connection, item: dict, parameter_id: int, keep_unit: bool = True) -> dict:
    linked_families = []
    skipped_synonyms = []
    if item["unite"] and keep_unit:
        _execute(
            connection,
            """
            INSERT INTO referentiel.unite (symbole, grandeur)
            VALUES (%s, %s)
            ON CONFLICT (symbole, grandeur) DO NOTHING
            """,
            (item["unite"], item["grandeur"]),
        )
        unite_id = _one(
            connection,
            "SELECT id FROM referentiel.unite WHERE symbole = %s AND grandeur = %s",
            (item["unite"], item["grandeur"]),
        )
        if unite_id is not None:
            _execute(
                connection,
                """
                INSERT INTO referentiel.parametre_unite (parametre_id, unite_id, est_reference)
                VALUES (%s, %s, true)
                ON CONFLICT (parametre_id, unite_id) DO NOTHING
                """,
                (parameter_id, unite_id),
            )
    for family_code in item["familles"]:
        family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (family_code,))
        if family_id is None:
            continue
        _execute(
            connection,
            """
            INSERT INTO referentiel.parametre_famille (parametre_id, famille_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (parameter_id, family_id),
        )
        linked_families.append(family_code)
    for category_code in item["categories"]:
        category_id = _one(
            connection,
            """
            SELECT c.id
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE c.code = %s AND f.code = ANY(%s)
            """,
            (category_code, list(item["familles"])),
        )
        if category_id is None:
            continue
        _execute(
            connection,
            """
            INSERT INTO referentiel.parametre_categorie (parametre_id, categorie_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (parameter_id, category_id),
        )
    for synonym in item["synonymes"]:
        if not _insert_synonym_if_free(connection, parameter_id, item["code"], synonym):
            skipped_synonyms.append(synonym_label(synonym))
    return {"familles": linked_families, "synonymes_refuses": skipped_synonyms}


def ensure_reference_parameters(connection, codes=REFERENCE_CODES) -> dict:
    """Insère les paramètres manquants sans modifier un libellé, une unité ou un résultat.

    Un synonyme déjà porté par un autre paramètre bloque la création de ce
    code. Un second appel ne crée pas de doublon.
    """
    wanted = [item for item in PARAMETRES if item["code"] in set(codes)]
    known = {item["code"] for item in wanted}
    missing = [code for code in codes if code not in known]
    refus = [{"code": code, "motif": "absent du dictionnaire de référence"} for code in missing]
    plan = []
    presents = []
    for item in wanted:
        existing = _execute(
            connection,
            """
            SELECT id, libelle, unite_reference, grandeur, type_donnee
            FROM referentiel.parametre
            WHERE code = %s
            """,
            (item["code"],),
        ).fetchone()
        same_label = _execute(
            connection,
            """
            SELECT code FROM referentiel.parametre
            WHERE lower(libelle) = lower(%s) AND code <> %s
            """,
            (item["libelle"], item["code"]),
        ).fetchall()
        blocked = []
        for synonym in item["synonymes"]:
            owners = [owner for owner in _synonym_owners(connection, synonym_label(synonym)) if owner != item["code"]]
            if owners:
                blocked.append({"synonyme": synonym_label(synonym), "existant": owners})
        if same_label or (blocked and existing is None):
            refus.append({
                "code": item["code"],
                "motif": "libelle" if same_label else "synonyme",
                "existant": [row[0] for row in same_label],
                "synonymes": blocked,
            })
            continue
        plan.append((item, existing, blocked))
        if existing is not None:
            presents.append({
                "code": item["code"],
                "libelle": existing[1],
                "unite": existing[2] or "",
                "grandeur": existing[3] or "",
                "type_donnee": existing[4] or "",
                "unite_proposee": item["unite"],
                "unite_conservee": bool(item["unite"] and (existing[2] or "") not in {"", item["unite"]}),
            })
    created = []
    links = []
    for item, existing, _blocked in plan:
        if existing is None:
            parameter_id = _one(
                connection,
                """
                INSERT INTO referentiel.parametre
                    (code, libelle, grandeur, type_donnee, unite_reference, actif)
                VALUES (%s, %s, %s, %s, %s, true)
                ON CONFLICT (code) DO NOTHING
                RETURNING id
                """,
                (item["code"], item["libelle"], item["grandeur"], item["type_donnee"], item["unite"]),
            )
            if parameter_id is None:
                parameter_id = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (item["code"],))
            else:
                created.append(item["code"])
        else:
            parameter_id = int(existing[0])
        stored_unit = "" if existing is None else (existing[2] or "")
        keep_unit = not stored_unit or stored_unit == item["unite"]
        links.append({"code": item["code"], **_link_reference(connection, item, int(parameter_id), keep_unit)})
    return {
        "applique": not refus,
        "crees": created,
        "deja_presents": presents,
        "liens": links,
        "refus": refus,
    }


def complete_reference_links(connection) -> dict:
    """Ajoute les familles et catégories déclarées qui manquent encore en base.

    Le libellé, l'unité, les synonymes et les résultats restent inchangés.
    """
    added = []
    for item in PARAMETRES:
        parameter_id = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (item["code"],))
        if parameter_id is None:
            continue
        for family_code in item["familles"]:
            family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (family_code,))
            if family_id is None:
                continue
            inserted = _one(
                connection,
                """
                INSERT INTO referentiel.parametre_famille (parametre_id, famille_id)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                RETURNING parametre_id
                """,
                (parameter_id, family_id),
            )
            if inserted is not None:
                added.append({"code": item["code"], "famille": family_code})
        for category_code in item["categories"]:
            category_id = _one(
                connection,
                """
                SELECT c.id
                FROM referentiel.categorie c
                JOIN referentiel.famille f ON f.id = c.famille_id
                WHERE c.code = %s AND f.code = ANY(%s)
                """,
                (category_code, list(item["familles"])),
            )
            if category_id is None:
                continue
            inserted = _one(
                connection,
                """
                INSERT INTO referentiel.parametre_categorie (parametre_id, categorie_id)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                RETURNING parametre_id
                """,
                (parameter_id, category_id),
            )
            if inserted is not None:
                added.append({"code": item["code"], "categorie": category_code})
    return {"ajoutes": added}


def retire_erroneous_synonyms(connection) -> int:
    """Retire le synonyme qui confondait la compacité PCG avec le pourcentage de vides."""
    result = _execute(
        connection,
        """
        DELETE FROM referentiel.parametre_synonyme AS synonyme
        USING referentiel.parametre AS parametre
        WHERE synonyme.parametre_id = parametre.id
          AND parametre.code = 'vides_pcg'
          AND lower(synonyme.libelle) IN ('compacité pcg', 'compacite pcg')
        """,
    )
    return int(result.rowcount or 0)


def _require(value: str, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise FtpDocumentError(f"{label} absent.")
    return text


def add_family(connection, code: str, libelle: str) -> dict:
    code = _require(code, "Code de famille")
    libelle = _require(libelle, "Libellé de famille")
    row = _execute(
        connection,
        """
        INSERT INTO referentiel.famille (code, libelle)
        VALUES (%s, %s)
        ON CONFLICT (code) DO NOTHING
        RETURNING id, code, libelle
        """,
        (code, libelle),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Cette famille existe déjà.")
    return {"id": int(row[0]), "code": row[1], "libelle": row[2]}


def add_category(connection, famille_code: str, code: str, libelle: str) -> dict:
    family = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (_require(famille_code, "Famille"),))
    if family is None:
        raise FtpDocumentError("Famille introuvable.")
    row = _execute(
        connection,
        """
        INSERT INTO referentiel.categorie (famille_id, code, libelle)
        VALUES (%s, %s, %s)
        ON CONFLICT (famille_id, code) DO NOTHING
        RETURNING id, code, libelle
        """,
        (family, _require(code, "Code de catégorie"), _require(libelle, "Libellé de catégorie")),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Cette catégorie existe déjà.")
    return {"id": int(row[0]), "code": row[1], "libelle": row[2], "famille_code": famille_code}


def add_parameter(connection, payload: dict) -> dict:
    from app.services.ftp_catalogue import fold_label

    libelle = _require(payload.get("libelle"), "Désignation")
    code = str(payload.get("code") or "").strip()
    if not code:
        raise FtpDocumentError(f"La désignation « {libelle} » ne fournit pas de code de paramètre. Modifiez le libellé.")
    kind = _require(payload.get("type_donnee") or "numerique", "Type")
    if kind not in TYPES:
        raise FtpDocumentError(f"Le type indiqué pour « {libelle} » n'est pas accepté.")
    families = [str(item).strip() for item in (payload.get("familles") or []) if str(item).strip()]
    for family_code in families:
        if _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (family_code,)) is None:
            raise FtpDocumentError(
                f"La famille « {family_code} » est introuvable pour « {libelle} ». Validez la classification, ou créez le paramètre sans cette famille."
            )
    existing = _execute(
        connection,
        "SELECT id, code, libelle FROM referentiel.parametre WHERE code = %s",
        (code,),
    ).fetchone()
    if existing is not None:
        if fold_label(existing[2]) == fold_label(libelle):
            for family_code in families:
                link_family(connection, code, family_code)
            for category_code in payload.get("categories") or []:
                link_category(connection, code, str(category_code or "").strip())
            return {"id": int(existing[0]), "code": existing[1], "libelle": existing[2]}
        raise FtpDocumentError(
            f"La désignation « {libelle} » correspond au code « {code} », déjà utilisé par « {existing[2]} ». "
            "Choisissez ce paramètre dans la liste, ou modifiez la désignation."
        )
    row = _execute(
        connection,
        """
        INSERT INTO referentiel.parametre (code, libelle, grandeur, type_donnee, unite_reference, actif)
        VALUES (%s, %s, %s, %s, %s, true)
        ON CONFLICT (code) DO NOTHING
        RETURNING id
        """,
        (code, libelle, str(payload.get("grandeur") or ""), kind, str(payload.get("unite") or "")),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Ce paramètre existe déjà.")
    parameter_id = int(row[0])
    for family_code in payload.get("familles") or []:
        link_family(connection, code, family_code)
    for category_code in payload.get("categories") or []:
        link_category(connection, code, str(category_code or "").strip())
    if payload.get("unite"):
        add_unit(connection, code, str(payload["unite"]), str(payload.get("grandeur") or kind), True)
    return {"id": parameter_id, "code": code, "libelle": libelle}


def link_category(connection, parametre_code: str, categorie_code: str) -> None:
    if not categorie_code:
        return
    parameter_id = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (parametre_code,))
    category_id = _one(connection, "SELECT id FROM referentiel.categorie WHERE code = %s", (categorie_code,))
    if parameter_id is None or category_id is None:
        raise FtpDocumentError("Paramètre ou catégorie introuvable.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.parametre_categorie (parametre_id, categorie_id)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING
        """,
        (parameter_id, category_id),
    )


def link_family(connection, parametre_code: str, famille_code: str) -> None:
    parameter_id = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (parametre_code,))
    family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (famille_code,))
    if parameter_id is None or family_id is None:
        raise FtpDocumentError("Paramètre ou famille introuvable.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.parametre_famille (parametre_id, famille_id)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING
        """,
        (parameter_id, family_id),
    )


def add_synonym(connection, parametre_code: str, libelle: str, famille_code: str = "", categorie_code: str = "", methode: str = "") -> dict:
    parameter_id = _one(connection, "SELECT id FROM referentiel.parametre WHERE code = %s", (_require(parametre_code, "Paramètre"),))
    if parameter_id is None:
        raise FtpDocumentError("Paramètre introuvable.")
    family_id = None
    category_id = None
    if str(famille_code or "").strip():
        family_id = _one(connection, "SELECT id FROM referentiel.famille WHERE code = %s", (famille_code.strip(),))
        if family_id is None:
            raise FtpDocumentError("Famille introuvable.")
    if str(categorie_code or "").strip():
        category_id = _one(
            connection,
            """
            SELECT c.id FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE c.code = %s AND (%s IS NULL OR f.id = %s)
            """,
            (categorie_code.strip(), family_id, family_id),
        )
        if category_id is None:
            raise FtpDocumentError("Catégorie introuvable.")
    text = _require(libelle, "Synonyme")
    row = _execute(
        connection,
        """
        INSERT INTO referentiel.parametre_synonyme
            (parametre_id, libelle, famille_id, categorie_id, methode)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (parametre_id, libelle, famille_id, categorie_id, methode) DO NOTHING
        RETURNING id
        """,
        (parameter_id, text, family_id, category_id, str(methode or "").strip()),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Ce synonyme existe déjà dans ce contexte.")
    return {"id": int(row[0]), "libelle": text, "parametre_code": parametre_code}


def add_unit(connection, parametre_code: str, symbole: str, grandeur: str, reference: bool = False) -> dict:
    parameter = _execute(
        connection,
        "SELECT id, grandeur FROM referentiel.parametre WHERE code = %s",
        (_require(parametre_code, "Paramètre"),),
    ).fetchone()
    if parameter is None:
        raise FtpDocumentError("Paramètre introuvable.")
    symbol = _require(symbole, "Unité")
    declared = str(grandeur or parameter[1] or "").strip()
    if parameter[1] and declared and declared != parameter[1]:
        raise FtpDocumentError("Une unité d'une autre grandeur n'est pas acceptée sans conversion validée.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.unite (symbole, grandeur)
        VALUES (%s, %s)
        ON CONFLICT (symbole, grandeur) DO NOTHING
        """,
        (symbol, declared),
    )
    unite_id = _one(
        connection,
        "SELECT id FROM referentiel.unite WHERE symbole = %s AND grandeur = %s",
        (symbol, declared),
    )
    _execute(
        connection,
        """
        INSERT INTO referentiel.parametre_unite (parametre_id, unite_id, est_reference)
        VALUES (%s, %s, %s)
        ON CONFLICT (parametre_id, unite_id) DO NOTHING
        """,
        (int(parameter[0]), unite_id, bool(reference)),
    )
    return {"symbole": symbol, "grandeur": declared, "reference": bool(reference)}


def deactivate_parameter(connection, parametre_code: str) -> dict:
    row = _execute(
        connection,
        """
        UPDATE referentiel.parametre
        SET actif = false
        WHERE code = %s
        RETURNING code, libelle
        """,
        (_require(parametre_code, "Paramètre"),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Paramètre introuvable.")
    return {"code": row[0], "libelle": row[1], "actif": False}


def list_catalogue(connection, query: str = "", famille: str = "", actif: str = "") -> dict:
    rows = _execute(
        connection,
        """
        SELECT p.code, p.libelle, p.type_donnee, p.unite_reference, p.actif, p.grandeur,
               COALESCE(f.code, ''), COALESCE(f.libelle, ''),
               COALESCE(c.code, ''), COALESCE(c.libelle, ''),
               COALESCE(s.libelle, ''), COALESCE(sf.code, ''), COALESCE(s.methode, ''),
               COALESCE(u.symbole, '')
        FROM referentiel.parametre p
        LEFT JOIN referentiel.parametre_famille lien ON lien.parametre_id = p.id
        LEFT JOIN referentiel.famille f ON f.id = lien.famille_id
        LEFT JOIN referentiel.parametre_categorie pc ON pc.parametre_id = p.id
        LEFT JOIN referentiel.categorie c ON c.id = pc.categorie_id
        LEFT JOIN referentiel.parametre_synonyme s ON s.parametre_id = p.id
        LEFT JOIN referentiel.famille sf ON sf.id = s.famille_id
        LEFT JOIN referentiel.parametre_unite pu ON pu.parametre_id = p.id
        LEFT JOIN referentiel.unite u ON u.id = pu.unite_id
        ORDER BY p.libelle, p.code, f.code, s.libelle
        """,
    ).fetchall()
    grouped: dict[str, dict] = {}
    for row in rows:
        item = grouped.setdefault(row[0], {
            "code": row[0],
            "libelle": row[1],
            "type_donnee": row[2],
            "unite": row[3],
            "actif": bool(row[4]),
            "grandeur": row[5],
            "familles": [],
            "categories": [],
            "synonymes": [],
            "unites": [],
        })
        if row[6] and not any(entry["code"] == row[6] for entry in item["familles"]):
            item["familles"].append({"code": row[6], "libelle": row[7]})
        if row[8] and not any(entry["code"] == row[8] for entry in item["categories"]):
            item["categories"].append({"code": row[8], "libelle": row[9]})
        if row[10] and not any(entry["libelle"] == row[10] and entry["famille"] == row[11] for entry in item["synonymes"]):
            item["synonymes"].append({"libelle": row[10], "famille": row[11], "methode": row[12]})
        if row[13] and row[13] not in item["unites"]:
            item["unites"].append(row[13])
    needle = query.strip().casefold()
    items = []
    for item in grouped.values():
        if actif == "actifs" and not item["actif"]:
            continue
        if actif == "inactifs" and item["actif"]:
            continue
        if famille and not any(entry["code"] == famille for entry in item["familles"]):
            continue
        if needle and needle not in f"{item['code']} {item['libelle']}".casefold() and not any(
            needle in synonym["libelle"].casefold() for synonym in item["synonymes"]
        ):
            continue
        items.append(item)
    family_rows = _execute(
        connection,
        """
        SELECT f.code, f.libelle, c.code, c.libelle
        FROM referentiel.famille f
        LEFT JOIN referentiel.categorie c ON c.famille_id = f.id
        ORDER BY f.libelle, c.libelle
        """,
    ).fetchall()
    families: dict[str, dict] = {}
    for code, libelle, category_code, category_label in family_rows:
        family = families.setdefault(code, {"code": code, "libelle": libelle, "categories": []})
        if category_code:
            family["categories"].append({"code": category_code, "libelle": category_label})
    return {
        "note": NOTE,
        "origine_recyclee": ORIGINE_RECYCLEE,
        "correspondances": list(CORRESPONDANCES),
        "familles": list(families.values()),
        "parametres": items,
    }


def proposals_for(label: str, connection=None) -> list[dict]:
    keys = set(label_keys(label))
    if not keys:
        return []
    found = []
    seen = set()
    for item in PARAMETRES:
        names = set()
        for name in (item["libelle"], item["code"], *(synonym_label(synonym) for synonym in item["synonymes"])):
            names.update(label_keys(name))
        if keys & names:
            proposal = {"code": item["code"], "libelle": item["libelle"], "statut": "propose"}
            symbol = surface_symbol(label) if item["code"] == "categorie_surfaces_cassees" else ""
            if symbol:
                proposal["symbole"] = symbol
            found.append(proposal)
            seen.add(item["code"])
    if connection is not None:
        rows = _execute(
            connection,
            """
            SELECT p.code, p.libelle, p.libelle
            FROM referentiel.parametre p
            WHERE COALESCE(p.actif, true) IS TRUE
            UNION ALL
            SELECT p.code, p.libelle, s.libelle
            FROM referentiel.parametre_synonyme s
            JOIN referentiel.parametre p ON p.id = s.parametre_id
            WHERE COALESCE(p.actif, true) IS TRUE
            """,
        ).fetchall()
        for code, libelle, name in rows:
            if code in seen or not name:
                continue
            if keys & set(label_keys(name)):
                found.append({"code": code, "libelle": libelle, "statut": "propose"})
                seen.add(code)
    if not any(item.get("code") for item in found):
        symbol = aggregate_symbol(label)
        named = next((item for item in PARAMETRES if item["code"] == symbol), None)
        if named:
            found.append({"code": named["code"], "libelle": named["libelle"], "statut": "propose"})
    folded = fold_label(label)
    for item in CORRESPONDANCES:
        if folded == fold_label(item["extrait"]):
            found.append({"famille": item["famille"], "categorie": item["categorie"], "statut": "propose"})
    return found
