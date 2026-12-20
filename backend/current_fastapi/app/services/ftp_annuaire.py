"""Organisations, sites, catalogues et identification complémentaire.

Le chargement initial ne crée pas de raison sociale, d'adresse ni de lien
juridique qui n'ont pas été fournis. STYRELF reste un liant, jamais une
organisation ni un site. Une référence de catalogue n'ouvre pas de version
technique. Les laboratoires d'un manuel de centrale ne sont pas recopiés
sur une FTP.
"""
from __future__ import annotations

from datetime import date

from app.services.ftp_document_depot import FtpDocumentError

PROVENANCES = {"extraite", "referentiel", "manuelle", "catalogue", "inconnue", "non_applicable"}
SITE_TYPES = {"centrale_enrobage", "centrale_beton", "carriere", "usine", "recyclage", "autre"}
ORG_ROLES = {"fabricant", "producteur", "fournisseur", "distributeur", "exploitant", "rattachement", "emetteur"}
SITE_ROLES = {"exploitant", "fournisseur", "distributeur", "rattachement"}
DOCUMENT_NATURES = {
    "manuel_maitrise", "manuel_enrobes", "certificat_ce", "certificat_aqp",
    "declaration_performances", "plan_controle", "liste_fournisseurs",
    "catalogue_production", "technique", "autre",
    "etude_formulation", "rapport_essai",
}


def _stored_informations(value) -> list:
    if isinstance(value, str):
        import json
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    if isinstance(value, dict):
        items = value.get("informations")
        return items if isinstance(items, list) else []
    return []
def _documentary_number(raw, numero_ftp, revision) -> str:
    """Numéro écrit par le producteur. L'identifiant interne FTP000.00 n'est pas affiché."""
    text = str(raw or "").strip()
    if not text:
        return ""
    internal = ftp_identifiant(numero_ftp, revision)
    if internal and text == internal:
        return ""
    folded = text.upper()
    if folded.startswith("FTP") and folded[3:].replace(".", "", 1).isdigit():
        return ""
    return text


def ftp_identifiant(numero_ftp, revision) -> str:
    """FTPxxx.xx : numéro permanent du produit et indice de la version technique."""
    if numero_ftp in (None, "") or revision in (None, ""):
        return ""
    return f"FTP{int(numero_ftp):03d}.{int(revision):02d}"


LAB_ROLES = {
    "laboratoire_essais": "essais",
    "laboratoire_formulateur": "formulateur",
    "laboratoire_controle": "controle",
    "laboratoire_emetteur": "emetteur",
}

PLANTS = (
    ("Dijon Valmy", "NGE"),
    ("A432 Pérouges", "NGE"),
    ("La Chavanne", "GMS"),
    ("Sillans", "GMS"),
    ("Pusignan", "P2R"),
    ("Mornant", "E.O.L. – MGB"),
    ("RCEA Palinges", "Siorat"),
    ("Ternay", "RSE"),
    ("Torcy", "Guinot"),
    ("Chalon Enrobés", "Guinot"),
    ("Yssingeaux", "SRE"),
    ("BBCI", "Bonnefoy"),
    ("GESAB", "Eurovia"),
    ("Morvan Enrobés", "DTE"),
    ("Dijon Enrobés", "DTE"),
    ("Besançon Enrobés", ""),
    ("Varennes-sur-Morge", "SEC"),
    ("Chêne-en-Semine", "SEG"),
)

IDENTIFIED = {
    "SEC": {
        "nom": "Société des Enrobés Clermontois",
        "sigle": "SEC",
        "raison_sociale": "Société des Enrobés Clermontois",
    },
    "SEG": {
        "nom": "Société des Enrobés du Genevois",
        "sigle": "SEG",
        "raison_sociale": "Société des Enrobés du Genevois",
        "adresse": "498 avenue du Peuras, 38210 Tullins",
    },
}

SITE_FACTS = {
    "Varennes-sur-Morge": {
        "adresse": "Les Graves, Varennes-sur-Morge (63)",
        "source_titre": "2023 MPE SEC version A7.pdf",
        "source_indice": "A7",
        "source_date": date(2023, 11, 30),
        "facts": (
            ("constructeur", "ERMONT", ""),
            ("type_installation", "TSM 17 MAJOR", ""),
            ("mise_en_service", "2002", ""),
            ("capacite", "250", "t/h"),
            ("laboratoire_formulation", "Délégation Technique Déléguée Centre Est – Auvergne, Clermont-Ferrand", ""),
            ("laboratoire_controle", "DTD Centre Est", ""),
        ),
    },
    "Chêne-en-Semine": {
        "adresse": "ZA La Croisée, 74270 Chêne-en-Semine",
        "source_titre": "1 - Manuel de maitrise de la production SEG 131015.pdf",
        "source_indice": "1",
        "source_date": date(2015, 10, 13),
        "facts": (
            ("constructeur", "AMMANN", ""),
            ("type_installation", "UNIBATCH 240", ""),
            ("capacite", "170", "t/h"),
            ("laboratoire_formulation", "EPSILON, Anse", ""),
            ("laboratoire_controle", "GUINTOLI, situé sur la centrale", ""),
        ),
    },
}


def _execute(connection, sql: str, params=None):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql, params or ())
    return connection.execute(sql, params or ())


def _one(connection, sql: str, params=None):
    row = _execute(connection, sql, params).fetchone()
    return None if row is None else row[0]


def _text(value) -> str:
    return str(value or "").strip()


def organisation_label(nom: str = "", sigle: str = "", raison_sociale: str = "") -> str:
    """Affiche le sigle et la raison sociale sans remplacer l'un par l'autre."""
    short = _text(sigle)
    legal = _text(raison_sociale)
    name = _text(nom)
    if short and legal and short.casefold() != legal.casefold():
        return f"{short} — {legal}"
    if short and name and short.casefold() != name.casefold() and not legal:
        return f"{short} — {name}"
    return legal or short or name


def _commit(connection) -> None:
    if hasattr(connection, "commit"):
        connection.commit()


def _event(connection, auteur: str, detail: str, organisation_id=None, site_id=None, catalogue_id=None) -> None:
    _execute(
        connection,
        """
        INSERT INTO referentiel.annuaire_evenement
            (organisation_id, site_id, catalogue_id, type_evenement, auteur, detail)
        VALUES (%s, %s, %s, 'mise_a_jour', %s, %s)
        """,
        (organisation_id, site_id, catalogue_id, _text(auteur) or "referentiel", detail),
    )


def _find_organisation(connection, nom: str, sigle: str = ""):
    if sigle:
        found = _execute(
            connection,
            "SELECT id FROM referentiel.organisation WHERE lower(sigle) = lower(%s) LIMIT 1",
            (sigle,),
        ).fetchone()
        if found:
            return int(found[0])
    found = _execute(
        connection,
        "SELECT id FROM referentiel.organisation WHERE lower(nom) = lower(%s) OR lower(sigle) = lower(%s) LIMIT 1",
        (nom, nom),
    ).fetchone()
    return None if found is None else int(found[0])


def _ensure_role(connection, organisation_id: int, role: str) -> None:
    if role not in ORG_ROLES:
        raise FtpDocumentError("Rôle d'organisation inconnu.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.organisation_role (organisation_id, role)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING
        """,
        (organisation_id, role),
    )


def _fill_empty(connection, organisation_id: int, fields: dict) -> None:
    current = _execute(
        connection,
        """
        SELECT raison_sociale, nom_commercial, sigle, adresse, telephone, courriel, code
        FROM referentiel.organisation WHERE id = %s
        """,
        (organisation_id,),
    ).fetchone()
    if current is None:
        return
    mapping = {
        "raison_sociale": current[0],
        "nom_commercial": current[1],
        "sigle": current[2],
        "adresse": current[3],
        "telephone": current[4],
        "courriel": current[5],
        "code": current[6],
    }
    for key, previous in mapping.items():
        incoming = _text(fields.get(key))
        if previous or not incoming:
            continue
        _execute(
            connection,
            f"UPDATE referentiel.organisation SET {key} = %s WHERE id = %s",
            (incoming, organisation_id),
        )


def ensure_organisation(connection, nom: str, role: str = "", **fields) -> int:
    label = _text(fields.get("nom") or nom)
    sigle = _text(fields.get("sigle"))
    if not label:
        raise FtpDocumentError("Nom d'organisation absent.")
    if label.lower() == "styrelf" or sigle.lower() == "styrelf":
        raise FtpDocumentError("STYRELF est un liant bitumineux. Il n'est ni une organisation ni un site.")
    found = _find_organisation(connection, label, sigle)
    if found is None:
        found = int(_execute(
            connection,
            """
            INSERT INTO referentiel.organisation
                (nom, code, raison_sociale, nom_commercial, sigle, adresse, telephone, courriel)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                label,
                _text(fields.get("code")),
                _text(fields.get("raison_sociale")),
                _text(fields.get("nom_commercial")),
                sigle,
                _text(fields.get("adresse")),
                _text(fields.get("telephone")),
                _text(fields.get("courriel")),
            ),
        ).fetchone()[0])
    else:
        _fill_empty(connection, found, fields)
    if role:
        _ensure_role(connection, found, role)
    return found


