"""Suivi de conformité. N'altère ni les formules, ni les essais déjà enregistrés.

Une consultation officielle reste distincte de l'édition appliquée au laboratoire
et de la validation technique d'une méthode.
"""
from __future__ import annotations

from app.core.domain_connection import DatabaseOperationalError
from app.repositories.norme_referentiel_repository import normalize_reference

TECHNICAL_STATES = (
    "reference_a_verifier",
    "edition_verifiee",
    "application_labo_a_valider",
    "methode_a_mettre_a_jour",
    "methode_validee",
    "documents_a_mettre_a_jour",
)

TECHNICAL_LABELS = {
    "reference_a_verifier": "Référence à vérifier",
    "edition_verifiee": "Édition vérifiée",
    "application_labo_a_valider": "Application laboratoire à valider",
    "methode_a_mettre_a_jour": "Méthode à mettre à jour",
    "methode_validee": "Méthode validée",
    "documents_a_mettre_a_jour": "Documents à mettre à jour",
}

OFFICIAL_LABELS = {
    "en_vigueur": "Édition publiée en vigueur",
    "remplacee": "Édition remplacée",
    "annulee": "Édition annulée",
    "non_verifiee": "Édition non vérifiée",
}

INTERVENTION_STATES = {
    "reference_a_verifier",
    "application_labo_a_valider",
    "methode_a_mettre_a_jour",
    "documents_a_mettre_a_jour",
}

VERIFIED_ON = "2026-10-20"

# Notices lues sur les pages publiques AFNOR ou Cerema. Le texte intégral,
# les tableaux et les formules n'ont pas été consultés.
OFFICIAL_CONSULTATIONS = (
    {
        "reference_texte": "NF P 11-300",
        "edition_label": "janvier 2025",
        "edition_year": "2025",
        "publication_date": "janvier 2025",
        "official_status": "en_vigueur",
        "replacement_reference": None,
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/nf-p11300/terrassements-classification-complementaire-des-materiaux-de-terrassement/fa204509/439424",
        "result": "Notice boutique : norme en vigueur, 34 pages. Norm'Info indique une publication le 24/01/2025.",
        "reserves": "Page de vente. Les tableaux de classification n'ont pas été lus. Cette confirmation ne valide pas l'application au laboratoire ni la méthode programmée.",
    },
    {
        "reference_texte": "NF P 11-300",
        "edition_label": "septembre 1992",
        "edition_year": "1992",
        "publication_date": "septembre 1992",
        "official_status": "annulee",
        "replacement_reference": "NF P 11-300 (janvier 2025)",
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/nf-p11300/execution-des-terrassements-classification-des-materiaux-utilisables-dans-l/fa024714/10537",
        "result": "Notice boutique : norme annulée, 21 pages.",
        "reserves": "La page française consultée indique « Norme Annulée » sans imprimer la phrase de remplacement. Le rapprochement avec l'édition de janvier 2025, en vigueur sur une autre notice AFNOR du même indice, est conservé comme réserve et non comme mise en application.",
    },
    {
        "reference_texte": "NF EN 16907-2",
        "edition_label": "décembre 2018",
        "edition_year": "2018",
        "publication_date": "décembre 2018",
        "official_status": "en_vigueur",
        "replacement_reference": None,
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/nf-en-169072/terrassement-partie-2-classification-des-materiaux/fa170383/83576",
        "result": "Notice boutique : norme en vigueur, 54 pages, parenté EN 16907-2:2018, indice de classement P11-303-2.",
        "reserves": "Norm'Info date la publication du 07/09/2019, la boutique de décembre 2018. Les articles 6 et 7 et leurs tableaux n'ont pas été lus. Ce n'est pas une substitution validée de NF P 11-300.",
    },
    {
        "reference_texte": "NF P 94-078",
        "edition_label": "mai 1997",
        "edition_year": "1997",
        "publication_date": "mai 1997",
        "official_status": "en_vigueur",
        "replacement_reference": None,
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/nf-p94078/sols-reconnaissance-et-essais-indice-cbr-apres-immersion-indice-cbr-immedia/fa042054/11055",
        "result": "Notice boutique : norme en vigueur. Le titre couvre l'indice CBR après immersion, l'indice CBR immédiat et l'IPI.",
        "reserves": "Le catalogue RaLab cite NF P 94-090-1 pour CBR et CBRI. Cette notice ne remplace pas cette citation et ne modifie pas le calcul.",
    },
    {
        "reference_texte": "NF P 94-049-1",
        "edition_label": "février 1996",
        "edition_year": "1996",
        "publication_date": "février 1996",
        "official_status": "en_vigueur",
        "replacement_reference": None,
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/nf-p940491/sols-reconnaissance-et-essais-determination-de-la-teneur-en-eau-ponderale-d/fa038187/11083",
        "result": "Notice boutique : norme en vigueur, teneur en eau au four à micro-ondes, 9 pages.",
        "reserves": "Le catalogue RaLab cite NF P 94-049, sans indice de partie. La partie 1 n'est pas rattachée automatiquement et aucune norme n'est créée.",
    },
    {
        "reference_texte": "XP P 94-090-1",
        "edition_label": "décembre 1997",
        "edition_year": "1997",
        "publication_date": "décembre 1997",
        "official_status": "annulee",
        "replacement_reference": None,
        "source_name": "AFNOR Editions",
        "source_url": "https://www.boutique.afnor.org/fr-fr/norme/xp-p940901/sols-reconnaissance-et-essais-essai-oedometrique-partie-1-essai-de-compress/fa047092/11054",
        "result": "Notice boutique : document annulé. Le titre est un essai œdométrique, pas un essai CBR.",
        "reserves": "Document distinct de la référence NF P 94-090-1 citée pour CBR et CBRI. L'absence de cette citation dans l'Excel ne prouve pas son annulation. Aucune norme n'est créée.",
    },
)


