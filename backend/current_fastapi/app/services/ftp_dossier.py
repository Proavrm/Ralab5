"""Dossier documentaire commun. Le fichier original reste unique.

La complétude se suit. Elle ne valide pas une FTP et ne publie rien.
L'absence d'un document ne bloque pas l'enregistrement.
"""
from __future__ import annotations

ETATS = (
    "a_verifier",
    "a_demander",
    "demande",
    "recu",
    "non_disponible",
    "non_applicable",
)

LIEN_NATURES = {
    "manuel_maitrise", "manuel_enrobes", "certificat_ce", "certificat_aqp",
    "declaration_performances", "plan_controle", "liste_fournisseurs",
    "catalogue_production", "technique", "autre",
    "etude_formulation", "rapport_essai",
    "rapport_pcg", "rapport_sensibilite_eau", "rapport_ornierage",
    "rapport_module", "rapport_fatigue",
}

DEFAULT_EXIGENCES = (
    ("technique", "FTP ou FTAE"),
    ("etude_formulation", "Étude de formulation"),
    ("rapport_essai", "Rapport d'essai"),
    ("declaration_performances", "Déclaration de performances"),
    ("certificat_ce", "Document de marquage CE"),
    ("certificat_aqp", "Certificat"),
    ("autre", "Autre document technique"),
)

ENROBE_RAPPORTS = (
    ("rapport_pcg", "Rapport PCG"),
    ("rapport_sensibilite_eau", "Rapport de sensibilité à l'eau"),
    ("rapport_ornierage", "Rapport d'orniérage"),
    ("rapport_module", "Rapport de module"),
    ("rapport_fatigue", "Rapport de fatigue"),
)


def is_enrobe(family, category) -> bool:
    text = f"{family or ''} {category or ''}".casefold()
    return "enrob" in text or "bitum" in text


def exigences_for_material(family, category, base=None) -> list[tuple[str, str]]:
    """Les enrobés distinguent les rapports attendus. Une croix de catalogue n'est pas une réception."""
    rows = [(item[0], item[1]) for item in (base or DEFAULT_EXIGENCES)]
    if not is_enrobe(family, category):
        return rows
    kept = [item for item in rows if item[0] != "rapport_essai"]
    present = {item[0] for item in kept}
    for nature, label in ENROBE_RAPPORTS:
        if nature not in present:
            kept.append((nature, label))
    return kept

SITUATIONS = {
    "catalogue_a_importer": {
        "libelle": "À importer / En cours de vérification",
        "actions": ["original", "reprendre_catalogue"],
    },
    "catalogue_importe": {
        "libelle": "Importé",
        "actions": ["original", "ouvrir_catalogue", "ajouter_revision"],
    },
    "ftp_publiee": {
        "libelle": "Publiée",
        "actions": ["original", "ouvrir_ftp", "ajouter_revision"],
    },
    "ftp_retiree": {
        "libelle": "Retirée",
        "actions": ["original", "historique"],
    },
    "ftp_suspendue": {
        "libelle": "Suspendue",
        "actions": ["original", "ouvrir_ftp", "historique"],
    },
    "ftp_en_cours": {
        "libelle": "En cours de vérification",
        "actions": ["original", "reprendre_ftp", "ajouter_revision"],
    },
    "document_conserve": {
        "libelle": "Conservé",
        "actions": ["original", "ajouter_revision"],
    },
}