def ensure_site(connection, nom: str, organisation_id: int | None, type_site: str = "centrale_enrobage", adresse: str = "") -> int:
    label = _text(nom)
    if not label:
        raise FtpDocumentError("Nom de site absent.")
    if label.lower() == "styrelf":
        raise FtpDocumentError("STYRELF est un liant bitumineux. Il n'est ni une organisation ni un site.")
    if type_site not in SITE_TYPES:
        raise FtpDocumentError("Type de site inconnu.")
    found = _execute(
        connection,
        "SELECT id FROM referentiel.site WHERE lower(nom) = lower(%s) LIMIT 1",
        (label,),
    ).fetchone()
    if found is None:
        found_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.site (organisation_id, nom, type_site, adresse)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (organisation_id, label, type_site, _text(adresse)),
        ).fetchone()[0])
    else:
        found_id = int(found[0])
        if adresse:
            _execute(
                connection,
                """
                UPDATE referentiel.site
                SET adresse = %s
                WHERE id = %s AND btrim(adresse) = ''
                """,
                (_text(adresse), found_id),
            )
        if organisation_id is not None:
            _execute(
                connection,
                """
                UPDATE referentiel.site
                SET organisation_id = %s
                WHERE id = %s AND organisation_id IS NULL
                """,
                (organisation_id, found_id),
            )
    return found_id