def gtr_analysis() -> dict:
    """Décrit le calcul programmé. Ne propose aucune formule tirée d'un résumé."""
    return {
        "formulas_changed": False,
        "programmed_referential": "Seuils programmés dans gtrEssai.js comme classification GTR 1992. Le libellé du calcul nouveau affiche « NF P 11-300:2022 / EN 16907-2 ».",
        "official_notice": "AFNOR : NF P 11-300 de septembre 1992 annulée ; NF P 11-300 de janvier 2025 en vigueur ; NF EN 16907-2 en vigueur. Le guide Cerema / IDRRIM, édition 2024, annonce la reprise de la classification européenne. Ses tableaux ne sont pas dans RaLab.",
        "parameters": [
            {"name": "Dmax", "unit": "mm", "programmed": "> 50 mm ouvre la famille C ; > 250 mm avec P80 ≤ 5 % et VBS ≤ 0,1 donne D3 ; entre 50 et 250 mm, les mêmes seuils donnent D2."},
            {"name": "P80", "unit": "%", "programmed": "> 35 % ouvre la famille A ; ≤ 5 % avec VBS ≤ 0,1 donne D1 lorsque Dmax ≤ 50 mm ; ≤ 12 % sépare B1/B2/B5 de B3/B4/B6."},
            {"name": "VBS", "unit": "", "programmed": "Famille A : ≤ 2,5 A1 ; ≤ 6 A2 ; ≤ 8 A3 ; au-delà A4. Famille B : ≤ 0,1 ; ≤ 0,2 ; au-delà."},
            {"name": "Ip", "unit": "", "programmed": "Utilisé pour la famille A seulement si la VBS manque : ≤ 12 A1 ; ≤ 25 A2 ; ≤ 40 A3 ; au-delà A4."},
            {"name": "État hydrique", "unit": "", "programmed": "Calculé pour A, B5, B6 et C2. Priorité à w − wOPN (seuils −3, −1, 1, 3). Sinon Ic = (wL − wn) / Ip (seuils 1,25 ; 1 ; 0,75 ; 0,5). États ts, s, m, h, th."},
            {"name": "ISO 14688-2", "unit": "", "programmed": "Calcul parallèle : fines à 35 %, droite A 0,73 × (wL − 20), wL 50, fractions à 15 %. Non rattaché à une édition NF."},
        ],
        "classes": ["A", "A1", "A2", "A3", "A4", "B", "B1", "B2", "B3", "B4", "B5", "B6", "C", "C1", "C2", "D1", "D2", "D3"],
        "conversion": [
            "A1→F1", "A2→F2", "A3→F3", "A4→F4",
            "B1→Sa1", "B2→Sa2", "B3→SaF1", "B4→SaF2", "B5→Sa3", "B6→SaF3",
            "C1→GrF1", "C2→GrF3", "D1→Sa0", "D2→Gr0", "D3→Ro",
        ],
        "conversion_status": "Table programmée depuis la classe 1992. L'état hydrique est recopié. Ce n'est pas une lecture des tableaux de NF EN 16907-2 ni de NF P 11-300:2025.",
        "missing": [
            "Tableaux de classification de NF P 11-300, janvier 2025 (notice de 34 pages, texte non consulté).",
            "Articles 6 et 7 de NF EN 16907-2 et leurs tableaux de nature, de sensibilité à l'eau et d'état.",
            "Fascicule 2 du guide Cerema / IDRRIM, édition 2024 : tableaux de classification, conditions de remblai, couche de forme et compactage.",
            "Règle officielle de correspondance entre les classes A/B/C/D et les symboles de l'édition 2025.",
            "Seuils à confirmer sur le texte : passant à 0,063 mm ou à 0,080 mm, limite de Dmax, VBS, Ip, coefficient d'uniformité, longueur maximale, CBR immergé.",
            "Règles d'état hydrique de l'édition 2025 et traitement des sols organiques, des roches et des matériaux anthropiques.",
        ],
        "feuille": "/modeles/id",
        "rapport": "/rapports/id/view",
        "consequences": "La feuille et le rapport continuent d'afficher la classe calculée avec les seuils programmés de 1992 et le code obtenu par la table de correspondance. Le libellé « 2022 » du calcul ne correspond pas à la date AFNOR de janvier 2025. Aucun ancien essai n'est recalculé.",
    }