def documentary_situation(
    *,
    nature_depot: str = "",
    liens: list | None = None,
    publication: dict | None = None,
    catalogue_references: int = 0,
    extraction_statut: str = "",
) -> dict:
    """État lu sur les rattachements réels. Le dépôt initial ne suffit pas."""
    items = list(liens or [])
    natures = {str(item.get("nature") or "") for item in items}
    catalogue_id = next(
        (
            int(item["catalogue_id"])
            for item in items
            if item.get("nature") == "catalogue_production" and item.get("catalogue_id")
        ),
        None,
    )
    produit_id = None if not publication else publication.get("produit_id")
    is_catalogue = "catalogue_production" in natures or nature_depot == "catalogue"
    if publication and publication.get("statut") == "publiee" and publication.get("disponibilite") == "suspendue":
        code = "ftp_suspendue"
    elif publication and publication.get("statut") == "publiee":
        code = "ftp_publiee"
    elif publication and publication.get("statut") == "archivee":
        code = "ftp_retiree"
    elif is_catalogue and int(catalogue_references or 0) > 0:
        code = "catalogue_importe"
    elif is_catalogue:
        code = "catalogue_a_importer"
    elif publication or nature_depot in ("", "ftp"):
        code = "ftp_en_cours"
    else:
        code = "document_conserve"
    chosen = SITUATIONS[code]
    return {
        "code": code,
        "libelle": chosen["libelle"],
        "actions": list(chosen["actions"]),
        "catalogue_id": catalogue_id,
        "produit_id": None if produit_id is None else int(produit_id),
        "extraction_statut": extraction_statut or "",
    }


def _column(connection, table: str, column: str) -> bool:
    return connection.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    ).fetchone() is not None