def _link_site(connection, site_id: int, organisation_id: int | None, role: str = "exploitant") -> None:
    if organisation_id is None:
        return
    if role not in SITE_ROLES:
        raise FtpDocumentError("Rôle de site inconnu.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.site_organisation (site_id, organisation_id, role)
        VALUES (%s, %s, %s)
        ON CONFLICT DO NOTHING
        """,
        (site_id, organisation_id, role),
    )
    if role == "exploitant":
        _ensure_role(connection, organisation_id, "exploitant")


def _add_fact(connection, site_id: int, code: str, valeur: str, unite: str, source: dict) -> None:
    exists = _one(
        connection,
        """
        SELECT id FROM referentiel.site_information
        WHERE site_id = %s AND code = %s AND valeur = %s AND source_titre = %s
        """,
        (site_id, code, valeur, source["source_titre"]),
    )
    if exists is not None:
        return
    _execute(
        connection,
        """
        INSERT INTO referentiel.site_information
            (site_id, code, valeur, unite, portee, source_titre, source_indice, source_date)
        VALUES (%s, %s, %s, %s, 'documentaire', %s, %s, %s)
        """,
        (site_id, code, valeur, unite, source["source_titre"], source["source_indice"], source["source_date"]),
    )


def load_initial_plants(connection) -> dict:
    """Charge les centrales fournies. Un second passage ne crée pas de doublon."""
    organisations = 0
    sites = 0
    before_org = int(_one(connection, "SELECT count(*) FROM referentiel.organisation") or 0)
    before_site = int(_one(connection, "SELECT count(*) FROM referentiel.site") or 0)
    for site_name, org_label in PLANTS:
        organisation_id = None
        if org_label:
            identity = IDENTIFIED.get(org_label, {"nom": org_label})
            fields = {key: value for key, value in identity.items() if key != "nom"}
            organisation_id = ensure_organisation(connection, identity.get("nom") or org_label, "exploitant", **fields)
        site_id = ensure_site(
            connection,
            site_name,
            organisation_id,
            "centrale_enrobage",
            SITE_FACTS.get(site_name, {}).get("adresse", ""),
        )
        _link_site(connection, site_id, organisation_id, "exploitant")
        facts = SITE_FACTS.get(site_name)
        if facts:
            for code, valeur, unite in facts["facts"]:
                _add_fact(connection, site_id, code, valeur, unite, facts)
    organisations = int(_one(connection, "SELECT count(*) FROM referentiel.organisation") or 0) - before_org
    sites = int(_one(connection, "SELECT count(*) FROM referentiel.site") or 0) - before_site
    return {"organisations_creees": organisations, "sites_crees": sites}


def _rows(connection, sql: str, params=None) -> list:
    return list(_execute(connection, sql, params).fetchall())


def list_directory(connection) -> dict:
    organisations = []
    grouped: dict[int, dict] = {}
    for row in _rows(
        connection,
        """
        SELECT o.id, o.nom, o.sigle, o.raison_sociale, o.actif, COALESCE(r.role, '')
        FROM referentiel.organisation o
        LEFT JOIN referentiel.organisation_role r ON r.organisation_id = o.id
        ORDER BY o.nom, r.role
        """,
    ):
        item = grouped.setdefault(int(row[0]), {
            "id": int(row[0]), "nom": row[1], "sigle": row[2] or "", "raison_sociale": row[3] or "",
            "actif": bool(row[4]), "roles": [],
        })
        if row[5]:
            item["roles"].append(row[5])
    for item in grouped.values():
        item["libelle"] = organisation_label(item["nom"], item["sigle"], item["raison_sociale"])
    organisations = list(grouped.values())
    sites = [
        {
            "id": int(row[0]),
            "nom": row[1],
            "type_site": row[2],
            "adresse": row[3],
            "actif": bool(row[4]),
            "organisation": organisation_label(row[5], row[6], row[7]),
            "sigle": row[6] or "",
            "raison_sociale": row[7] or "",
            "organisation_id": None if row[8] is None else int(row[8]),
            "organisations": [],
        }
        for row in _rows(
            connection,
            """
            SELECT s.id, s.nom, s.type_site, s.adresse, s.actif, o.nom, o.sigle, o.raison_sociale, s.organisation_id
            FROM referentiel.site s
            LEFT JOIN referentiel.organisation o ON o.id = s.organisation_id
            ORDER BY s.nom
            """,
        )
    ]
    links = {}
    for row in _rows(
        connection,
        """
        SELECT lien.site_id, o.id, o.nom, o.sigle, o.raison_sociale, lien.role
        FROM referentiel.site_organisation lien
        JOIN referentiel.organisation o ON o.id = lien.organisation_id
        ORDER BY lien.site_id, lien.role, o.nom
        """,
    ):
        links.setdefault(int(row[0]), []).append({
            "id": int(row[1]),
            "nom": row[2],
            "sigle": row[3] or "",
            "raison_sociale": row[4] or "",
            "libelle": organisation_label(row[2], row[3], row[4]),
            "role": row[5] or "",
        })
    for site in sites:
        attached = list(links.get(site["id"], []))
        if site["organisation_id"] and not any(item["id"] == site["organisation_id"] for item in attached):
            attached.insert(0, {
                "id": site["organisation_id"],
                "nom": site["raison_sociale"] or site["organisation"],
                "sigle": site["sigle"],
                "raison_sociale": site["raison_sociale"],
                "libelle": site["organisation"],
                "role": "",
            })
        site["organisations"] = attached
    laboratories = [
        {"id": int(row[0]), "code": row[1] or "", "nom": row[2], "interne": bool(row[3])}
        for row in _rows(
            connection,
            """
            SELECT id, code, nom, true FROM core.laboratoires
            UNION ALL
            SELECT id, COALESCE(code, ''), nom, false FROM referentiel.laboratoire_externe
            ORDER BY 3
            """,
        )
    ]
    catalogues = [
        {
            "id": int(row[0]),
            "titre": row[1],
            "indice": row[2],
            "date_edition": row[3].isoformat() if row[3] else "",
            "statut": row[4],
            "disponible": bool(row[5]),
            "organisation": organisation_label(row[6], row[7], row[8]),
            "sigle": row[7] or "",
            "raison_sociale": row[8] or "",
        }
        for row in _rows(
            connection,
            """
            SELECT c.id, c.titre, c.indice, c.date_edition, c.statut, c.disponible, o.nom, o.sigle, o.raison_sociale
            FROM referentiel.catalogue_production c
            LEFT JOIN referentiel.organisation o ON o.id = c.organisation_id
            ORDER BY c.titre
            """,
        )
    ]
    return {
        "organisations": organisations,
        "sites": sites,
        "laboratoires": laboratories,
        "catalogues": catalogues,
    }


def organisation_sheet(connection, organisation_id: int) -> dict:
    row = _execute(
        connection,
        """
        SELECT id, nom, code, raison_sociale, nom_commercial, sigle, adresse, telephone, courriel, actif
        FROM referentiel.organisation WHERE id = %s
        """,
        (int(organisation_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Organisation introuvable.")
    roles = [item[0] for item in _rows(connection, "SELECT role FROM referentiel.organisation_role WHERE organisation_id = %s ORDER BY role", (int(organisation_id),))]
    contacts = [
        {"id": int(item[0]), "nom": item[1], "fonction": item[2], "telephone": item[3], "courriel": item[4]}
        for item in _rows(connection, "SELECT id, nom, fonction, telephone, courriel FROM referentiel.organisation_contact WHERE organisation_id = %s ORDER BY nom", (int(organisation_id),))
    ]
    sites = [
        {"id": int(item[0]), "nom": item[1], "type_site": item[2], "role": item[3]}
        for item in _rows(
            connection,
            """
            SELECT s.id, s.nom, s.type_site, lien.role
            FROM referentiel.site_organisation lien
            JOIN referentiel.site s ON s.id = lien.site_id
            WHERE lien.organisation_id = %s
            ORDER BY s.nom, lien.role
            """,
            (int(organisation_id),),
        )
    ]
    documents = _linked_documents(connection, "organisation_id", int(organisation_id))
    history = _history(connection, "organisation_id", int(organisation_id))
    return {
        "id": int(row[0]), "nom": row[1], "code": row[2], "raison_sociale": row[3] or "",
        "nom_commercial": row[4], "sigle": row[5] or "", "adresse": row[6], "telephone": row[7],
        "courriel": row[8], "actif": bool(row[9]), "roles": roles, "contacts": contacts,
        "libelle": organisation_label(row[1], row[5], row[3]),
        "sites": sites, "documents": documents, "historique": history,
    }


def site_sheet(connection, site_id: int) -> dict:
    row = _execute(
        connection,
        """
        SELECT s.id, s.nom, s.type_site, s.adresse, s.localisation, s.actif, s.organisation_id,
               o.nom, o.sigle, o.raison_sociale
        FROM referentiel.site s
        LEFT JOIN referentiel.organisation o ON o.id = s.organisation_id
        WHERE s.id = %s
        """,
        (int(site_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Site introuvable.")
    organisations = [
        {
            "id": int(item[0]),
            "nom": item[1],
            "sigle": item[2] or "",
            "raison_sociale": item[3] or "",
            "libelle": organisation_label(item[1], item[2], item[3]),
            "role": item[4],
        }
        for item in _rows(
            connection,
            """
            SELECT o.id, o.nom, o.sigle, o.raison_sociale, lien.role
            FROM referentiel.site_organisation lien
            JOIN referentiel.organisation o ON o.id = lien.organisation_id
            WHERE lien.site_id = %s
            ORDER BY o.nom, lien.role
            """,
            (int(site_id),),
        )
    ]
    informations = [
        {
            "id": int(item[0]),
            "code": item[1], "valeur": item[2], "unite": item[3], "portee": item[4],
            "source_titre": item[5], "source_indice": item[6],
            "source_date": item[7].isoformat() if item[7] else "",
        }
        for item in _rows(
            connection,
            """
            SELECT id, code, valeur, unite, portee, source_titre, source_indice, source_date
            FROM referentiel.site_information
            WHERE site_id = %s
            ORDER BY source_date NULLS LAST, code
            """,
            (int(site_id),),
        )
    ]
    catalogues = site_catalogues(connection, int(site_id))
    products = [
        {"id": int(item[0]), "nom": item[1]}
        for item in _rows(
            connection,
            """
            SELECT p.id, p.nom
            FROM referentiel.produit_site lien
            JOIN referentiel.produit p ON p.id = lien.produit_id
            WHERE lien.site_id = %s
            ORDER BY p.nom
            """,
            (int(site_id),),
        )
    ]
    formulations = [
        {"id": int(item[0]), "nom": item[1], "produit_id": int(item[2]), "produit": item[3]}
        for item in _rows(
            connection,
            """
            SELECT DISTINCT f.id, f.nom, p.id, p.nom
            FROM referentiel.formulation f
            JOIN referentiel.produit p ON p.id = f.produit_id
            LEFT JOIN referentiel.produit_site ps ON ps.produit_id = p.id AND ps.site_id = %s
            LEFT JOIN referentiel.formulation_site fs ON fs.formulation_id = f.id AND fs.site_id = %s
            WHERE ps.produit_id IS NOT NULL OR fs.formulation_id IS NOT NULL
            ORDER BY f.nom
            """,
            (int(site_id), int(site_id)),
        )
    ]
    return {
        "id": int(row[0]), "nom": row[1], "type_site": row[2], "adresse": row[3],
        "localisation": row[4], "actif": bool(row[5]),
        "organisation_id": None if row[6] is None else int(row[6]),
        "organisation": organisation_label(row[7], row[8], row[9]),
        "sigle": row[8] or "",
        "raison_sociale": row[9] or "",
        "telephone": _information_value(informations, "telephone"),
        "courriel": _information_value(informations, "courriel"),
        "organisations": organisations,
        "informations": informations,
        "catalogues": catalogues,
        "produits": products,
        "formulations": formulations,
        "documents": _linked_documents(connection, "site_id", int(site_id)),
        "historique": _history(connection, "site_id", int(site_id)),
    }


def _information_value(informations: list[dict], code: str) -> str:
    verified = [item["valeur"] for item in informations if item["code"] == code and item["portee"] == "verifiee"]
    return verified[-1] if verified else ""


def site_catalogues(connection, site_id: int) -> list[dict]:
    catalogues = []
    for row in _rows(
        connection,
        """
        SELECT c.id, c.titre, c.indice, c.date_edition, c.statut, c.disponible, o.nom, o.sigle, o.raison_sociale
        FROM referentiel.catalogue_site lien
        JOIN referentiel.catalogue_production c ON c.id = lien.catalogue_id
        LEFT JOIN referentiel.organisation o ON o.id = c.organisation_id
        WHERE lien.site_id = %s
        ORDER BY c.date_edition NULLS LAST, c.titre
        """,
        (int(site_id),),
    ):
        catalogues.append({
            "id": int(row[0]),
            "titre": row[1],
            "indice": row[2],
            "date_edition": row[3].isoformat() if row[3] else "",
            "statut": row[4],
            "disponible": bool(row[5]),
            "organisation": organisation_label(row[6], row[7], row[8]),
            "sigle": row[7] or "",
            "raison_sociale": row[8] or "",
            "references": _attach_reference_documents(connection, _references(connection, int(row[0]), int(site_id))),
        })
    return catalogues


def _has_column(connection, table: str, column: str) -> bool:
    return _one(
        connection,
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    ) is not None


def _references(connection, catalogue_id: int, site_id: int | None = None) -> list[dict]:
    params = [catalogue_id]
    site_clause = ""
    if site_id is not None:
        site_clause = "AND (r.site_id = %s OR r.site_id IS NULL)"
        params.append(site_id)
    documentary = (
        "COALESCE(r.libelle_documentaire, '')"
        if _has_column(connection, "reference_production", "libelle_documentaire")
        else "''"
    )
    documentary_data = (
        "COALESCE(r.donnees_documentaires, '{}'::jsonb)"
        if _has_column(connection, "reference_production", "donnees_documentaires")
        else "'{}'::jsonb"
    )
    return [
        {
            "id": int(item[0]),
            "code": item[1],
            "appellation_francaise": item[2],
            "appellation_europeenne": item[3],
            "designation_commerciale": item[4],
            "groupe": item[5],
            "liant": item[6],
            "niveau_etude": item[7],
            "granularite": item[8],
            "classe": item[9],
            "disponible": bool(item[10]),
            "produit_id": None if item[11] is None else int(item[11]),
            "version_id": None if item[12] is None else int(item[12]),
            "site_id": None if item[13] is None else int(item[13]),
            "reference_normative": item[14] or "",
            "famille": item[15] or "",
            "categorie": item[16] or "",
            "taux_recyclage": item[17] or "",
            "complement": item[18] or "",
            "site_nom": item[19] or "",
            "produit_nom": item[20] or "",
            "identifiant": _documentary_number(item[25], item[21], item[22]),
            "etat": reference_etat({"version_id": item[12], "documents": []}),
            "libelle_documentaire": item[23] or "",
            "informations": _stored_informations(item[24]),
        }
        for item in _rows(
            connection,
            f"""
            SELECT r.id, r.code, r.appellation_francaise, r.appellation_europeenne,
                   r.designation_commerciale, r.groupe, r.liant, r.niveau_etude,
                   r.granularite, r.classe, r.disponible, r.produit_id, r.version_id, r.site_id,
                   r.reference_normative, r.famille, r.categorie, r.taux_recyclage, r.complement,
                   COALESCE(s.nom, ''), COALESCE(p.nom, ''), p.numero_ftp,
                   (
                       SELECT v.numero
                       FROM referentiel.version_technique v
                       WHERE v.produit_id = p.id AND v.statut = 'publiee'
                   ORDER BY v.numero DESC
                   LIMIT 1
                   ),
                   {documentary},
                   {documentary_data},
                   COALESCE((
                       SELECT NULLIF(btrim(COALESCE(
                           b.contenu #>> '{{identification,numero_document}}',
                           b.contenu #>> '{{identification,numero_ftp}}',
                           ''
                       )), '')
                       FROM referentiel.verification_brouillon b
                       JOIN referentiel.revision_version rv ON rv.revision_id = b.revision_id
                       JOIN referentiel.version_technique v ON v.id = rv.version_id
                       WHERE p.id IS NOT NULL AND v.produit_id = p.id AND v.statut = 'publiee'
                       ORDER BY b.enregistre_le DESC
                       LIMIT 1
                   ), '')
            FROM referentiel.reference_production r
            LEFT JOIN referentiel.site s ON s.id = r.site_id
            LEFT JOIN referentiel.produit p ON p.id = r.produit_id
            WHERE r.catalogue_id = %s {site_clause}
            ORDER BY r.code
            """,
            tuple(params),
        )
    ]


def catalogue_sheet(connection, catalogue_id: int) -> dict:
    row = _execute(
        connection,
        """
        SELECT c.id, c.titre, c.indice, c.date_edition, c.statut, c.disponible, c.organisation_id,
               o.nom, o.sigle, o.raison_sociale
        FROM referentiel.catalogue_production c
        LEFT JOIN referentiel.organisation o ON o.id = c.organisation_id
        WHERE c.id = %s
        """,
        (int(catalogue_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Catalogue introuvable.")
    sites = [
        {
            "id": int(item[0]),
            "nom": item[1],
            "type_site": item[2],
            "organisation_id": None if item[3] is None else int(item[3]),
            "sigle": item[4] or "",
            "organisation": organisation_label(item[5], item[4], item[6]),
        }
        for item in _rows(
            connection,
            """
            SELECT s.id, s.nom, s.type_site, s.organisation_id, COALESCE(o.sigle, ''), COALESCE(o.nom, ''), COALESCE(o.raison_sociale, '')
            FROM referentiel.catalogue_site lien
            JOIN referentiel.site s ON s.id = lien.site_id
            LEFT JOIN referentiel.organisation o ON o.id = s.organisation_id
            WHERE lien.catalogue_id = %s
            ORDER BY s.nom
            """,
            (int(catalogue_id),),
        )
    ]
    editions = [
        {"id": int(item[0]), "indice": item[1], "date_edition": item[2].isoformat() if item[2] else "", "detail": item[3]}
        for item in _rows(
            connection,
            "SELECT id, indice, date_edition, detail FROM referentiel.catalogue_edition WHERE catalogue_id = %s ORDER BY id",
            (int(catalogue_id),),
        )
    ]
    return {
        "id": int(row[0]), "titre": row[1], "indice": row[2],
        "date_edition": row[3].isoformat() if row[3] else "",
        "statut": row[4], "disponible": bool(row[5]),
        "organisation_id": None if row[6] is None else int(row[6]),
        "organisation": organisation_label(row[7], row[8], row[9]),
        "sigle": row[8] or "",
        "raison_sociale": row[9] or "",
        "sites": sites,
        "editions": editions,
        "references": _attach_reference_documents(connection, _references(connection, int(catalogue_id))),
        "documents": _linked_documents(connection, "catalogue_id", int(catalogue_id)),
        "historique": _history(connection, "catalogue_id", int(catalogue_id)),
    }


def reference_etat(reference: dict) -> str:
    """État documentaire d'une référence. Une FTP publiée exige une version technique."""
    documents = [doc for doc in reference.get("documents") or [] if doc.get("usage") != "justificatif"]
    open_docs = [doc for doc in documents if doc.get("statut") in {"recue", "interpretee"}]
    published = bool(reference.get("version_id"))
    if len(open_docs) > 1 or (len(open_docs) == 1 and published):
        return "En cours de traitement"
    if len(open_docs) == 1:
        return "En vérification" if open_docs[0].get("statut") == "interpretee" else "FTP reçue"
    return "FTP publiée" if published else "FTP à demander"


def _attach_reference_documents(connection, references: list[dict]) -> list[dict]:
    """Relie chaque référence aux FTP déjà déposées, avec leur statut de traitement existant."""
    for item in references:
        item["documents"] = []
    if not references:
        return references
    from app.services.ftp_verification import treatment_statut

    ids = tuple(int(item["id"]) for item in references)
    placeholders = ", ".join(["%s"] * len(ids))
    grouped: dict[int, list[dict]] = {item_id: [] for item_id in ids}
    for reference_id, revision_id, name, title, usage, extraction in _rows(
        connection,
        f"""
        SELECT lien.reference_id, lien.revision_id, r.nom_original, d.titre, d.usage,
               COALESCE((
                   SELECT e.statut
                   FROM referentiel.extraction e
                   WHERE e.revision_id = lien.revision_id
                   ORDER BY e.id DESC
                   LIMIT 1
               ), '')
        FROM referentiel.document_lien lien
        JOIN referentiel.revision_documentaire r ON r.id = lien.revision_id
        JOIN referentiel.document d ON d.id = r.document_id
        WHERE lien.reference_id IN ({placeholders})
        ORDER BY lien.reference_id, lien.id
        """,
        ids,
    ):
        if usage != "ftp":
            continue
        grouped[int(reference_id)].append({
            "revision_id": int(revision_id),
            "nom_original": name or "",
            "titre": title or "",
            "usage": usage,
            "statut": treatment_statut(connection, int(revision_id), extraction or "recue"),
        })
    for item in references:
        item["documents"] = grouped.get(int(item["id"]), [])
        item["etat"] = reference_etat(item)
    return references


def _linked_documents(connection, column: str, entity_id: int) -> list[dict]:
    if column not in {"organisation_id", "site_id", "catalogue_id", "reference_id"}:
        raise FtpDocumentError("Rattachement documentaire inconnu.")
    return [
        {
            "id": int(item[0]),
            "revision_id": int(item[1]),
            "nature": item[2],
            "titre": item[3],
            "nom_original": item[4],
            "empreinte_sha256": item[5],
            "usage": item[6],
        }
        for item in _rows(
            connection,
            f"""
            SELECT lien.id, lien.revision_id, lien.nature, d.titre, r.nom_original, r.empreinte_sha256, d.usage
            FROM referentiel.document_lien lien
            JOIN referentiel.revision_documentaire r ON r.id = lien.revision_id
            JOIN referentiel.document d ON d.id = r.document_id
            WHERE lien.{column} = %s
            ORDER BY lien.id
            """,
            (entity_id,),
        )
    ]


def _history(connection, column: str, entity_id: int) -> list[dict]:
    return [
        {
            "type": item[0],
            "auteur": item[1],
            "survenu_le": item[2].isoformat() if item[2] else "",
            "detail": item[3],
        }
        for item in _rows(
            connection,
            f"""
            SELECT type_evenement, auteur, survenu_le, detail
            FROM referentiel.annuaire_evenement
            WHERE {column} = %s
            ORDER BY survenu_le, id
            """,
            (entity_id,),
        )
    ]


def create_organisation(connection, payload: dict, auteur: str) -> dict:
    fields = {key: value for key, value in payload.items() if key not in {"nom", "role"}}
    organisation_id = ensure_organisation(
        connection,
        _text(payload.get("nom")),
        _text(payload.get("role")),
        **fields,
    )
    _event(connection, auteur, "Organisation enregistrée.", organisation_id=organisation_id)
    _commit(connection)
    return organisation_sheet(connection, organisation_id)


def update_organisation(connection, organisation_id: int, payload: dict, auteur: str) -> dict:
    if _one(connection, "SELECT id FROM referentiel.organisation WHERE id = %s", (int(organisation_id),)) is None:
        raise FtpDocumentError("Organisation introuvable.")
    allowed = ("raison_sociale", "nom_commercial", "sigle", "adresse", "telephone", "courriel", "code")
    for key in allowed:
        if key in payload:
            _execute(
                connection,
                f"UPDATE referentiel.organisation SET {key} = %s WHERE id = %s",
                (_text(payload.get(key)), int(organisation_id)),
            )
    if "actif" in payload:
        _execute(
            connection,
            "UPDATE referentiel.organisation SET actif = %s WHERE id = %s",
            (bool(payload.get("actif")), int(organisation_id)),
        )
    if payload.get("role"):
        _ensure_role(connection, int(organisation_id), _text(payload.get("role")))
    _event(connection, auteur, "Organisation mise à jour.", organisation_id=int(organisation_id))
    _commit(connection)
    return organisation_sheet(connection, int(organisation_id))


def add_contact(connection, organisation_id: int, payload: dict, auteur: str) -> dict:
    nom = _text(payload.get("nom"))
    if not nom:
        raise FtpDocumentError("Nom du contact absent.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.organisation_contact (organisation_id, nom, fonction, telephone, courriel)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (int(organisation_id), nom, _text(payload.get("fonction")), _text(payload.get("telephone")), _text(payload.get("courriel"))),
    )
    _event(connection, auteur, f"Contact {nom}.", organisation_id=int(organisation_id))
    _commit(connection)
    return organisation_sheet(connection, int(organisation_id))


def create_site(connection, payload: dict, auteur: str) -> dict:
    type_site = _text(payload.get("type_site")) or "autre"
    organisation_id = payload.get("organisation_id")
    site_id = ensure_site(
        connection,
        _text(payload.get("nom")),
        None if organisation_id in (None, "") else int(organisation_id),
        type_site,
        _text(payload.get("adresse")),
    )
    if payload.get("localisation"):
        _execute(
            connection,
            "UPDATE referentiel.site SET localisation = %s WHERE id = %s AND btrim(localisation) = ''",
            (_text(payload.get("localisation")), site_id),
        )
    role = _text(payload.get("role")) or "exploitant"
    if organisation_id not in (None, ""):
        _link_site(connection, site_id, int(organisation_id), role)
    _event(connection, auteur, "Site enregistré.", site_id=site_id)
    _commit(connection)
    return site_sheet(connection, site_id)


def add_site_organisation(connection, site_id: int, payload: dict, auteur: str) -> dict:
    _link_site(connection, int(site_id), int(payload.get("organisation_id")), _text(payload.get("role")) or "exploitant")
    _event(connection, auteur, "Organisation associée au site.", site_id=int(site_id), organisation_id=int(payload.get("organisation_id")))
    _commit(connection)
    return site_sheet(connection, int(site_id))


def add_site_information(connection, site_id: int, payload: dict, auteur: str) -> dict:
    valeur = _text(payload.get("valeur"))
    code = _text(payload.get("code"))
    if not code or not valeur:
        raise FtpDocumentError("Information de site incomplète.")
    source = {
        "source_titre": _text(payload.get("source_titre")),
        "source_indice": _text(payload.get("source_indice")),
        "source_date": _date(payload.get("source_date")),
    }
    portee = _text(payload.get("portee")) or "documentaire"
    if portee not in {"documentaire", "verifiee"}:
        raise FtpDocumentError("Portée d'information inconnue.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.site_information
            (site_id, code, valeur, unite, portee, source_titre, source_indice, source_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (int(site_id), code, valeur, _text(payload.get("unite")), portee, source["source_titre"], source["source_indice"], source["source_date"]),
    )
    _event(connection, auteur, f"Information {code}.", site_id=int(site_id))
    _commit(connection)
    return site_sheet(connection, int(site_id))


def update_site(connection, site_id: int, payload: dict, auteur: str) -> dict:
    if _one(connection, "SELECT id FROM referentiel.site WHERE id = %s", (int(site_id),)) is None:
        raise FtpDocumentError("Site introuvable.")
    if "nom" in payload and not _text(payload.get("nom")):
        raise FtpDocumentError("Nom de site absent.")
    if "type_site" in payload and _text(payload.get("type_site")) not in SITE_TYPES:
        raise FtpDocumentError("Type de site inconnu.")
    assignments = []
    values = []
    for key in ("nom", "type_site", "adresse", "localisation"):
        if key in payload:
            assignments.append(f"{key} = %s")
            values.append(_text(payload.get(key)))
    if "actif" in payload:
        assignments.append("actif = %s")
        values.append(bool(payload.get("actif")))
    if assignments:
        values.append(int(site_id))
        try:
            _execute(connection, f"UPDATE referentiel.site SET {', '.join(assignments)} WHERE id = %s", tuple(values))
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise FtpDocumentError("Un site de cette organisation porte déjà ce nom.") from exc
            raise
    for code in ("telephone", "courriel"):
        if code in payload:
            _upsert_verified_information(connection, int(site_id), code, _text(payload.get(code)))
    _event(connection, auteur, "Identification du site mise à jour.", site_id=int(site_id))
    _commit(connection)
    return site_sheet(connection, int(site_id))


def _upsert_verified_information(connection, site_id: int, code: str, valeur: str) -> None:
    if not valeur:
        return
    found = _one(
        connection,
        """
        SELECT id FROM referentiel.site_information
        WHERE site_id = %s AND code = %s AND portee = 'verifiee'
        ORDER BY id DESC LIMIT 1
        """,
        (site_id, code),
    )
    if found is None:
        _execute(
            connection,
            """
            INSERT INTO referentiel.site_information (site_id, code, valeur, portee)
            VALUES (%s, %s, %s, 'verifiee')
            """,
            (site_id, code, valeur),
        )
        return
    _execute(
        connection,
        "UPDATE referentiel.site_information SET valeur = %s WHERE id = %s AND site_id = %s",
        (valeur, int(found), site_id),
    )


def update_site_information(connection, site_id: int, information_id: int, payload: dict, auteur: str) -> dict:
    found = _one(
        connection,
        "SELECT id FROM referentiel.site_information WHERE id = %s AND site_id = %s",
        (int(information_id), int(site_id)),
    )
    if found is None:
        raise FtpDocumentError("Caractéristique introuvable.")
    valeur = _text(payload.get("valeur"))
    if not valeur:
        raise FtpDocumentError("Valeur de caractéristique absente.")
    portee = _text(payload.get("portee")) or None
    if portee is not None and portee not in {"documentaire", "verifiee"}:
        raise FtpDocumentError("Portée d'information inconnue.")
    _execute(
        connection,
        """
        UPDATE referentiel.site_information
        SET valeur = %s, unite = %s, portee = COALESCE(%s, portee)
        WHERE id = %s AND site_id = %s
        """,
        (valeur, _text(payload.get("unite")), portee, int(information_id), int(site_id)),
    )
    _event(connection, auteur, "Caractéristique mise à jour.", site_id=int(site_id))
    _commit(connection)
    return site_sheet(connection, int(site_id))


def change_site_organisation(connection, site_id: int, payload: dict, auteur: str) -> dict:
    organisation_id = int(payload.get("organisation_id"))
    role = _text(payload.get("role")) or "exploitant"
    previous = _text(payload.get("ancien_role"))
    if previous and previous != role:
        _execute(
            connection,
            """
            DELETE FROM referentiel.site_organisation
            WHERE site_id = %s AND organisation_id = %s AND role = %s
            """,
            (int(site_id), organisation_id, previous),
        )
    _link_site(connection, int(site_id), organisation_id, role)
    if role == "exploitant":
        _execute(
            connection,
            "UPDATE referentiel.site SET organisation_id = %s WHERE id = %s",
            (organisation_id, int(site_id)),
        )
    _event(connection, auteur, "Rôle d'organisation modifié.", site_id=int(site_id), organisation_id=organisation_id)
    _commit(connection)
    return site_sheet(connection, int(site_id))


def remove_site_organisation(connection, site_id: int, payload: dict, auteur: str) -> dict:
    organisation_id = int(payload.get("organisation_id"))
    role = _text(payload.get("role"))
    _execute(
        connection,
        """
        DELETE FROM referentiel.site_organisation
        WHERE site_id = %s AND organisation_id = %s AND role = %s
        """,
        (int(site_id), organisation_id, role),
    )
    current = _one(connection, "SELECT organisation_id FROM referentiel.site WHERE id = %s", (int(site_id),))
    if current is not None and int(current) == organisation_id and role == "exploitant":
        replacement = _one(
            connection,
            """
            SELECT organisation_id FROM referentiel.site_organisation
            WHERE site_id = %s AND role = 'exploitant'
            ORDER BY organisation_id LIMIT 1
            """,
            (int(site_id),),
        )
        _execute(
            connection,
            "UPDATE referentiel.site SET organisation_id = %s WHERE id = %s",
            (replacement, int(site_id)),
        )
    _event(connection, auteur, "Organisation retirée du site.", site_id=int(site_id), organisation_id=organisation_id)
    _commit(connection)
    return site_sheet(connection, int(site_id))


def link_site_product(connection, site_id: int, payload: dict, auteur: str) -> dict:
    product_id = int(payload.get("produit_id"))
    if _one(connection, "SELECT id FROM referentiel.site WHERE id = %s", (int(site_id),)) is None:
        raise FtpDocumentError("Site introuvable.")
    if _one(connection, "SELECT id FROM referentiel.produit WHERE id = %s", (product_id,)) is None:
        raise FtpDocumentError("FTP introuvable.")
    _execute(
        connection,
        "INSERT INTO referentiel.produit_site (produit_id, site_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (product_id, int(site_id)),
    )
    _event(connection, auteur, "FTP associée au site.", site_id=int(site_id))
    _commit(connection)
    return site_sheet(connection, int(site_id))


def create_external_laboratory(connection, payload: dict, auteur: str) -> dict:
    nom = _text(payload.get("nom"))
    if not nom:
        raise FtpDocumentError("Nom de laboratoire absent.")
    found = _execute(
        connection,
        "SELECT id FROM referentiel.laboratoire_externe WHERE lower(nom) = lower(%s) LIMIT 1",
        (nom,),
    ).fetchone()
    if found is None:
        found_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.laboratoire_externe (nom, code, organisation_id)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            (nom, _text(payload.get("code")), payload.get("organisation_id")),
        ).fetchone()[0])
    else:
        found_id = int(found[0])
    _commit(connection)
    return {"id": found_id, "nom": nom, "interne": False, "auteur": _text(auteur)}