def _find_norm_id(connection: sqlite3.Connection, reference: str) -> int | None:
    key = normalize_reference(reference)
    if not key:
        return None
    found = []
    for row in connection.execute("SELECT id, canonical_code FROM qualite_normes"):
        if normalize_reference(row["canonical_code"]) == key and int(row["id"]) not in found:
            found.append(int(row["id"]))
    for row in connection.execute("SELECT norme_id, reference FROM qualite_norme_aliases"):
        if normalize_reference(row["reference"]) == key and int(row["norme_id"]) not in found:
            found.append(int(row["norme_id"]))
    if len(found) == 1:
        return found[0]
    return None


def _edition_for_year(connection: sqlite3.Connection, norme_id: int | None, year: str) -> int | None:
    if norme_id is None or not year:
        return None
    rows = connection.execute(
        """
        SELECT id, issue_date, issue_date_raw, version_label
        FROM qualite_norme_editions
        WHERE norme_id = ?
        """,
        (norme_id,),
    ).fetchall()
    hits = []
    for row in rows:
        blob = " ".join(str(row[name] or "") for name in ("issue_date", "issue_date_raw", "version_label"))
        if year in blob:
            hits.append(int(row["id"]))
    if len(hits) == 1:
        return hits[0]
    return None


def sync_essai_applications(connection: sqlite3.Connection) -> dict:
    """Prépare une ligne par essai et référence. Ne valide aucune édition."""
    grouped: dict[tuple[str, str], dict] = {}
    for row in connection.execute(
        """
        SELECT essai_code, reference_texte, norme_id, note
        FROM qualite_norme_applications
        ORDER BY id
        """
    ):
        key = (row["essai_code"], row["reference_texte"] or "")
        item = grouped.setdefault(key, {"norme_ids": [], "note": None})
        if row["norme_id"] is not None and int(row["norme_id"]) not in item["norme_ids"]:
            item["norme_ids"].append(int(row["norme_id"]))
        if row["note"]:
            item["note"] = row["note"]
    prepared = 0
    for (essai_code, reference), item in grouped.items():
        norme_id = item["norme_ids"][0] if len(item["norme_ids"]) == 1 else None
        connection.execute(
            """
            INSERT INTO qualite_essai_applications
                (essai_code, norme_id, reference_texte, technical_state, note)
            VALUES (?, ?, ?, 'reference_a_verifier', ?)
            ON CONFLICT(essai_code, reference_texte) DO UPDATE SET
                norme_id = excluded.norme_id
            """,
            (essai_code, norme_id, reference, item["note"]),
        )
        prepared += 1
    connection.execute(
        """
        UPDATE qualite_essai_applications
        SET technical_state = 'methode_a_mettre_a_jour',
            note = ?,
            updated_at = datetime('now')
        WHERE essai_code = 'ID'
          AND reference_texte = 'NF P 11-300'
          AND technical_state = 'reference_a_verifier'
          AND edition_id IS NULL
          AND validated_by IS NULL
          AND (
                note IS NULL
                OR note LIKE 'Classification GTR 1992%'
                OR note LIKE 'Méthode programmée avec les seuils de 1992%'
          )
        """,
        (
            "Méthode programmée avec les seuils de 1992. "
            "L'édition 1992 est annulée et l'édition de janvier 2025 est en vigueur. "
            "Les tableaux nécessaires ne sont pas disponibles : les formules ne sont pas modifiées.",
        ),
    )
    return {"prepared": prepared}