def _table(connection, table: str) -> bool:
    return connection.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'referentiel' AND table_name = %s
        """,
        (table,),
    ).fetchone() is not None


def publication_for_revision(connection, revision_id: int) -> dict | None:
    if not _table(connection, "revision_version") or not _table(connection, "version_technique"):
        return None
    disponibilite = (
        "COALESCE(v.disponibilite, 'disponible')"
        if _column(connection, "version_technique", "disponibilite")
        else "'disponible'"
    )
    row = connection.execute(
        f"""
        SELECT v.id, v.statut, v.produit_id, {disponibilite}
        FROM referentiel.revision_version rv
        JOIN referentiel.version_technique v ON v.id = rv.version_id
        WHERE rv.revision_id = %s
        ORDER BY CASE v.statut WHEN 'publiee' THEN 0 WHEN 'archivee' THEN 1 ELSE 2 END, v.numero DESC
        LIMIT 1
        """,
        (int(revision_id),),
    ).fetchone()
    if row is None:
        return None
    return {
        "version_id": int(row[0]),
        "statut": row[1],
        "produit_id": int(row[2]),
        "disponibilite": row[3] or "disponible",
    }


def catalogue_reference_count(connection, liens: list) -> int:
    if not _table(connection, "reference_production"):
        return 0
    identities = [
        int(item["catalogue_id"])
        for item in liens
        if item.get("nature") == "catalogue_production" and item.get("catalogue_id")
    ]
    if not identities:
        return 0
    row = connection.execute(
        "SELECT count(*) FROM referentiel.reference_production WHERE catalogue_id = ANY(%s)",
        (identities,),
    ).fetchone()
    return int(row[0] or 0)


def attach_situation(connection, snapshot: dict) -> dict:
    publication = publication_for_revision(connection, int(snapshot["revision"]["id"]))
    liens = snapshot.get("liens") or []
    snapshot["situation"] = documentary_situation(
        nature_depot=(snapshot.get("document") or {}).get("nature_depot") or "",
        liens=liens,
        publication=publication,
        catalogue_references=catalogue_reference_count(connection, liens),
        extraction_statut=snapshot.get("statut_extraction") or "",
    )
    return snapshot


def _error(message: str):
    from app.services.ftp_document_depot import FtpDocumentError
    raise FtpDocumentError(message)


def _reference_target(connection, reference_id: int) -> dict:
    row = connection.execute(
        """
        SELECT id, catalogue_id, produit_id
        FROM referentiel.reference_production
        WHERE id = %s
        """,
        (int(reference_id),),
    ).fetchone()
    if row is None:
        _error("Référence introuvable.")
    return {"id": int(row[0]), "catalogue_id": None if row[1] is None else int(row[1]), "produit_id": None if row[2] is None else int(row[2])}


def _material_labels(connection, reference_id: int | None) -> tuple[str, str]:
    if reference_id is None:
        return "", ""
    row = connection.execute(
        """
        SELECT COALESCE(famille, ''), COALESCE(categorie, '')
        FROM referentiel.reference_production
        WHERE id = %s
        """,
        (int(reference_id),),
    ).fetchone()
    if row is None:
        return "", ""
    return row[0] or "", row[1] or ""


def _as_expected(family: str, category: str, rows) -> list[dict]:
    return [
        {"nature": nature, "libelle": libelle}
        for nature, libelle in exigences_for_material(family, category, rows)
    ]


def align_trial_reports(connection, reference_id: int) -> None:
    """Remplace le rapport générique encore à vérifier par les rapports d'enrobé distincts."""
    if not _table(connection, "suivi_documentaire"):
        return
    family, category = _material_labels(connection, reference_id)
    if not is_enrobe(family, category):
        return
    connection.execute(
        """
        DELETE FROM referentiel.suivi_documentaire
        WHERE reference_id = %s
          AND nature = 'rapport_essai'
          AND etat = 'a_verifier'
          AND revision_id IS NULL
        """,
        (int(reference_id),),
    )
    for nature, label in exigences_for_material(family, category):
        connection.execute(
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


def _expected(connection, reference: dict | None, produit_id: int | None) -> list[dict]:
    family, category = _material_labels(connection, None if reference is None else reference.get("id"))
    if not _table(connection, "exigence_documentaire"):
        return _as_expected(family, category, DEFAULT_EXIGENCES)
    family_id = category_id = type_id = None
    if reference is not None and _column(connection, "reference_production", "famille_id"):
        ids = connection.execute(
            """
            SELECT famille_id, categorie_id, type_produit_id
            FROM referentiel.reference_production
            WHERE id = %s
            """,
            (int(reference["id"]),),
        ).fetchone()
        if ids is not None:
            family_id, category_id, type_id = ids
    rows = connection.execute(
        """
        SELECT nature, libelle
        FROM referentiel.exigence_documentaire
        WHERE actif
          AND (famille_id IS NULL OR famille_id = %s)
          AND (categorie_id IS NULL OR categorie_id = %s)
          AND (type_produit_id IS NULL OR type_produit_id = %s)
        ORDER BY id
        """,
        (family_id, category_id, type_id),
    ).fetchall()
    if not rows:
        return _as_expected(family, category, DEFAULT_EXIGENCES)
    return _as_expected(family, category, rows)


def _liens(connection, reference_id: int | None, produit_id: int | None) -> list[dict]:
    clauses = []
    params = []
    if reference_id is not None:
        clauses.append("l.reference_id = %s")
        params.append(int(reference_id))
    if produit_id is not None:
        clauses.append(
            """
            l.reference_id IN (
                SELECT id FROM referentiel.reference_production WHERE produit_id = %s
            )
            """
        )
        params.append(int(produit_id))
        if _table(connection, "revision_version"):
            clauses.append(
                """
                l.revision_id IN (
                    SELECT rv.revision_id
                    FROM referentiel.revision_version rv
                    JOIN referentiel.version_technique v ON v.id = rv.version_id
                    WHERE v.produit_id = %s
                )
                """
            )
            params.append(int(produit_id))
    if not clauses:
        return []
    rows = connection.execute(
        f"""
        SELECT l.nature, l.revision_id, r.nom_original
        FROM referentiel.document_lien l
        JOIN referentiel.revision_documentaire r ON r.id = l.revision_id
        WHERE {" OR ".join(clauses)}
        ORDER BY l.id
        """,
        tuple(params),
    ).fetchall()
    return [
        {"nature": item[0], "revision_id": int(item[1]), "nom_original": item[2] or ""}
        for item in rows
    ]


def _suivis(connection, reference_id: int | None, produit_id: int | None) -> list[dict]:
    if not _table(connection, "suivi_documentaire"):
        return []
    if reference_id is not None:
        clause = "reference_id = %s"
        params = (int(reference_id),)
    elif produit_id is not None:
        clause = """
            produit_id = %s
            OR reference_id IN (
                SELECT id FROM referentiel.reference_production WHERE produit_id = %s
            )
        """
        params = (int(produit_id), int(produit_id))
    else:
        return []
    rows = connection.execute(
        f"""
        SELECT id, nature, libelle, etat, revision_id
        FROM referentiel.suivi_documentaire
        WHERE {clause}
        ORDER BY id
        """,
        params,
    ).fetchall()
    return [
        {
            "id": int(item[0]),
            "nature": item[1],
            "libelle": item[2] or "",
            "etat": item[3],
            "revision_id": None if item[4] is None else int(item[4]),
        }
        for item in rows
    ]


def _events(connection, suivi_ids: list[int]) -> list[dict]:
    if not suivi_ids or not _table(connection, "suivi_evenement"):
        return []
    rows = connection.execute(
        """
        SELECT suivi_id, type_evenement, auteur, detail, survenu_le
        FROM referentiel.suivi_evenement
        WHERE suivi_id = ANY(%s)
        ORDER BY survenu_le, id
        """,
        (suivi_ids,),
    ).fetchall()
    return [
        {
            "suivi_id": int(item[0]),
            "type": item[1],
            "auteur": item[2],
            "detail": item[3] or "",
            "survenu_le": item[4].isoformat() if item[4] is not None else "",
        }
        for item in rows
    ]


def _compose(connection, reference: dict | None, produit_id: int | None) -> dict:
    expected = _expected(connection, reference, produit_id)
    reference_id = None if reference is None else reference["id"]
    liens = _liens(connection, reference_id, produit_id)
    suivis = _suivis(connection, reference_id, produit_id)
    by_nature = {}
    for item in suivis:
        by_nature[item["nature"]] = item
    received = {}
    for item in liens:
        received.setdefault(item["nature"], item)
    lines = []
    for item in expected:
        suivi = by_nature.get(item["nature"])
        lien = received.get(item["nature"])
        if lien is not None:
            etat = "recu"
            revision_id = lien["revision_id"]
        elif suivi is not None:
            etat = suivi["etat"]
            revision_id = suivi["revision_id"]
        else:
            etat = "a_verifier"
            revision_id = None
        lines.append({
            "nature": item["nature"],
            "libelle": (suivi or {}).get("libelle") or item["libelle"],
            "etat": etat,
            "revision_id": revision_id,
            "nom_original": "" if lien is None else lien["nom_original"],
            "suivi_id": None if suivi is None else suivi["id"],
        })
    known = {item["nature"] for item in lines}
    for nature, suivi in by_nature.items():
        if nature in known:
            continue
        lines.append({
            "nature": nature,
            "libelle": suivi["libelle"] or nature,
            "etat": "recu" if received.get(nature) else suivi["etat"],
            "revision_id": received.get(nature, {}).get("revision_id") or suivi["revision_id"],
            "nom_original": received.get(nature, {}).get("nom_original") or "",
            "suivi_id": suivi["id"],
        })
    return {
        "reference_id": reference_id,
        "produit_id": produit_id,
        "lignes": lines,
        "historique": _events(connection, [item["id"] for item in suivis]),
        "completude_bloquante": False,
    }


def reference_dossier(connection, reference_id: int) -> dict:
    reference = _reference_target(connection, reference_id)
    align_trial_reports(connection, reference_id)
    connection.commit()
    dossier = _compose(connection, reference, None)
    dossier["produit_id"] = reference["produit_id"]
    dossier["catalogue_id"] = reference["catalogue_id"]
    return dossier


def product_dossier(connection, produit_id: int) -> dict:
    found = connection.execute(
        "SELECT id FROM referentiel.produit WHERE id = %s",
        (int(produit_id),),
    ).fetchone()
    if found is None:
        _error("Produit introuvable.")
    return _compose(connection, None, int(produit_id))


def _event_type(etat: str, requested: str) -> str:
    if requested in {"demande", "relance", "reponse", "reception", "changement"}:
        return requested
    if etat == "demande":
        return "demande"
    if etat == "recu":
        return "reception"
    return "changement"


def record_suivi(connection, payload: dict, auteur: str) -> dict:
    """Enregistre un état ou une réception. Ne publie pas et n'importe pas."""
    if not _table(connection, "suivi_documentaire"):
        _error("Le suivi documentaire n'est pas disponible.")
    author = str(auteur or "").strip()
    if not author:
        _error("Auteur du suivi absent.")
    etat = str(payload.get("etat") or "").strip()
    if etat not in ETATS:
        _error("État documentaire inconnu.")
    nature = str(payload.get("nature") or "").strip()
    if not nature:
        _error("Nature documentaire absente.")
    reference_id = payload.get("reference_id")
    produit_id = payload.get("produit_id")
    formulation_id = payload.get("formulation_id")
    reference_id = None if reference_id in (None, "") else int(reference_id)
    produit_id = None if produit_id in (None, "") else int(produit_id)
    formulation_id = None if formulation_id in (None, "") else int(formulation_id)
    if reference_id is None and produit_id is None and formulation_id is None:
        _error("Le suivi doit concerner une référence, un produit ou une formulation.")
    if reference_id is not None:
        _reference_target(connection, reference_id)
        produit_id = None
    if formulation_id is not None:
        found = connection.execute(
            "SELECT 1 FROM referentiel.formulation WHERE id = %s",
            (formulation_id,),
        ).fetchone()
        if found is None:
            _error("Formulation introuvable.")
    revision_id = payload.get("revision_id")
    revision_id = None if revision_id in (None, "") else int(revision_id)
    if etat == "recu" and revision_id is not None:
        stored = connection.execute(
            "SELECT id FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone()
        if stored is None:
            _error("Révision documentaire introuvable.")
        linked = reference_id is not None or payload.get("catalogue_id") or payload.get("organisation_id") or payload.get("site_id")
        if nature in LIEN_NATURES and linked:
            connection.execute(
                """
                INSERT INTO referentiel.document_lien
                    (revision_id, organisation_id, site_id, catalogue_id, reference_id, nature)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    revision_id,
                    payload.get("organisation_id") or None,
                    payload.get("site_id") or None,
                    payload.get("catalogue_id") or None,
                    reference_id,
                    nature,
                ),
            )
    libelle = str(payload.get("libelle") or "").strip()
    existing = connection.execute(
        """
        SELECT id
        FROM referentiel.suivi_documentaire
        WHERE reference_id IS NOT DISTINCT FROM %s
          AND produit_id IS NOT DISTINCT FROM %s
          AND formulation_id IS NOT DISTINCT FROM %s
          AND nature = %s
        """,
        (reference_id, produit_id, formulation_id, nature),
    ).fetchone()
    if existing is None:
        suivi_id = connection.execute(
            """
            INSERT INTO referentiel.suivi_documentaire
                (reference_id, produit_id, formulation_id, nature, libelle, etat, revision_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (reference_id, produit_id, formulation_id, nature, libelle, etat, revision_id),
        ).fetchone()[0]
    else:
        suivi_id = int(existing[0])
        connection.execute(
            """
            UPDATE referentiel.suivi_documentaire
            SET libelle = CASE WHEN %s = '' THEN libelle ELSE %s END,
                etat = %s,
                revision_id = COALESCE(%s, revision_id)
            WHERE id = %s
            """,
            (libelle, libelle, etat, revision_id, suivi_id),
        )
    connection.execute(
        """
        INSERT INTO referentiel.suivi_evenement (suivi_id, type_evenement, auteur, detail)
        VALUES (%s, %s, %s, %s)
        """,
        (
            int(suivi_id),
            _event_type(etat, str(payload.get("type_evenement") or "").strip()),
            author,
            str(payload.get("detail") or "").strip(),
        ),
    )
    connection.commit()
    if reference_id is not None:
        return reference_dossier(connection, reference_id)
    if produit_id is not None:
        return product_dossier(connection, int(produit_id))
    return {
        "formulation_id": formulation_id,
        "lignes": [],
        "historique": [],
        "completude_bloquante": False,
    }
