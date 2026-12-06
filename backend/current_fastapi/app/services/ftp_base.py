"""FTP de base créée à la validation d'un catalogue.

L'identification est l'organisation, le site de production et le code.
Le code seul ne rattache rien. Aucune version publiée, aucun numéro
documentaire et aucun résultat d'essai ne sont créés.
"""
from __future__ import annotations

from app.services.ftp_annuaire import _ensure_role, _execute, _one
from app.services.ftp_catalogue import fold_label
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_dossier import DEFAULT_EXIGENCES, exigences_for_material

_FAMILY_CODES = {
    "bitumineux": "bitumineux",
    "materiaux bitumineux": "bitumineux",
}
_CATEGORY_CODES = {
    "enrobes": "enrobes",
    "enrobe": "enrobes",
}


def _blank(value) -> str:
    return str(value or "").strip()


def _same_id(left, right) -> bool:
    if left in (None, "") and right in (None, ""):
        return True
    return left not in (None, "") and right not in (None, "") and int(left) == int(right)


def _table(connection, name: str) -> bool:
    row = _execute(connection, "SELECT to_regclass(%s)", (f"referentiel.{name}",)).fetchone()
    return bool(row and row[0])


def _column(connection, table: str, column: str) -> bool:
    return _one(
        connection,
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    ) is not None


def _category_id(connection, reference: dict) -> int | None:
    if _column(connection, "reference_production", "categorie_id"):
        stored = _one(
            connection,
            "SELECT categorie_id FROM referentiel.reference_production WHERE id = %s",
            (int(reference["id"]),),
        )
        if stored is not None:
            return int(stored)
    family = _FAMILY_CODES.get(fold_label(reference.get("famille")), "")
    category = _CATEGORY_CODES.get(fold_label(reference.get("categorie")), "")
    if not family or not category:
        return None
    found = _one(
        connection,
        """
        SELECT c.id
        FROM referentiel.categorie c
        JOIN referentiel.famille f ON f.id = c.famille_id
        WHERE f.code = %s AND c.code = %s
        """,
        (family, category),
    )
    return None if found is None else int(found)


def _linked_products(connection, code: str) -> list[dict]:
    rows = _execute(
        connection,
        """
        SELECT DISTINCT p.id, p.nom, r.site_id, c.organisation_id,
               COALESCE(s.nom, ''), COALESCE(o.nom, '')
        FROM referentiel.reference_production r
        JOIN referentiel.produit p ON p.id = r.produit_id
        JOIN referentiel.catalogue_production c ON c.id = r.catalogue_id
        LEFT JOIN referentiel.site s ON s.id = r.site_id
        LEFT JOIN referentiel.organisation o ON o.id = c.organisation_id
        WHERE r.code = %s AND r.produit_id IS NOT NULL
        ORDER BY p.id
        """,
        (code,),
    ).fetchall()
    return [
        {
            "produit_id": int(item[0]),
            "nom": item[1] or "",
            "site_id": None if item[2] is None else int(item[2]),
            "organisation_id": None if item[3] is None else int(item[3]),
            "site": item[4] or "",
            "organisation": item[5] or "",
        }
        for item in rows
    ]


def _published_version(connection, product_id: int) -> int | None:
    found = _one(
        connection,
        """
        SELECT id
        FROM referentiel.version_technique
        WHERE produit_id = %s AND statut = 'publiee'
        ORDER BY numero DESC
        LIMIT 1
        """,
        (int(product_id),),
    )
    return None if found is None else int(found)


def plan_reference(connection, reference: dict, organisation_id, created_ids: set[int] | None = None) -> dict:
    """Correspondance certaine, absente ou ambiguë. Ne crée rien."""
    code = _blank(reference.get("code"))
    site_id = reference.get("site_id")
    site_id = None if site_id in (None, "") else int(site_id)
    organisation_id = None if organisation_id in (None, "") else int(organisation_id)
    ignored = created_ids or set()
    linked = [
        item for item in _linked_products(connection, code)
        if item["produit_id"] not in ignored
    ]
    exact = [
        item for item in linked
        if _same_id(item["site_id"], site_id) and _same_id(item["organisation_id"], organisation_id)
    ]
    exact_ids = []
    for item in exact:
        if item["produit_id"] not in exact_ids:
            exact_ids.append(item["produit_id"])
    if len(exact_ids) == 1:
        situation = "rattachee"
        product_id = exact_ids[0]
        candidates = [item for item in exact if item["produit_id"] == product_id][:1]
    elif exact_ids or linked:
        situation = "ambigue"
        product_id = None
        seen = []
        candidates = []
        for item in exact or linked:
            if item["produit_id"] in seen:
                continue
            seen.append(item["produit_id"])
            candidates.append(item)
    else:
        situation = "creer"
        product_id = None
        candidates = []
    return {
        "code": code,
        "site_id": site_id,
        "situation": situation,
        "produit_id": product_id,
        "candidats": candidates,
    }


def _choice(resolutions, code: str, site_id) -> dict | None:
    for item in resolutions or []:
        if not isinstance(item, dict):
            continue
        chosen_site = item.get("site_id")
        chosen_site = None if chosen_site in (None, "") else int(chosen_site)
        if _blank(item.get("code")) == code and _same_id(chosen_site, site_id):
            return item
    return None


def _product_name(reference: dict) -> str:
    for key in ("appellation_francaise", "designation_produit", "appellation_europeenne", "designation_commerciale", "code"):
        name = _blank(reference.get(key))
        if name and name != "-":
            return name
    return _blank(reference.get("code")) or "Référence de production"