def sync_official_consultations(connection: sqlite3.Connection) -> dict:
    """Enregistre les notices consultées. Ne change pas le cycle de vie des éditions."""
    stored = 0
    for item in OFFICIAL_CONSULTATIONS:
        norme_id = _find_norm_id(connection, item["reference_texte"])
        edition_id = _edition_for_year(connection, norme_id, item["edition_year"])
        connection.execute(
            """
            INSERT INTO qualite_norme_verifications (
                norme_id, edition_id, reference_texte, edition_label, publication_date,
                official_status, replacement_reference, source_name, source_url,
                verified_at, result, reserves
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reference_texte, edition_label, source_url) DO UPDATE SET
                norme_id = excluded.norme_id,
                edition_id = excluded.edition_id,
                publication_date = excluded.publication_date,
                official_status = excluded.official_status,
                replacement_reference = excluded.replacement_reference,
                source_name = excluded.source_name,
                verified_at = excluded.verified_at,
                result = excluded.result,
                reserves = excluded.reserves
            """,
            (
                norme_id,
                edition_id,
                item["reference_texte"],
                item["edition_label"],
                item["publication_date"],
                item["official_status"],
                item["replacement_reference"],
                item["source_name"],
                item["source_url"],
                VERIFIED_ON,
                item["result"],
                item["reserves"],
            ),
        )
        stored += 1
    return {"stored": stored}


def sync_laboratory_references(connection: sqlite3.Connection) -> dict:
    """Ne change plus l'édition de référence.

    Une vérification en vigueur signale une édition. Elle ne décide pas
    de la référence d'entreprise. Seul set_reference_edition le fait.
    """
    del connection
    return {"norms": 0, "updated": 0}