def create_catalogue(connection, payload: dict, auteur: str) -> dict:
    titre = _text(payload.get("titre"))
    if not titre:
        raise FtpDocumentError("Titre de catalogue absent.")
    statut = _text(payload.get("statut")) or "documentaire"
    if statut not in {"brouillon", "documentaire", "confirme", "archive"}:
        raise FtpDocumentError("Statut de catalogue inconnu.")
    catalogue_id = int(_execute(
        connection,
        """
        INSERT INTO referentiel.catalogue_production
            (titre, indice, date_edition, statut, organisation_id, disponible)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            titre,
            _text(payload.get("indice")),
            _date(payload.get("date_edition")),
            statut,
            payload.get("organisation_id"),
            bool(payload.get("disponible")),
        ),
    ).fetchone()[0])
    _execute(
        connection,
        """
        INSERT INTO referentiel.catalogue_edition (catalogue_id, indice, date_edition, detail)
        VALUES (%s, %s, %s, %s)
        """,
        (catalogue_id, _text(payload.get("indice")), _date(payload.get("date_edition")), "Création du catalogue."),
    )
    for site_id in payload.get("sites") or []:
        _execute(
            connection,
            "INSERT INTO referentiel.catalogue_site (catalogue_id, site_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (catalogue_id, int(site_id)),
        )
    _event(connection, auteur, "Catalogue enregistré.", catalogue_id=catalogue_id, organisation_id=payload.get("organisation_id"))
    _commit(connection)
    return catalogue_sheet(connection, catalogue_id)


def update_catalogue(connection, catalogue_id: int, payload: dict, auteur: str) -> dict:
    if _one(connection, "SELECT id FROM referentiel.catalogue_production WHERE id = %s", (int(catalogue_id),)) is None:
        raise FtpDocumentError("Catalogue introuvable.")
    if "titre" in payload and not _text(payload.get("titre")):
        raise FtpDocumentError("Titre de catalogue absent.")
    if "statut" in payload and _text(payload.get("statut")) not in {"brouillon", "documentaire", "confirme", "archive"}:
        raise FtpDocumentError("Statut de catalogue inconnu.")
    before = _execute(
        connection,
        "SELECT indice, date_edition FROM referentiel.catalogue_production WHERE id = %s",
        (int(catalogue_id),),
    ).fetchone()
    if "titre" in payload:
        _execute(connection, "UPDATE referentiel.catalogue_production SET titre = %s WHERE id = %s", (_text(payload.get("titre")), int(catalogue_id)))
    if "indice" in payload:
        _execute(connection, "UPDATE referentiel.catalogue_production SET indice = %s WHERE id = %s", (_text(payload.get("indice")), int(catalogue_id)))
    if "date_edition" in payload:
        _execute(connection, "UPDATE referentiel.catalogue_production SET date_edition = %s WHERE id = %s", (_date(payload.get("date_edition")), int(catalogue_id)))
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
            (int(catalogue_id), after[0] or "", after[1], "Édition enregistrée."),
        )
    if "statut" in payload:
        _execute(connection, "UPDATE referentiel.catalogue_production SET statut = %s WHERE id = %s", (_text(payload.get("statut")), int(catalogue_id)))
    if "disponible" in payload:
        _execute(connection, "UPDATE referentiel.catalogue_production SET disponible = %s WHERE id = %s", (bool(payload.get("disponible")), int(catalogue_id)))
    if "organisation_id" in payload:
        organisation_id = payload.get("organisation_id")
        _execute(
            connection,
            "UPDATE referentiel.catalogue_production SET organisation_id = %s WHERE id = %s",
            (None if organisation_id in (None, "") else int(organisation_id), int(catalogue_id)),
        )
    for site_id in payload.get("sites") or []:
        _execute(
            connection,
            "INSERT INTO referentiel.catalogue_site (catalogue_id, site_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (int(catalogue_id), int(site_id)),
        )
    _event(connection, auteur, "Catalogue mis à jour.", catalogue_id=int(catalogue_id))
    _commit(connection)
    return catalogue_sheet(connection, int(catalogue_id))


def add_reference(connection, catalogue_id: int, payload: dict, auteur: str) -> dict:
    code = _text(payload.get("code"))
    if not code:
        raise FtpDocumentError("Code de production absent.")
    site_id = payload.get("site_id")
    try:
        reference_id = int(_execute(
            connection,
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_europeenne, appellation_francaise,
                designation_commerciale, groupe, granularite, classe, liant, reference_normative,
                date_etude, niveau_etude, famille, categorie, taux_recyclage, complement, disponible
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false)
            RETURNING id
            """,
            (
                int(catalogue_id),
                None if site_id in (None, "") else int(site_id),
                code,
                _text(payload.get("appellation_europeenne")),
                _text(payload.get("appellation_francaise")),
                _text(payload.get("designation_commerciale")),
                _text(payload.get("groupe")),
                _text(payload.get("granularite")),
                _text(payload.get("classe")),
                _text(payload.get("liant")),
                _text(payload.get("reference_normative")),
                _date(payload.get("date_etude")),
                _text(payload.get("niveau_etude")),
                _text(payload.get("famille")),
                _text(payload.get("categorie")),
                _text(payload.get("taux_recyclage")),
                _text(payload.get("complement")),
            ),
        ).fetchone()[0])
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "23505" or "reference_production" in str(exc):
            raise FtpDocumentError("Ce code de production existe déjà pour ce site dans ce catalogue.") from exc
        raise
    _event(connection, auteur, f"Référence {code}.", catalogue_id=int(catalogue_id))
    _commit(connection)
    return {"id": reference_id, "code": code, "version_id": None, "disponible": False}