def _create_product(connection, reference: dict, organisation_id, site_id) -> int:
    category_id = _category_id(connection, reference)
    if category_id is None:
        raise FtpDocumentError(
            f"Référence {reference.get('code')} : la famille ou la catégorie n'est pas dans le référentiel. Aucune FTP n'a été inventée."
        )
    product_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.produit (categorie_id, nom)
        VALUES (%s, %s)
        RETURNING id
        """,
        (category_id, _product_name(reference)),
    ).fetchone()[0])
    if site_id is not None:
        _execute(
            connection,
            """
            INSERT INTO referentiel.produit_site (produit_id, site_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (product_id, int(site_id)),
        )
    if organisation_id is not None:
        _ensure_role(connection, int(organisation_id), "producteur")
        _execute(
            connection,
            """
            INSERT INTO referentiel.produit_organisation (produit_id, organisation_id, role)
            VALUES (%s, %s, 'producteur')
            ON CONFLICT DO NOTHING
            """,
            (product_id, int(organisation_id)),
        )
    return product_id


def _init_suivi(connection, reference_id: int) -> None:
    if not _table(connection, "suivi_documentaire"):
        return
    exigences = []
    if _table(connection, "exigence_documentaire") and _column(connection, "reference_production", "famille_id"):
        stored = _execute(
            connection,
            """
            SELECT e.nature, e.libelle
            FROM referentiel.exigence_documentaire e
            JOIN referentiel.reference_production r ON r.id = %s
            WHERE e.actif IS TRUE
              AND (e.famille_id IS NULL OR e.famille_id = r.famille_id)
              AND (e.categorie_id IS NULL OR e.categorie_id = r.categorie_id)
              AND (e.type_produit_id IS NULL OR e.type_produit_id = r.type_produit_id)
            ORDER BY e.id
            """,
            (int(reference_id),),
        ).fetchall()
        exigences = [(item[0], item[1]) for item in stored]
    labels = _execute(
        connection,
        "SELECT COALESCE(famille, ''), COALESCE(categorie, '') FROM referentiel.reference_production WHERE id = %s",
        (int(reference_id),),
    ).fetchone()
    family = labels[0] if labels else ""
    category = labels[1] if labels else ""
    if not exigences:
        exigences = list(DEFAULT_EXIGENCES)
    exigences = exigences_for_material(family, category, exigences)
    for nature, label in exigences:
        _execute(
            connection,
            """
            INSERT INTO referentiel.suivi_documentaire
                (reference_id, produit_id, formulation_id, nature, libelle, etat)
            SELECT %s, NULL, NULL, %s, %s, 'a_verifier'
            WHERE NOT EXISTS (
                SELECT 1 FROM referentiel.suivi_documentaire
                WHERE reference_id IS NOT DISTINCT FROM %s
                  AND produit_id IS NULL
                  AND formulation_id IS NULL
                  AND nature = %s
            )
            """,
            (int(reference_id), nature, label, int(reference_id), nature),
        )


def _attach(connection, reference_id: int, product_id: int) -> None:
    version_id = _published_version(connection, product_id)
    if version_id is None:
        _execute(
            connection,
            "UPDATE referentiel.reference_production SET produit_id = %s WHERE id = %s",
            (int(product_id), int(reference_id)),
        )
        return
    _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET produit_id = %s, version_id = %s
        WHERE id = %s
        """,
        (int(product_id), version_id, int(reference_id)),
    )


def rattacher_ftp_base(connection, catalogue_id: int, reference_id: int, reference: dict, resolutions, created_ids: set[int]) -> str | None:
    """Rattache ou crée la FTP de base. Les produits créés ici ne sont pas des correspondances."""
    current = _execute(
        connection,
        "SELECT produit_id FROM referentiel.reference_production WHERE id = %s",
        (int(reference_id),),
    ).fetchone()
    if current and current[0] is not None:
        return None
    organisation_id = _one(
        connection,
        "SELECT organisation_id FROM referentiel.catalogue_production WHERE id = %s",
        (int(catalogue_id),),
    )
    prepared = dict(reference)
    prepared["id"] = int(reference_id)
    plan = plan_reference(connection, prepared, organisation_id, created_ids)
    if plan["situation"] == "rattachee":
        _attach(connection, reference_id, int(plan["produit_id"]))
        return None
    if plan["situation"] == "ambigue":
        choice = _choice(resolutions, plan["code"], plan["site_id"])
        action = _blank((choice or {}).get("action"))
        if action == "creer":
            try:
                product_id = _create_product(connection, prepared, organisation_id, plan["site_id"])
            except FtpDocumentError as exc:
                return exc.message
            created_ids.add(product_id)
            _attach(connection, reference_id, product_id)
            _init_suivi(connection, reference_id)
            return None
        if action == "rattacher":
            chosen = (choice or {}).get("produit_id")
            allowed = {item["produit_id"] for item in plan["candidats"]}
            if chosen in (None, "") or int(chosen) not in allowed:
                raise FtpDocumentError(
                    f"Référence {plan['code']} : la FTP choisie ne fait pas partie des correspondances."
                )
            _attach(connection, reference_id, int(chosen))
            return None
        names = ", ".join(item["nom"] or str(item["produit_id"]) for item in plan["candidats"])
        raise FtpDocumentError(
            f"Référence {plan['code']} : correspondance ambiguë ({names}). Choisissez le rattachement avant de valider."
        )
    try:
        product_id = _create_product(connection, prepared, organisation_id, plan["site_id"])
    except FtpDocumentError as exc:
        return exc.message
    created_ids.add(product_id)
    _attach(connection, reference_id, product_id)
    _init_suivi(connection, reference_id)
    return None