def _verification_dict(row: sqlite3.Row) -> dict:
    return {
        "uid": int(row["id"]),
        "norme_id": row["norme_id"],
        "edition_id": row["edition_id"],
        "reference_texte": row["reference_texte"],
        "edition_label": row["edition_label"] or "",
        "publication_date": row["publication_date"],
        "official_status": row["official_status"],
        "official_label": OFFICIAL_LABELS.get(row["official_status"], row["official_status"]),
        "replacement_reference": row["replacement_reference"],
        "source_name": row["source_name"],
        "source_url": row["source_url"],
        "source_link": row["source_link"] if "source_link" in row.keys() else None,
        "verified_by": row["verified_by"] if "verified_by" in row.keys() else None,
        "follow_up": row["follow_up"] if "follow_up" in row.keys() else None,
        "verified_at": row["verified_at"],
        "result": row["result"],
        "reserves": row["reserves"],
        "observations": row["reserves"],
    }


def verifications_for(connection: sqlite3.Connection, norme_id: int) -> list[dict]:
    try:
        rows = connection.execute(
            """
            SELECT * FROM qualite_norme_verifications
            WHERE norme_id = ?
            ORDER BY reference_texte, edition_label
            """,
            (norme_id,),
        ).fetchall()
    except DatabaseOperationalError:
        return []
    return [_verification_dict(row) for row in rows]


def _application_dict(row: sqlite3.Row) -> dict:
    state = row["technical_state"] or "reference_a_verifier"
    return {
        "uid": int(row["id"]),
        "essai_code": row["essai_code"],
        "norme_id": row["norme_id"],
        "reference_texte": row["reference_texte"] or "",
        "edition_id": row["edition_id"],
        "application_date": row["application_date"],
        "validated_by": row["validated_by"],
        "method_version": row["method_version"],
        "feuille_version": row["feuille_version"],
        "procedure_version": row["procedure_version"],
        "rapport_version": row["rapport_version"],
        "technical_state": state,
        "technical_label": TECHNICAL_LABELS.get(state, state),
        "note": row["note"],
    }


def essai_applications_for(connection: sqlite3.Connection, norme_id: int) -> list[dict]:
    try:
        rows = connection.execute(
            """
            SELECT * FROM qualite_essai_applications
            WHERE norme_id = ?
            ORDER BY essai_code, reference_texte
            """,
            (norme_id,),
        ).fetchall()
    except DatabaseOperationalError:
        return []
    return [_application_dict(row) for row in rows]


def technical_summary(connection: sqlite3.Connection, norme_id: int) -> dict:
    rows = essai_applications_for(connection, norme_id)
    states = []
    for row in rows:
        if row["technical_state"] not in states:
            states.append(row["technical_state"])
    return {
        "technical_states": states,
        "intervention": any(state in INTERVENTION_STATES for state in states),
    }