_REFERENCE_FIELDS = (
    "appellation_francaise",
    "appellation_europeenne",
    "designation_commerciale",
    "groupe",
    "granularite",
    "classe",
    "liant",
    "reference_normative",
    "niveau_etude",
    "famille",
    "categorie",
    "taux_recyclage",
    "complement",
)


def update_reference(connection, catalogue_id: int, reference_id: int, payload: dict, auteur: str) -> dict:
    found = _execute(
        connection,
        """
        SELECT id, code, version_id
        FROM referentiel.reference_production
        WHERE id = %s AND catalogue_id = %s
        """,
        (int(reference_id), int(catalogue_id)),
    ).fetchone()
    if found is None:
        raise FtpDocumentError("Référence de production introuvable.")
    if "code" in payload and not _text(payload.get("code")):
        raise FtpDocumentError("Code de production absent.")
    assignments = []
    values = []
    if "code" in payload:
        assignments.append("code = %s")
        values.append(_text(payload.get("code")))
    if "site_id" in payload:
        site_id = payload.get("site_id")
        assignments.append("site_id = %s")
        values.append(None if site_id in (None, "") else int(site_id))
    for key in _REFERENCE_FIELDS:
        if key in payload:
            assignments.append(f"{key} = %s")
            values.append(_text(payload.get(key)))
    if not assignments:
        raise FtpDocumentError("Aucune information de référence à enregistrer.")
    values.extend([int(reference_id), int(catalogue_id)])
    try:
        _execute(
            connection,
            f"""
            UPDATE referentiel.reference_production
            SET {", ".join(assignments)}
            WHERE id = %s AND catalogue_id = %s
            """,
            tuple(values),
        )
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "23505" or "reference_production" in str(exc):
            raise FtpDocumentError("Ce code de production existe déjà pour ce site dans ce catalogue.") from exc
        raise
    _event(connection, auteur, f"Référence {found[1]} mise à jour.", catalogue_id=int(catalogue_id))
    _commit(connection)
    return catalogue_sheet(connection, int(catalogue_id))