def update_essai_application(connection: sqlite3.Connection, application_id: int, data) -> dict | None:
    row = connection.execute(
        "SELECT * FROM qualite_essai_applications WHERE id = ?",
        (application_id,),
    ).fetchone()
    if row is None:
        return None
    provided = data.model_fields_set
    values = {key: row[key] for key in (
        "edition_id", "application_date", "validated_by", "method_version",
        "feuille_version", "procedure_version", "rapport_version", "technical_state", "note",
    )}
    for key in values:
        if key in provided:
            values[key] = getattr(data, key)
    state = values["technical_state"] or "reference_a_verifier"
    if state not in TECHNICAL_STATES:
        raise ValueError("État technique inconnu.")
    if values["edition_id"] is not None:
        edition = connection.execute(
            "SELECT id, norme_id FROM qualite_norme_editions WHERE id = ?",
            (int(values["edition_id"]),),
        ).fetchone()
        if edition is None or (row["norme_id"] is not None and int(edition["norme_id"]) != int(row["norme_id"])):
            raise ValueError("L'édition choisie n'appartient pas à la norme de cet essai.")
    if state == "methode_validee":
        missing = [
            label for label, value in (
                ("édition", values["edition_id"]),
                ("date d'application", values["application_date"]),
                ("responsable", values["validated_by"]),
                ("version de méthode", values["method_version"]),
            ) if not value
        ]
        if missing:
            raise ValueError("Méthode validée incomplète : " + ", ".join(missing) + ".")
    before = connection.execute(
        "SELECT lifecycle, lifecycle_verified FROM qualite_norme_editions WHERE norme_id = ?",
        (row["norme_id"],),
    ).fetchall() if row["norme_id"] is not None else []
    connection.execute(
        """
        UPDATE qualite_essai_applications
        SET edition_id = ?, application_date = ?, validated_by = ?, method_version = ?,
            feuille_version = ?, procedure_version = ?, rapport_version = ?,
            technical_state = ?, note = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (
            values["edition_id"], values["application_date"], values["validated_by"], values["method_version"],
            values["feuille_version"], values["procedure_version"], values["rapport_version"],
            state, values["note"], application_id,
        ),
    )
    if row["norme_id"] is not None:
        after = connection.execute(
            "SELECT lifecycle, lifecycle_verified FROM qualite_norme_editions WHERE norme_id = ?",
            (row["norme_id"],),
        ).fetchall()
        if [tuple(item) for item in before] != [tuple(item) for item in after]:
            raise ValueError("La mise à jour d'application ne peut pas modifier l'édition.")
    updated = connection.execute(
        "SELECT * FROM qualite_essai_applications WHERE id = ?",
        (application_id,),
    ).fetchone()
    return _application_dict(updated)


def _coverage_index(connection: sqlite3.Connection) -> dict[tuple[str, str], dict]:
    index: dict[tuple[str, str], dict] = {}
    for row in connection.execute("SELECT * FROM qualite_norme_applications"):
        key = (row["essai_code"], row["reference_texte"] or "")
        item = index.setdefault(key, {
            "essai_label": row["essai_label"] or "",
            "procedure_state": "non_identifiee",
            "procedure_ref": None,
            "feuille_location": None,
            "rapport_location": None,
        })
        if row["procedure_state"] == "identifiee":
            item["procedure_state"] = "identifiee"
            item["procedure_ref"] = row["procedure_ref"]
        if row["feuille_location"]:
            item["feuille_location"] = row["feuille_location"]
        if row["rapport_location"]:
            item["rapport_location"] = row["rapport_location"]
        if row["essai_label"]:
            item["essai_label"] = row["essai_label"]
    return index


def _action_for(row: sqlite3.Row, state: str) -> str:
    reference = row["reference_texte"] or ""
    if row["norme_id"] is None and reference == "NF P 94-090-1":
        return (
            "Référence citée absente du référentiel importé. Cela ne prouve pas son annulation. "
            "XP P 94-090-1 est un essai œdométrique annulé, distinct de cette citation. "
            "NF P 94-078, en vigueur, couvre le CBR et l'IPI : aucune substitution n'est appliquée."
        )
    if row["norme_id"] is None and reference == "NF P 94-049":
        return (
            "Référence citée absente du référentiel importé. Cela ne prouve pas son annulation. "
            "NF P 94-049-1, en vigueur, est une partie distincte et n'est pas rattachée automatiquement."
        )
    if row["norme_id"] is None and reference == "ISO 14688-2":
        return "Graphie sans indice NF. Aucun rattachement automatique à NF EN ISO 14688-2."
    if row["norme_id"] is None and reference:
        return "Référence citée absente du référentiel importé. Cela ne prouve ni son inexistence ni son annulation."
    if state == "methode_a_mettre_a_jour":
        return "Analyser les tableaux officiels avant toute modification de formule. Le calcul actuel reste celui qui est programmé."
    if state == "methode_validee":
        return "Méthode validée pour les nouveaux essais. Les essais déjà enregistrés ne sont pas recalculés."
    if state == "application_labo_a_valider":
        return "Choisir l'édition appliquée, la date et le responsable. Le calcul n'est pas modifié."
    if state == "documents_a_mettre_a_jour":
        return "Mettre à jour la feuille, la procédure ou le rapport après validation de la méthode."
    if state == "edition_verifiee":
        return "L'état officiel de l'édition est connu. L'application au laboratoire reste à valider."
    return "Confirmer l'édition applicable. Le statut déclaré du fichier ne suffit pas."


def methodology_documentary(connection: sqlite3.Connection, essai_code: str) -> dict:
    code = str(essai_code or "").strip().upper()
    board = conformity_board(connection)
    row = next((item for item in board.get("rows") or [] if str(item.get("essai_code") or "").strip().upper() == code), None)
    if row is None:
        return {
            "essai_code": code,
            "norme_reference": "",
            "norme_id": None,
            "edition_applicable": "",
            "procedure_reference": "",
            "procedure_identified": False,
            "missing": ["application méthodologique absente du référentiel"],
        }
    missing = []
    norme_reference = "" if row.get("reference_texte") in (None, "", "Référence non fixée") else str(row.get("reference_texte"))
    if not norme_reference or row.get("norme_id") is None:
        missing.append("référence normative applicable non confirmée")
    if str(row.get("edition_applicable") or "") in ("", "Non confirmée"):
        missing.append("édition applicable non confirmée")
    procedure = str(row.get("procedure") or "")
    procedure_identified = procedure.startswith("Identifiée")
    if not procedure_identified:
        missing.append("procédure non identifiée")
    return {
        "essai_code": code,
        "norme_reference": norme_reference,
        "norme_id": row.get("norme_id"),
        "edition_applicable": row.get("edition_applicable") or "",
        "procedure_reference": procedure if procedure_identified else "",
        "procedure_identified": procedure_identified,
        "procedure_state": procedure or "Procédure non identifiée",
        "missing": missing,
    }


def conformity_board(connection: sqlite3.Connection) -> dict:
    coverage = _coverage_index(connection)
    rows = []
    for row in connection.execute(
        "SELECT * FROM qualite_essai_applications ORDER BY essai_code, reference_texte, id"
    ):
        key = (row["essai_code"], row["reference_texte"] or "")
        cover = coverage.get(key, {})
        state = row["technical_state"] or "reference_a_verifier"
        edition_label = None
        if row["edition_id"] is not None:
            edition = connection.execute(
                "SELECT version_label, issue_date FROM qualite_norme_editions WHERE id = ?",
                (int(row["edition_id"]),),
            ).fetchone()
            if edition is not None:
                edition_label = edition["version_label"] or edition["issue_date"] or str(edition["id"])
        replacement = None
        if row["norme_id"] is not None:
            notice = connection.execute(
                """
                SELECT replacement_reference, official_status
                FROM qualite_norme_verifications
                WHERE norme_id = ? AND official_status IN ('annulee', 'remplacee')
                  AND replacement_reference IS NOT NULL
                ORDER BY id
                LIMIT 1
                """,
                (int(row["norme_id"]),),
            ).fetchone()
            if notice is not None:
                replacement = notice["replacement_reference"]
        procedure = "Identifiée" if cover.get("procedure_state") == "identifiee" else "Procédure non identifiée"
        rows.append({
            "essai_code": row["essai_code"],
            "essai_label": cover.get("essai_label") or row["essai_code"],
            "reference_texte": row["reference_texte"] or "Référence non fixée",
            "norme_id": row["norme_id"],
            "edition_applicable": edition_label or "Non confirmée",
            "remplacement_signale": replacement,
            "remplacement_applique": False,
            "methode": TECHNICAL_LABELS.get(state, state),
            "technical_state": state,
            "procedure": procedure if cover.get("procedure_ref") is None else f"Identifiée · {cover['procedure_ref']}",
            "feuille": cover.get("feuille_location") or "Feuille non identifiée",
            "rapport": cover.get("rapport_location") or "Rapport non identifié",
            "action": _action_for(row, state),
        })
    return {
        "rows": rows,
        "gtr": gtr_analysis(),
        "formulas_changed": False,
        "essais_modified": False,
    }