def delete_empty_catalogue(connection, catalogue_id: int, auteur: str) -> dict:
    row = _execute(
        connection,
        "SELECT id, titre FROM referentiel.catalogue_production WHERE id = %s",
        (int(catalogue_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Catalogue introuvable.")
    references = _one(
        connection,
        "SELECT count(*) FROM referentiel.reference_production WHERE catalogue_id = %s",
        (int(catalogue_id),),
    )
    documents = _one(
        connection,
        "SELECT count(*) FROM referentiel.document_lien WHERE catalogue_id = %s",
        (int(catalogue_id),),
    )
    if int(references or 0) or int(documents or 0):
        raise FtpDocumentError("Seul un catalogue sans référence et sans document peut être supprimé.")
    _execute(connection, "DELETE FROM referentiel.annuaire_evenement WHERE catalogue_id = %s", (int(catalogue_id),))
    _execute(connection, "DELETE FROM referentiel.catalogue_edition WHERE catalogue_id = %s", (int(catalogue_id),))
    _execute(connection, "DELETE FROM referentiel.catalogue_site WHERE catalogue_id = %s", (int(catalogue_id),))
    _execute(connection, "DELETE FROM referentiel.catalogue_production WHERE id = %s", (int(catalogue_id),))
    _commit(connection)
    return {"id": int(row[0]), "titre": row[1], "supprime": True, "auteur": _text(auteur)}


def attach_existing_ftp(connection, catalogue_id: int, reference_id: int, produit_id: int, auteur: str) -> dict:
    found = _execute(
        connection,
        """
        SELECT id, code, version_id
        FROM referentiel.reference_production
        WHERE id = %s AND catalogue_id = %s
        """,
        (int(reference_id), int(catalogue_id)),
    ).fetchone()
    if found is None:
        raise FtpDocumentError("Référence de production introuvable.")
    if found[2] is not None:
        raise FtpDocumentError("Cette référence a déjà une FTP. Elle n'est pas dupliquée.")
    version_id = _one(
        connection,
        """
        SELECT id FROM referentiel.version_technique
        WHERE produit_id = %s AND statut = 'publiee'
        ORDER BY numero DESC
        LIMIT 1
        """,
        (int(produit_id),),
    )
    if version_id is None:
        raise FtpDocumentError("Aucune FTP publiée ne correspond à ce produit. Aucune version n'a été créée.")
    before = _one(connection, "SELECT count(*) FROM referentiel.version_technique")
    _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET produit_id = %s, version_id = %s
        WHERE id = %s AND catalogue_id = %s AND version_id IS NULL
        """,
        (int(produit_id), int(version_id), int(reference_id), int(catalogue_id)),
    )
    after = _one(connection, "SELECT count(*) FROM referentiel.version_technique")
    if int(before or 0) != int(after or 0):
        raise FtpDocumentError("Le rattachement ne doit pas créer de version technique.")
    _event(connection, auteur, f"FTP existante rattachée à {found[1]}.", catalogue_id=int(catalogue_id))
    _commit(connection)
    return catalogue_sheet(connection, int(catalogue_id))


def detach_reference_ftp(connection, catalogue_id: int, reference_id: int, auteur: str) -> dict:
    """Retire l'association. Le code et les versions techniques restent en place."""
    found = _execute(
        connection,
        """
        SELECT id, code, produit_id, version_id
        FROM referentiel.reference_production
        WHERE id = %s AND catalogue_id = %s
        """,
        (int(reference_id), int(catalogue_id)),
    ).fetchone()
    if found is None:
        raise FtpDocumentError("Référence de production introuvable.")
    if found[2] is None and found[3] is None:
        raise FtpDocumentError("Cette référence n'a pas de FTP associée.")
    code = found[1]
    versions = _one(connection, "SELECT count(*) FROM referentiel.version_technique")
    _execute(
        connection,
        """
        UPDATE referentiel.reference_production
        SET produit_id = NULL, version_id = NULL
        WHERE id = %s AND catalogue_id = %s
        """,
        (int(reference_id), int(catalogue_id)),
    )
    kept = _execute(
        connection,
        "SELECT code, produit_id, version_id FROM referentiel.reference_production WHERE id = %s",
        (int(reference_id),),
    ).fetchone()
    after = _one(connection, "SELECT count(*) FROM referentiel.version_technique")
    if kept is None or kept[0] != code or kept[1] is not None or kept[2] is not None or int(after or 0) != int(versions or 0):
        raise FtpDocumentError("Le retrait n'a pas conservé le code de production.")
    _event(connection, auteur, f"Association FTP retirée de {code}. Le code de production n'a pas été modifié.", catalogue_id=int(catalogue_id))
    _commit(connection)
    return catalogue_sheet(connection, int(catalogue_id))


def link_document(connection, payload: dict, auteur: str) -> dict:
    revision_id = int(payload.get("revision_id"))
    nature = _text(payload.get("nature")) or "autre"
    if nature not in DOCUMENT_NATURES:
        raise FtpDocumentError("Nature documentaire inconnue.")
    stored = _execute(
        connection,
        """
        SELECT r.empreinte_sha256, r.stockage_chemin
        FROM referentiel.revision_documentaire r
        WHERE r.id = %s
        """,
        (revision_id,),
    ).fetchone()
    if stored is None:
        raise FtpDocumentError("Révision documentaire introuvable.")
    targets = {
        "organisation_id": payload.get("organisation_id"),
        "site_id": payload.get("site_id"),
        "catalogue_id": payload.get("catalogue_id"),
        "reference_id": payload.get("reference_id"),
    }
    if not any(value not in (None, "") for value in targets.values()):
        raise FtpDocumentError("Le document doit concerner une organisation, un site, un catalogue ou une référence.")
    _execute(
        connection,
        """
        INSERT INTO referentiel.document_lien
            (revision_id, organisation_id, site_id, catalogue_id, reference_id, nature)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
        """,
        (revision_id, targets["organisation_id"], targets["site_id"], targets["catalogue_id"], targets["reference_id"], nature),
    )
    _event(
        connection,
        auteur,
        "Document rattaché sans copie du fichier.",
        organisation_id=targets["organisation_id"],
        site_id=targets["site_id"],
        catalogue_id=targets["catalogue_id"],
    )
    _commit(connection)
    return {"revision_id": revision_id, "empreinte_sha256": stored[0], "stockage_chemin": stored[1], "nature": nature}


def list_revisions(connection, query: str = "") -> dict:
    needle = _text(query)
    clause = ""
    params: tuple = ()
    if needle:
        clause = "WHERE r.nom_original ILIKE %s OR d.titre ILIKE %s"
        params = (f"%{needle}%", f"%{needle}%")
    rows = _rows(
        connection,
        f"""
        SELECT r.id, r.nom_original, d.titre, d.usage
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        {clause}
        ORDER BY r.date_depot DESC, r.id DESC
        LIMIT 40
        """,
        params,
    )
    return {
        "revisions": [
            {"id": int(row[0]), "nom_original": row[1], "titre": row[2], "usage": row[3]}
            for row in rows
        ]
    }


def _product_organisations(connection, product_id: int, role: str) -> list[dict]:
    return [
        {
            "id": int(item[0]),
            "nom": item[1],
            "sigle": item[2] or "",
            "raison_sociale": item[3] or "",
            "libelle": organisation_label(item[1], item[2], item[3]),
        }
        for item in _rows(
            connection,
            """
            SELECT o.id, o.nom, o.sigle, o.raison_sociale
            FROM referentiel.produit_organisation lien
            JOIN referentiel.organisation o ON o.id = lien.organisation_id
            WHERE lien.produit_id = %s AND lien.role = %s
            ORDER BY o.nom
            """,
            (int(product_id), role),
        )
    ]


def _actor_choice(value, identities: list[dict], texts: list[str]) -> bool:
    token = _text(value)
    if not token:
        return True
    if token in {str(item.get("id")) for item in identities}:
        return True
    lowered = token.casefold()
    return any(lowered in _text(text).casefold() for text in texts)


def search_fiches(connection, filters: dict) -> dict:
    """Prépare le sélecteur. Une référence sans version publiée n'est pas utilisable."""
    needle = _text(filters.get("q")).lower()
    family = _text(filters.get("famille"))
    category = _text(filters.get("categorie"))
    results = []
    for row in _rows(
        connection,
        """
        SELECT p.id, p.nom, f.code, f.libelle, c.code, c.libelle, v.numero, v.id, p.numero_ftp
        FROM referentiel.produit p
        JOIN referentiel.categorie c ON c.id = p.categorie_id
        JOIN referentiel.famille f ON f.id = c.famille_id
        JOIN LATERAL (
            SELECT numero, id
            FROM referentiel.version_technique
            WHERE produit_id = p.id AND statut = 'publiee'
            ORDER BY numero DESC
            LIMIT 1
        ) v ON true
        ORDER BY p.numero_ftp, p.nom
        """,
    ):
        product_id = int(row[0])
        version_id = int(row[7])
        identifiant = ftp_identifiant(row[8], row[6])
        fabricants = _product_organisations(connection, product_id, "fabricant")
        fournisseurs = _product_organisations(connection, product_id, "fournisseur")
        sites = [
            {"id": int(item[0]), "nom": item[1], "libelle": item[1]}
            for item in _rows(connection, "SELECT s.id, s.nom FROM referentiel.produit_site lien JOIN referentiel.site s ON s.id = lien.site_id WHERE lien.produit_id = %s", (product_id,))
        ]
        site_orgs = _rows(
            connection,
            """
            SELECT o.nom, o.sigle, o.raison_sociale
            FROM referentiel.produit_site lien
            JOIN referentiel.site_organisation so ON so.site_id = lien.site_id
            JOIN referentiel.organisation o ON o.id = so.organisation_id
            WHERE lien.produit_id = %s
            """,
            (product_id,),
        )
        formulations = [item[0] for item in _rows(connection, "SELECT nom FROM referentiel.formulation WHERE produit_id = %s", (product_id,))]
        documents = [item[0] for item in _rows(connection, "SELECT r.nom_original FROM referentiel.revision_version lien JOIN referentiel.revision_documentaire r ON r.id = lien.revision_id WHERE lien.version_id = %s", (version_id,))]
        actor_text = [
            *(item["libelle"] for item in fabricants),
            *(item["sigle"] for item in fabricants),
            *(item["raison_sociale"] for item in fabricants),
            *(item["libelle"] for item in fournisseurs),
            *(item["sigle"] for item in fournisseurs),
            *(item["raison_sociale"] for item in fournisseurs),
            *(item["nom"] for item in sites),
            *(organisation_label(item[0], item[1], item[2]) for item in site_orgs),
            *(item[1] or "" for item in site_orgs),
            *(item[2] or "" for item in site_orgs),
        ]
        blob = " ".join([identifiant, row[1], row[2], row[3], row[4], row[5], *actor_text, *formulations, *documents]).lower()
        if family and row[2] != family:
            continue
        if category and row[4] != category:
            continue
        if needle and needle not in blob:
            continue
        if not _actor_choice(filters.get("fabricant"), fabricants, [item["libelle"] for item in fabricants] + [item["sigle"] for item in fabricants] + [item["raison_sociale"] for item in fabricants] + [item["nom"] for item in fabricants]):
            continue
        if not _actor_choice(filters.get("fournisseur"), fournisseurs, [item["libelle"] for item in fournisseurs] + [item["sigle"] for item in fournisseurs] + [item["raison_sociale"] for item in fournisseurs]):
            continue
        if not _actor_choice(filters.get("site"), sites, [item["nom"] for item in sites]):
            continue
        results.append({
            "kind": "version_publiee",
            "utilisable": True,
            "produit_id": product_id,
            "nom": row[1],
            "famille_code": row[2],
            "famille": row[3],
            "categorie_code": row[4],
            "categorie": row[5],
            "version": int(row[6]),
            "version_id": version_id,
            "numero_ftp": int(row[8]),
            "identifiant": identifiant,
            "fabricants": [item["libelle"] for item in fabricants],
            "fournisseurs": [item["libelle"] for item in fournisseurs],
            "sites": [item["nom"] for item in sites],
            "formulations": formulations,
            "documents": documents,
        })
    for row in _rows(
        connection,
        """
        SELECT r.id, r.code, r.appellation_francaise, r.designation_commerciale, r.disponible,
               r.version_id, r.produit_id, s.nom, c.titre, v.statut, s.id,
               p.numero_ftp, v.numero
        FROM referentiel.reference_production r
        JOIN referentiel.catalogue_production c ON c.id = r.catalogue_id
        LEFT JOIN referentiel.site s ON s.id = r.site_id
        LEFT JOIN referentiel.version_technique v ON v.id = r.version_id
        LEFT JOIN referentiel.produit p ON p.id = r.produit_id
        ORDER BY r.code
        """,
    ):
        published = row[9] == "publiee"
        identifiant = ftp_identifiant(row[11], row[12]) if row[9] == "publiee" else ""
        blob = " ".join([*(str(part or "") for part in row), identifiant]).lower()
        if needle and needle not in blob:
            continue
        site_filter = _text(filters.get("site"))
        site_name = str(row[7] or "")
        site_identity = "" if row[10] is None else str(int(row[10]))
        if site_filter and site_filter != site_identity and site_filter.casefold() not in site_name.casefold():
            continue
        if filters.get("code") and _text(filters.get("code")).lower() != str(row[1]).lower():
            continue
        results.append({
            "kind": "reference_catalogue",
            "utilisable": published,
            "reference_id": int(row[0]),
            "code": row[1],
            "appellation_francaise": row[2],
            "designation_commerciale": row[3],
            "disponible": bool(row[4]),
            "version_id": None if row[5] is None else int(row[5]),
            "produit_id": None if row[6] is None else int(row[6]),
            "site": row[7] or "",
            "catalogue": row[8],
            "identifiant": identifiant,
        })
    return {"resultats": results}


def ensure_complement(contenu: dict) -> dict:
    """Préremplit les informations déjà extraites sans inventer les manquantes."""
    if not isinstance(contenu, dict) or isinstance(contenu.get("identification_complementaire"), dict):
        return contenu
    actors = contenu.get("acteurs") or []

    def taken(roles: set[str]) -> list[dict]:
        found = []
        for actor in actors:
            if actor.get("role") not in roles:
                continue
            if actor.get("action") == "ecarter" or not _text(actor.get("nom")):
                continue
            found.append({
                "valeur": _text(actor.get("nom")),
                "entite_id": actor.get("organisation_id") or actor.get("site_id") or actor.get("laboratoire_id"),
                "provenance": "extraite",
                "auteur": _text(actor.get("auteur")),
                "date": _text(actor.get("date")),
                "source": "document",
                "role": actor.get("role"),
            })
        return found

    formulation = ""
    formulations = contenu.get("formulations") or []
    if formulations:
        formulation = _text(formulations[0].get("designation") or formulations[0].get("nom"))
    return {
        **contenu,
        "identification_complementaire": {
            "fabricants": taken({"fabricant"}),
            "fournisseurs": taken({"fournisseur"}),
            "sites": taken({"site"}),
            "laboratoires": taken(set(LAB_ROLES)),
            "code_production": None,
            "reference_catalogue": None,
            "designation_commerciale": None,
            "formulation": None if not formulation else {
                "valeur": formulation, "provenance": "extraite", "auteur": "", "date": "", "source": "document",
            },
            "complements": [],
        },
    }


def _entry_kept(entry: dict | None) -> bool:
    if not isinstance(entry, dict):
        return False
    provenance = _text(entry.get("provenance"))
    if provenance not in PROVENANCES:
        return False
    if provenance in {"inconnue", "non_applicable"}:
        return True
    if provenance == "manuelle" and "valeur" in entry:
        return True
    return bool(_text(entry.get("valeur")) or entry.get("entite_id") or entry.get("reference_id"))


def apply_complement(connection, product_id: int, version_id: int, revision_id: int, formulation_id: int | None, contenu: dict, auteur: str) -> None:
    """Enregistre les compléments fournis. Une donnée inconnue n'empêche pas la publication."""
    extra = (contenu or {}).get("identification_complementaire") or {}
    author = _text(auteur) or "verification"

    def remember(code: str, entry: dict, **links) -> None:
        _execute(
            connection,
            """
            INSERT INTO referentiel.information_complementaire (
                version_id, revision_id, code, valeur, provenance, auteur, source,
                organisation_id, site_id, reference_id, laboratoire_id, laboratoire_externe_id
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                int(version_id), None if revision_id is None else int(revision_id), code, _text(entry.get("valeur")),
                entry.get("provenance"), _text(entry.get("auteur")) or author, _text(entry.get("source")),
                links.get("organisation_id"), links.get("site_id"), links.get("reference_id"),
                links.get("laboratoire_id"), links.get("laboratoire_externe_id"),
            ),
        )

    for code, role in (("fabricants", "fabricant"), ("fournisseurs", "fournisseur")):
        for entry in extra.get(code) or []:
            if not _entry_kept(entry) or entry.get("provenance") == "extraite":
                continue
            remember(code[:-1], entry, organisation_id=entry.get("entite_id"))
            if entry.get("provenance") in {"inconnue", "non_applicable"} or not entry.get("entite_id"):
                continue
            _ensure_role(connection, int(entry["entite_id"]), role)
            _execute(
                connection,
                """
                INSERT INTO referentiel.produit_organisation (produit_id, organisation_id, role)
                VALUES (%s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (int(product_id), int(entry["entite_id"]), role),
            )
    for entry in extra.get("sites") or []:
        if not _entry_kept(entry) or entry.get("provenance") == "extraite":
            continue
        remember("site", entry, site_id=entry.get("entite_id"))
        if entry.get("provenance") in {"inconnue", "non_applicable"} or not entry.get("entite_id"):
            continue
        _execute(
            connection,
            "INSERT INTO referentiel.produit_site (produit_id, site_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (int(product_id), int(entry["entite_id"])),
        )
    for code in ("code_production", "designation_commerciale", "formulation"):
        entry = extra.get(code)
        if _entry_kept(entry) and entry.get("provenance") != "extraite":
            remember(code, entry)
    reference = extra.get("reference_catalogue")
    if _entry_kept(reference) and reference.get("provenance") != "extraite":
        reference_id = reference.get("reference_id") or reference.get("entite_id")
        remember("reference_catalogue", reference, reference_id=reference_id)
        if reference_id and reference.get("provenance") not in {"inconnue", "non_applicable"}:
            _execute(
                connection,
                """
                UPDATE referentiel.reference_production
                SET produit_id = COALESCE(produit_id, %s),
                    formulation_id = COALESCE(formulation_id, %s),
                    version_id = %s
                WHERE id = %s AND version_id IS NULL
                """,
                (int(product_id), formulation_id, int(version_id), int(reference_id)),
            )
    for entry in extra.get("laboratoires") or []:
        if not _entry_kept(entry) or entry.get("provenance") == "extraite":
            continue
        remember(
            "laboratoire",
            entry,
            laboratoire_id=entry.get("laboratoire_id"),
            laboratoire_externe_id=entry.get("laboratoire_externe_id"),
        )
        if entry.get("provenance") in {"inconnue", "non_applicable"}:
            continue
        if entry.get("laboratoire_id") or entry.get("laboratoire_externe_id"):
            _execute(
                connection,
                """
                INSERT INTO referentiel.version_laboratoire
                    (version_id, role, laboratoire_id, laboratoire_externe_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT ON CONSTRAINT version_laboratoire_identite_uq DO NOTHING
                """,
                (
                    int(version_id),
                    LAB_ROLES.get(entry.get("role"), "essais"),
                    entry.get("laboratoire_id"),
                    entry.get("laboratoire_externe_id"),
                ),
            )
    for entry in extra.get("complements") or []:
        if _entry_kept(entry):
            remember(_text(entry.get("code")) or "complement", entry)


def _date(value):
    text = _text(value)
    if not text:
        return None
    return date.fromisoformat(text[:10])
