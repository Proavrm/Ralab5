"""Lecture et écriture du référentiel normatif. Ne modifie pas qualite_standards."""
from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

from app.core.database import get_db_path
from app.core.domain_connection import DatabaseIntegrityError, DatabaseOperationalError
from app.models.norme_referentiel import (
    AliasCreateSchema,
    EditionUpdateSchema,
    EditionWriteSchema,
    NormeCreateSchema,
    NormeUpdateSchema,
)
from app.services.norme_referentiel_migration import apply_norme_referentiel_schema


class NormeReferentielError(ValueError):
    pass


def _connect():
    from app.core.database import connect_domain

    return connect_domain("core")


def normalize_reference(value: str | None) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _compact_sql(column: str) -> str:
    expression = f"UPPER(COALESCE({column}, ''))"
    for character in (" ", "-", "–", "—", ".", "/", "_"):
        expression = f"REPLACE({expression}, '{character}', '')"
    return expression


def _alias(row: sqlite3.Row) -> dict:
    return {
        "uid": int(row["id"]),
        "norme_id": int(row["norme_id"]),
        "reference": row["reference"],
        "origin": row["origin"],
        "created_at": row["created_at"] or "",
    }


def _edition(row: sqlite3.Row) -> dict:
    return {
        "uid": int(row["id"]),
        "norme_id": int(row["norme_id"]),
        "version_label": row["version_label"] or "",
        "issue_date": row["issue_date"],
        "lifecycle": row["lifecycle"],
        "supersedes_edition_id": row["supersedes_edition_id"],
        "notes": row["notes"],
        "objet": row["objet"] if "objet" in row.keys() else None,
        "designation": row["designation"] if "designation" in row.keys() else None,
        "category": row["category"] if "category" in row.keys() else None,
        "legacy_standard_id": row["legacy_standard_id"],
        "legacy_status": row["legacy_status"],
        "source_file": row["source_file"] if "source_file" in row.keys() else None,
        "source_sheet": row["source_sheet"] if "source_sheet" in row.keys() else None,
        "source_row": row["source_row"] if "source_row" in row.keys() else None,
        "documentary_class": row["documentary_class"] if "documentary_class" in row.keys() else None,
        "declared_lifecycle": row["declared_lifecycle"] if "declared_lifecycle" in row.keys() else None,
        "change_kind": row["change_kind"] if "change_kind" in row.keys() else None,
        "european_index": row["european_index"] if "european_index" in row.keys() else None,
        "french_index": row["french_index"] if "french_index" in row.keys() else None,
        "classification_code": row["classification_code"] if "classification_code" in row.keys() else None,
        "issue_date_raw": row["issue_date_raw"] if "issue_date_raw" in row.keys() else None,
        "cancellation_date_text": row["cancellation_date_text"] if "cancellation_date_text" in row.keys() else None,
        "replacement_date_text": row["replacement_date_text"] if "replacement_date_text" in row.keys() else None,
        "lifecycle_verified": row["lifecycle_verified"] if "lifecycle_verified" in row.keys() else None,
        "replacement_reference": row["replacement_reference"] if "replacement_reference" in row.keys() else None,
        "replacement_note": row["replacement_note"] if "replacement_note" in row.keys() else None,
        "review_project_date": row["review_project_date"] if "review_project_date" in row.keys() else None,
        "source_rows": row["source_rows"] if "source_rows" in row.keys() else None,
        "created_at": row["created_at"] or "",
        "updated_at": row["updated_at"] or "",
    }


_NORM_WRITABLE = {"canonical_code", "title", "issuer", "technical_family", "cobaz_listed"}
_EDITION_WRITABLE = {
    "version_label", "issue_date", "lifecycle", "supersedes_edition_id", "notes",
    "objet", "designation", "category",
    "european_index", "french_index", "classification_code", "documentary_class",
    "declared_lifecycle", "review_project_date", "cancellation_date_text",
    "replacement_date_text", "replacement_reference", "replacement_note",
}


def is_work_norm(editions: list[dict]) -> bool:
    if not editions:
        return True
    return any(item.get("declared_lifecycle") != "annulee" for item in editions)


def candidate_edition(editions: list[dict]) -> dict | None:
    declared = [item for item in editions if item.get("declared_lifecycle") == "publiee"]
    pool = declared or [item for item in editions if item.get("declared_lifecycle") != "annulee"]
    if not pool:
        return None
    dated = [item for item in pool if item.get("issue_date")]
    use = dated or pool
    return max(use, key=lambda item: (item.get("issue_date") or "", item["uid"]))


def _latest_edition(editions: list[dict]) -> dict | None:
    if not editions:
        return None
    dated = [item for item in editions if item.get("issue_date")]
    pool = dated or editions
    return max(pool, key=lambda item: (item.get("issue_date") or "", item["uid"]))


class NormeReferentielRepository:
    def ensure_ready(self) -> dict[str, int]:
        """Prépare le schéma. Une consultation ne passe pas par ici."""
        connection = _connect()
        try:
            stats = apply_norme_referentiel_schema(connection)
            connection.commit()
            return stats
        finally:
            connection.close()

    def _classify_references(self) -> None:
        """Classe les codes déjà enregistrés. Réservé aux créations et modifications."""
        connection = _connect()
        try:
            from app.services.norme_reference_links import refresh_reference_links
            refresh_reference_links(connection)
            connection.commit()
        finally:
            connection.close()

    def _editions_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        rows = connection.execute(
            """
            SELECT * FROM qualite_norme_editions
            WHERE norme_id = ?
            ORDER BY CASE WHEN issue_date IS NULL OR issue_date = '' THEN 1 ELSE 0 END,
                     issue_date DESC, id DESC
            """,
            (norme_id,),
        ).fetchall()
        return [_edition(row) for row in rows]

    def _aliases_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        rows = connection.execute(
            "SELECT * FROM qualite_norme_aliases WHERE norme_id = ? ORDER BY reference, id",
            (norme_id,),
        ).fetchall()
        return [_alias(row) for row in rows]

    def _compose(self, connection: sqlite3.Connection, row: sqlite3.Row, include_documents: bool = False) -> dict:
        norme_id = int(row["id"])
        editions = self._editions_for(connection, norme_id)
        reference_id = row["reference_edition_id"] if "reference_edition_id" in row.keys() else None
        confirmed = next((item for item in editions if reference_id and item["uid"] == int(reference_id)), None)
        latest = _latest_edition(editions)
        linked = self._familles_for(connection, norme_id)
        normative = [item for item in linked if item.get("normative", 1)]
        role = row["reference_role"] if "reference_role" in row.keys() and row["reference_role"] else "norme"
        parent_id = row["parent_norme_id"] if "parent_norme_id" in row.keys() else None
        reference_gap = False
        if confirmed:
            try:
                gaps = connection.execute(
                    "SELECT edition_id FROM qualite_essai_applications WHERE norme_id = ?",
                    (norme_id,),
                ).fetchall()
            except DatabaseOperationalError:
                gaps = []
            reference_gap = any(item["edition_id"] != confirmed["uid"] for item in gaps)
        essai_applications = self._essai_applications_for(connection, norme_id) if include_documents else []
        applications = self._applications_for(connection, norme_id) if include_documents else []
        official_status, official_source = self._official_status(connection, latest["uid"] if latest else None)
        if confirmed:
            for item in essai_applications:
                item["reference_gap"] = item.get("edition_id") != confirmed["uid"]
            gap_codes = {item["essai_code"] for item in essai_applications if item.get("reference_gap")}
            for item in applications:
                item["reference_gap"] = item.get("essai_code") in gap_codes
        return {
            "uid": norme_id,
            "canonical_code": row["canonical_code"],
            "title": row["title"],
            "issuer": row["issuer"],
            "technical_family": row["technical_family"],
            "cobaz_listed": bool(row["cobaz_listed"]) if "cobaz_listed" in row.keys() else False,
            "reference_edition_id": int(reference_id) if confirmed else None,
            "reference_confirmed": confirmed is not None,
            "reference_basis": row["reference_basis"] if "reference_basis" in row.keys() else None,
            "reference_source": row["reference_source"] if "reference_source" in row.keys() else None,
            "reference_role": role,
            "parent_reference": row["parent_reference"] if "parent_reference" in row.keys() else None,
            "parent_norme_id": int(parent_id) if parent_id else None,
            "reference_gap": reference_gap,
            "work_list": is_work_norm(editions),
            **self._documents_summary(connection, norme_id),
            **self._coverage_for(connection, norme_id),
            "familles": normative,
            "excel_class": ((latest.get("documentary_class") if latest else "") or "").strip(),
            "family_codes": [item["code"] for item in normative],
            "family_labels": [item["label"] for item in normative],
            "family_unmapped": [],
            "official_status": official_status,
            "official_status_source": official_source,
            "edition_alignment": self._edition_alignment(latest, confirmed),
            **self._suivi_summary(connection, norme_id, editions, int(reference_id) if confirmed else None),
            **self._technical_summary(connection, norme_id),
            "created_at": row["created_at"] or "",
            "updated_at": row["updated_at"] or "",
            "aliases": self._aliases_for(connection, norme_id),
            "editions": editions,
            "latest_edition": _latest_edition(editions),
            "documents": self._documents_for(connection, norme_id) if include_documents else [],
            "applications": applications,
            "essai_applications": essai_applications,
            "verifications": self._verifications_for(connection, norme_id) if include_documents else [],
            "suivi_journal": self._suivi_journal(connection, norme_id, editions) if include_documents else [],
            "revues": self._revues_for(connection, norme_id) if include_documents else [],
        }

    def _documents_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        try:
            rows = connection.execute(
                "SELECT * FROM qualite_norme_documents WHERE norme_id = ? ORDER BY id",
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            return []
        family_labels: dict[int, list[str]] = {}
        if rows:
            try:
                links = connection.execute(
                    """
                    SELECT l.document_id, f.label
                    FROM qualite_norme_document_familles l
                    JOIN qualite_norme_familles f ON f.code = l.famille_code
                    WHERE l.document_id IN ({})
                    ORDER BY f.sort_order, f.label
                    """.format(",".join("?" for _ in rows)),
                    [int(row["id"]) for row in rows],
                ).fetchall()
            except DatabaseOperationalError:
                links = []
            for link in links:
                family_labels.setdefault(int(link["document_id"]), []).append(link["label"])
        return [
            {
                "uid": int(row["id"]),
                "norme_id": int(row["norme_id"]),
                "edition_id": row["edition_id"],
                "label": row["label"] or "",
                "location": row["location"],
                "relative_path": row["relative_path"] if "relative_path" in row.keys() else row["location"],
                "file_name": row["file_name"] if "file_name" in row.keys() else None,
                "verification_status": (
                    row["verification_status"]
                    if "verification_status" in row.keys() and row["verification_status"]
                    else "reference_non_verifie"
                ),
                "document_kind": row["document_kind"] if "document_kind" in row.keys() else None,
                "origin": row["origin"] if "origin" in row.keys() else None,
                "reference_texte": row["reference_texte"] if "reference_texte" in row.keys() else None,
                "famille_labels": family_labels.get(int(row["id"]), []),
                "created_at": row["created_at"] or "",
                "updated_at": row["updated_at"] or "",
            }
            for row in rows
        ]

    def _verification_rows(self, connection: sqlite3.Connection, norme_id: int | None = None, edition_id: int | None = None):
        where = []
        params: list = []
        if norme_id is not None:
            where.append("norme_id = ?")
            params.append(norme_id)
        if edition_id is not None:
            where.append("edition_id = ?")
            params.append(edition_id)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        try:
            return connection.execute(
                f"""
                SELECT id, norme_id, edition_id, official_status, source_url, source_name,
                       edition_label, verified_at, verified_by, source_link, follow_up,
                       replacement_reference, reserves, created_at
                FROM qualite_norme_verifications
                {clause}
                ORDER BY id
                """,
                params,
            ).fetchall()
        except Exception:
            try:
                return connection.execute(
                    f"""
                    SELECT id, norme_id, edition_id, official_status, source_url, source_name,
                           edition_label, verified_at, replacement_reference, reserves, created_at
                    FROM qualite_norme_verifications
                    {clause}
                    ORDER BY id
                    """,
                    params,
                ).fetchall()
            except Exception:
                return []

    def _official_status(self, connection: sqlite3.Connection, edition_id: int | None) -> tuple[str, str]:
        if not edition_id:
            return "non_verifiee", "absent"
        rows = [
            row for row in self._verification_rows(connection, edition_id=edition_id)
            if (row["follow_up"] if "follow_up" in row.keys() else None) != "en_cours"
        ]
        manual = [row for row in rows if (row["source_url"] or "") == "manuel"]
        if manual:
            return manual[-1]["official_status"] or "non_verifiee", "manuel"
        statuses = {row["official_status"] for row in rows}
        for code in ("annulee", "remplacee", "en_vigueur"):
            if code in statuses:
                return code, "verification"
        if any((row["follow_up"] if "follow_up" in row.keys() else None) == "confirmee" for row in rows):
            return "non_verifiee", "verification"
        return "non_verifiee", "absent"

    def _suivi_summary(self, connection: sqlite3.Connection, norme_id: int, editions: list[dict], reference_id: int | None) -> dict:
        rows = self._verification_rows(connection, norme_id=norme_id)
        concluded = []
        opened = []
        for row in rows:
            follow = row["follow_up"] if "follow_up" in row.keys() else None
            if follow == "en_cours":
                opened.append(row)
                continue
            official = follow == "confirmee" or (
                (row["source_url"] or "") not in {"", "manuel"}
                and row["official_status"] in {"en_vigueur", "annulee", "remplacee"}
            )
            if official:
                concluded.append(row)
        last_confirmed = concluded[-1] if concluded else None
        last_open = opened[-1] if opened else None
        if last_confirmed and (last_open is None or int(last_confirmed["id"]) >= int(last_open["id"])):
            state = "verifiee"
        elif last_open is not None:
            state = "en_cours"
        else:
            state = "a_verifier"
        in_force = [row for row in concluded if row["official_status"] == "en_vigueur" and row["edition_id"]]
        proposed = in_force[-1] if in_force else None
        proposed_id = int(proposed["edition_id"]) if proposed else None
        latest = _latest_edition(editions)
        verified_id = int(last_confirmed["edition_id"]) if last_confirmed and last_confirmed["edition_id"] else None
        return {
            "suivi_state": state,
            "reference_decision_needed": proposed_id is not None and proposed_id != reference_id,
            "newer_edition_pending": bool(verified_id and latest and latest["uid"] != verified_id),
            "proposed_edition_id": proposed_id,
        }

    def _suivi_journal(self, connection: sqlite3.Connection, norme_id: int, editions: list[dict]) -> list[dict]:
        by_edition = {item["uid"]: item for item in editions}
        entries = []
        for row in self._verification_rows(connection, norme_id=norme_id):
            follow = row["follow_up"] if "follow_up" in row.keys() else None
            if follow == "en_cours":
                operation = "Vérification en cours"
            elif follow == "confirmee" or (row["source_url"] or "") not in {"", "manuel"}:
                operation = "Vérification"
            else:
                operation = "Saisie sur la fiche"
            link = row["source_link"] if "source_link" in row.keys() else None
            if not link and (row["source_url"] or "") not in {"", "manuel"} and not str(row["source_url"] or "").startswith("suivi:"):
                link = row["source_url"]
            edition = by_edition.get(int(row["edition_id"])) if row["edition_id"] else None
            entries.append({
                "uid": f"verification-{row['id']}",
                "date": row["verified_at"] or row["created_at"] or "",
                "operation": operation,
                "edition": (row["edition_label"] or "") or (edition.get("issue_date") if edition else "") or "",
                "official_status": None if follow == "en_cours" else row["official_status"],
                "actor": row["verified_by"] if "verified_by" in row.keys() else None,
                "source": row["source_name"],
                "source_link": link,
                "observations": row["reserves"],
                "previous_edition": "",
                "new_edition": "",
            })
        try:
            decisions = connection.execute(
                """
                SELECT id, decided_at, decided_by, observations, previous_label, new_label, created_at
                FROM qualite_norme_decisions
                WHERE norme_id = ?
                ORDER BY id
                """,
                (norme_id,),
            ).fetchall()
        except Exception:
            decisions = []
        for row in decisions:
            entries.append({
                "uid": f"decision-{row['id']}",
                "date": row["decided_at"] or row["created_at"] or "",
                "operation": "Décision de référence entreprise",
                "edition": row["new_label"] or "",
                "official_status": None,
                "actor": row["decided_by"],
                "source": "Décision de l'entreprise",
                "source_link": None,
                "observations": row["observations"],
                "previous_edition": row["previous_label"] or "Aucune",
                "new_edition": row["new_label"] or "",
            })
        entries.sort(key=lambda item: (item["date"] or "", item["uid"]), reverse=True)
        return entries

    def _edition_alignment(self, latest: dict | None, reference: dict | None) -> str:
        latest_id = latest["uid"] if latest else None
        reference_id = reference["uid"] if reference else None
        if latest_id and reference_id:
            return "differente" if latest_id != reference_id else "identique"
        if not latest_id and not reference_id:
            return "absente"
        if not reference_id:
            return "reference_absente"
        return "derniere_absente"

    def _documents_summary(self, connection: sqlite3.Connection, norme_id: int) -> dict:
        try:
            rows = connection.execute(
                """
                SELECT relative_path, location, verification_status, origin, file_name
                FROM qualite_norme_documents
                WHERE norme_id = ?
                ORDER BY relative_path, id
                """,
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            return {
                "document_state": "non_reference",
                "document_paths": [],
                "document_depot_names": [],
                "document_depot_available": False,
            }
        if not rows:
            return {
                "document_state": "non_reference",
                "document_paths": [],
                "document_depot_names": [],
                "document_depot_available": False,
            }
        depot_names: list[str] = []
        historical_paths: list[str] = []
        historical_states: set[str] = set()
        for row in rows:
            status = row["verification_status"] or "reference_non_verifie"
            if (row["origin"] or "") == "depot" and (row["file_name"] or "").strip():
                name = row["file_name"].strip()
                if name not in depot_names:
                    depot_names.append(name)
                continue
            path = (row["relative_path"] or row["location"] or "").strip()
            if path and path not in historical_paths:
                historical_paths.append(path)
            historical_states.add(status)
        if historical_states:
            if "adresse_incorrecte" in historical_states:
                state = "adresse_incorrecte"
            elif "reference_non_verifie" in historical_states:
                state = "reference_non_verifie"
            elif "verifie" in historical_states:
                state = "verifie"
            elif historical_states == {"indisponible"}:
                state = "indisponible"
            else:
                state = "reference_non_verifie"
        elif depot_names:
            state = "depot_disponible"
        else:
            state = "non_reference"
        return {
            "document_state": state,
            "document_paths": depot_names + historical_paths,
            "document_depot_names": depot_names,
            "document_depot_available": bool(depot_names),
        }

    def _coverage_for(self, connection: sqlite3.Connection, norme_id: int) -> dict:
        try:
            rows = connection.execute(
                """
                SELECT procedure_state, feuille_state, essai_code, feuille_ref
                FROM qualite_norme_applications
                WHERE norme_id = ?
                """,
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            rows = []
        if not rows:
            return {"procedure_state": "sans_essai", "feuille_state": "sans_essai", "essai_count": 0, "feuilles": []}
        procedures = {row["procedure_state"] for row in rows}
        feuille_states = {row["feuille_state"] for row in rows}
        seen = set()
        feuilles = []
        for row in sorted(rows, key=lambda item: item["essai_code"] or ""):
            if row["feuille_state"] != "identifiee" or not row["essai_code"] or row["essai_code"] in seen:
                continue
            seen.add(row["essai_code"])
            name = (row["feuille_ref"] or "").strip()
            feuilles.append(f"{row['essai_code']} — {name}" if name else row["essai_code"])
        return {
            "procedure_state": "identifiee" if "identifiee" in procedures else "non_identifiee",
            "feuille_state": "identifiee" if "identifiee" in feuille_states else "non_identifiee",
            "essai_count": len({row["essai_code"] for row in rows}),
            "feuilles": feuilles,
        }

    def _technical_summary(self, connection: sqlite3.Connection, norme_id: int) -> dict:
        from app.services.norme_conformite import technical_summary
        return technical_summary(connection, norme_id)

    def _essai_applications_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        from app.services.norme_conformite import essai_applications_for
        return essai_applications_for(connection, norme_id)

    def _verifications_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        from app.services.norme_conformite import verifications_for
        return verifications_for(connection, norme_id)

    def _applications_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        from app.services.norme_application_catalog import grouped_applications
        try:
            rows = connection.execute(
                """
                SELECT essai_code, essai_label, domain, source, reference_texte, location,
                       conformity, procedure_state, procedure_ref, feuille_state, feuille_ref,
                       feuille_kind, feuille_location, rapport_location, note
                FROM qualite_norme_applications
                WHERE norme_id = ?
                ORDER BY essai_code, source
                """,
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            return []
        states = {
            (item["essai_code"], item["reference_texte"]): item["technical_state"]
            for item in self._essai_applications_for(connection, norme_id)
        }
        payload = []
        for row in rows:
            item = dict(row)
            item["technical_state"] = states.get((item["essai_code"], item["reference_texte"] or ""), "reference_a_verifier")
            payload.append(item)
        return grouped_applications(payload)

    def apply_inventory_families(self, proposals: list[dict]) -> dict:
        """Enregistre uniquement les familles issues d'une correspondance certaine."""
        self.ensure_ready()
        connection = _connect()
        inserted = 0
        try:
            known = {
                row["code"]
                for row in connection.execute("SELECT code FROM qualite_norme_familles WHERE normative = 1")
            }
            for proposal in proposals:
                norme_id = int(proposal["norme_id"])
                if connection.execute("SELECT 1 FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone() is None:
                    continue
                for code in proposal.get("codes") or []:
                    if code not in known:
                        continue
                    cursor = connection.execute(
                        """
                        INSERT OR IGNORE INTO qualite_norme_famille_liens (norme_id, famille_code, origin)
                        VALUES (?, ?, 'inventaire')
                        """,
                        (norme_id, code),
                    )
                    inserted += cursor.rowcount
            connection.commit()
            linked = connection.execute("SELECT COUNT(DISTINCT norme_id) FROM qualite_norme_famille_liens").fetchone()[0]
        finally:
            connection.close()
        return {"inserted": inserted, "norms_linked": linked, "documents_enregistres": 0}

    def apply_inventory_documents(self, items: list[dict]) -> dict:
        """Enregistre les chemins certains. N'ouvre aucun PDF et ne vérifie aucune édition."""
        self.ensure_ready()
        connection = _connect()
        inserted = 0
        skipped = 0
        refused = 0
        try:
            for item in items:
                relative = str(item.get("relative_path") or "").strip()
                norme_id = item.get("norme_id")
                if (
                    item.get("reason") != "code_univoque"
                    or item.get("document_kind") == "extrait"
                    or not norme_id
                    or not relative
                    or "~" in relative
                ):
                    refused += 1
                    continue
                if connection.execute("SELECT 1 FROM qualite_normes WHERE id = ?", (int(norme_id),)).fetchone() is None:
                    refused += 1
                    continue
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO qualite_norme_documents (
                        norme_id, edition_id, label, location, relative_path, file_name,
                        verification_status, document_kind, origin, reference_texte
                    ) VALUES (?, NULL, ?, ?, ?, ?, 'reference_non_verifie', ?, 'inventaire', ?)
                    """,
                    (
                        int(norme_id),
                        item.get("file_name") or relative,
                        relative,
                        relative,
                        item.get("file_name"),
                        item.get("document_kind") or "principale",
                        item.get("reference_lue") or item.get("canonical_code"),
                    ),
                )
                if cursor.rowcount:
                    document_id = int(cursor.lastrowid)
                    inserted += 1
                else:
                    existing = connection.execute(
                        "SELECT id FROM qualite_norme_documents WHERE relative_path = ?",
                        (relative,),
                    ).fetchone()
                    document_id = int(existing["id"]) if existing else None
                    skipped += 1
                known = {row["code"] for row in connection.execute("SELECT code FROM qualite_norme_familles")}
                for code in (item.get("famille_code"), item.get("sous_famille_code")):
                    if document_id and code in known:
                        connection.execute(
                            """
                            INSERT OR IGNORE INTO qualite_norme_document_familles (document_id, famille_code)
                            VALUES (?, ?)
                            """,
                            (document_id, code),
                        )
            connection.commit()
        finally:
            connection.close()
        return {
            "inserted": inserted,
            "skipped": skipped,
            "refused": refused,
            "verification_status": "reference_non_verifie",
            "edition_linked": 0,
        }

    def conformity(self) -> dict:
        from app.services.norme_conformite import conformity_board
        connection = _connect()
        try:
            return conformity_board(connection)
        finally:
            connection.close()

    def update_essai_application(self, application_id: int, data) -> dict | None:
        from app.services.norme_conformite import update_essai_application
        self.ensure_ready()
        connection = _connect()
        try:
            try:
                updated = update_essai_application(connection, application_id, data)
            except ValueError as exc:
                connection.rollback()
                raise NormeReferentielError(str(exc)) from exc
            if updated is None:
                return None
            connection.commit()
            return updated
        finally:
            connection.close()

    def _familles_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        try:
            rows = connection.execute(
                """
                SELECT f.code, f.label, f.parent_code, f.sort_order, f.normative
                FROM qualite_norme_famille_liens l
                JOIN qualite_norme_familles f ON f.code = l.famille_code
                WHERE l.norme_id = ?
                ORDER BY f.sort_order, f.label
                """,
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            return []
        return [
            {
                "code": row["code"],
                "label": row["label"],
                "parent_code": row["parent_code"],
                "sort_order": int(row["sort_order"] or 0),
                "normative": bool(row["normative"]) if "normative" in row.keys() else True,
            }
            for row in rows
        ]

    def _revues_for(self, connection: sqlite3.Connection, norme_id: int) -> list[dict]:
        try:
            rows = connection.execute(
                """
                SELECT * FROM qualite_norme_revues
                WHERE norme_id = ?
                ORDER BY source_sheet, source_row, id
                """,
                (norme_id,),
            ).fetchall()
        except DatabaseOperationalError:
            return []
        return [
            {
                "uid": int(row["id"]),
                "norme_id": row["norme_id"],
                "canonical_code": row["canonical_code"],
                "kind": row["kind"],
                "source_file": row["source_file"],
                "source_sheet": row["source_sheet"],
                "source_row": row["source_row"],
                "detail": row["detail"],
                "created_at": row["created_at"] or "",
            }
            for row in rows
        ]

    def list(self, search: str | None = None, family: str | None = None, attention: bool = False) -> list[dict]:
        connection = _connect()
        try:
            sql = """
                SELECT DISTINCT n.*
                FROM qualite_normes n
                LEFT JOIN qualite_norme_aliases a ON a.norme_id = n.id
                WHERE 1 = 1
            """
            params: list = []
            if search:
                sql += f"""
                    AND (
                        n.canonical_code LIKE ?
                        OR n.title LIKE ?
                        OR COALESCE(n.issuer, '') LIKE ?
                        OR COALESCE(a.reference, '') LIKE ?
                        OR {_compact_sql('n.canonical_code')} LIKE ?
                        OR {_compact_sql('a.reference')} LIKE ?
                        OR EXISTS (
                            SELECT 1 FROM qualite_norme_editions e
                            WHERE e.norme_id = n.id
                              AND (
                                  COALESCE(e.notes, '') LIKE ?
                                  OR {_compact_sql('e.european_index')} LIKE ?
                                  OR {_compact_sql('e.french_index')} LIKE ?
                                  OR {_compact_sql('e.classification_code')} LIKE ?
                              )
                        )
                    )
                """
                token = f"%{search.strip()}%"
                compact = f"%{normalize_reference(search)}%"
                params.extend([token, token, token, token, compact, compact, token, compact, compact, compact])
            if family:
                sql += " AND n.technical_family = ?"
                params.append(family)
            if attention:
                sql += """
                    AND (
                        EXISTS (
                            SELECT 1 FROM qualite_norme_editions e
                            WHERE e.norme_id = n.id AND e.lifecycle = 'a_confirmer'
                        )
                        OR NOT EXISTS (
                            SELECT 1 FROM qualite_norme_editions e WHERE e.norme_id = n.id
                        )
                    )
                """
            sql += " ORDER BY n.canonical_code, n.id"
            rows = connection.execute(sql, params).fetchall()
            return [self._compose(connection, row) for row in rows]
        finally:
            connection.close()

    def get(self, uid: int) -> dict | None:
        connection = _connect()
        try:
            row = connection.execute("SELECT * FROM qualite_normes WHERE id = ?", (uid,)).fetchone()
            if row is None:
                return None
            return self._compose(connection, row, include_documents=True)
        finally:
            connection.close()

    def create(self, data: NormeCreateSchema) -> dict:
        self.ensure_ready()
        connection = _connect()
        try:
            cur = connection.execute(
                """
                INSERT INTO qualite_normes (canonical_code, title, issuer, technical_family, cobaz_listed)
                VALUES (?, ?, ?, ?, ?)
                """,
                (data.canonical_code, data.title, data.issuer, data.technical_family, 1 if data.cobaz_listed else 0),
            )
            connection.commit()
            uid = int(cur.lastrowid)
        finally:
            connection.close()
        self._classify_references()
        return self.get(uid)

    def update(self, uid: int, data: NormeUpdateSchema) -> dict | None:
        self.ensure_ready()
        fields = data.model_dump(exclude_unset=True)
        connection = _connect()
        try:
            row = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (uid,)).fetchone()
            if row is None:
                return None
            fields = {key: value for key, value in fields.items() if key in _NORM_WRITABLE}
            if "cobaz_listed" in fields:
                fields["cobaz_listed"] = 1 if fields["cobaz_listed"] else 0
            if fields:
                fields["updated_at"] = datetime.now().isoformat(timespec="seconds")
                sets = ", ".join(f"{key} = ?" for key in fields)
                connection.execute(
                    f"UPDATE qualite_normes SET {sets} WHERE id = ?",
                    list(fields.values()) + [uid],
                )
                connection.commit()
        finally:
            connection.close()
        self._classify_references()
        return self.get(uid)

    def list_familles(self) -> list[dict]:
        connection = _connect()
        try:
            rows = connection.execute(
                """
                SELECT code, label, parent_code, sort_order
                FROM qualite_norme_familles
                WHERE normative = 1
                ORDER BY sort_order, label
                """
            ).fetchall()
            return [
                {
                    "code": row["code"],
                    "label": row["label"],
                    "parent_code": row["parent_code"],
                    "sort_order": int(row["sort_order"] or 0),
                }
                for row in rows
            ]
        finally:
            connection.close()

    def create_famille(self, label: str, parent_code: str | None = None) -> dict:
        self.ensure_ready()
        import re
        import unicodedata

        folded = unicodedata.normalize("NFD", label.strip())
        ascii_label = "".join(ch for ch in folded if unicodedata.category(ch) != "Mn")
        base = re.sub(r"[^a-z0-9]+", "-", ascii_label.casefold()).strip("-") or "famille"
        connection = _connect()
        try:
            if parent_code:
                parent = connection.execute(
                    "SELECT code FROM qualite_norme_familles WHERE code = ?",
                    (parent_code,),
                ).fetchone()
                if parent is None:
                    raise NormeReferentielError("Famille parente inconnue.")
            code = base
            suffix = 2
            while connection.execute("SELECT 1 FROM qualite_norme_familles WHERE code = ?", (code,)).fetchone():
                code = f"{base}-{suffix}"
                suffix += 1
            order = connection.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM qualite_norme_familles").fetchone()[0]
            connection.execute(
                "INSERT INTO qualite_norme_familles (code, label, parent_code, sort_order) VALUES (?, ?, ?, ?)",
                (code, label.strip(), parent_code, int(order)),
            )
            connection.commit()
            return {"code": code, "label": label.strip(), "parent_code": parent_code, "sort_order": int(order)}
        finally:
            connection.close()

    def set_familles(self, norme_id: int, codes: list[str]) -> dict | None:
        self.ensure_ready()
        connection = _connect()
        try:
            norme = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone()
            if norme is None:
                return None
            rows = connection.execute("SELECT code, normative FROM qualite_norme_familles").fetchall()
            known = {row["code"] for row in rows}
            normative = {row["code"] for row in rows if row["normative"]}
            unknown = [code for code in codes if code not in known]
            if unknown:
                raise NormeReferentielError("Famille documentaire inconnue.")
            if any(code not in normative for code in codes):
                raise NormeReferentielError("Cette désignation n'est pas une famille normative.")
            connection.execute("DELETE FROM qualite_norme_famille_liens WHERE norme_id = ?", (norme_id,))
            for code in dict.fromkeys(codes):
                connection.execute(
                    "INSERT INTO qualite_norme_famille_liens (norme_id, famille_code, origin) VALUES (?, ?, 'manuel')",
                    (norme_id, code),
                )
            connection.commit()
        finally:
            connection.close()
        return self.get(norme_id)

    def _edition_caption(self, edition: sqlite3.Row | dict | None) -> str:
        if edition is None:
            return ""
        issue = edition["issue_date"] if edition["issue_date"] else ""
        label = edition["version_label"] if "version_label" in edition.keys() else ""
        return issue or label or ""

    def record_verification(self, norme_id: int, data) -> dict | None:
        """Ajoute une vérification. N'écrit rien tant que cette méthode n'est pas appelée."""
        self.ensure_ready()
        follow = (data.follow_up or "").strip()
        if follow not in {"en_cours", "confirmee"}:
            raise NormeReferentielError("Le suivi doit être commencé ou confirmé.")
        actor = (data.verified_by or "").strip()
        if not actor:
            raise NormeReferentielError("Le responsable de la vérification est obligatoire.")
        status = data.official_status or "non_verifiee"
        if status not in {"en_vigueur", "annulee", "remplacee", "non_verifiee"}:
            raise NormeReferentielError("Statut officiel inconnu.")
        replacement = (data.replacement_reference or "").strip()
        if follow == "confirmee":
            if data.edition_id is None:
                raise NormeReferentielError("L'édition vérifiée est obligatoire.")
            if not (data.source_name or "").strip():
                raise NormeReferentielError("La source de vérification est obligatoire.")
            if not (data.verified_at or "").strip():
                raise NormeReferentielError("La date de vérification est obligatoire.")
            if status == "remplacee" and not replacement:
                raise NormeReferentielError("Une norme remplacée exige la référence de remplacement constatée.")
            if status != "remplacee":
                replacement = ""
        else:
            status = "non_verifiee"
            replacement = ""
        connection = _connect()
        try:
            norm = connection.execute(
                "SELECT id, canonical_code, reference_edition_id FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norm is None:
                return None
            edition = None
            if data.edition_id is not None:
                edition = self._edition_on_norme(connection, norme_id, int(data.edition_id))
                if edition is None:
                    raise NormeReferentielError("L'édition vérifiée doit appartenir à cette norme.")
            before_reference = norm["reference_edition_id"]
            connection.execute(
                """
                INSERT INTO qualite_norme_verifications (
                    norme_id, edition_id, reference_texte, edition_label, publication_date,
                    official_status, replacement_reference, source_name, source_url, source_link,
                    verified_at, verified_by, follow_up, result, reserves
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    norme_id,
                    None if edition is None else int(edition["id"]),
                    norm["canonical_code"],
                    self._edition_caption(edition),
                    None if edition is None else edition["issue_date"],
                    status,
                    replacement or None,
                    (data.source_name or "").strip() or None,
                    f"suivi:{secrets.token_hex(8)}",
                    (data.source_url or "").strip() or None,
                    (data.verified_at or "").strip() or None,
                    actor,
                    follow,
                    "Vérification commencée" if follow == "en_cours" else "Vérification enregistrée par le responsable",
                    (data.observations or "").strip() or None,
                ),
            )
            after = connection.execute(
                "SELECT reference_edition_id FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if after["reference_edition_id"] != before_reference:
                raise NormeReferentielError("Une vérification ne modifie pas la référence entreprise.")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(norme_id)

    def decide_reference_edition(self, norme_id: int, edition_id: int, decided_by: str, observations: str | None, decided_at: str | None) -> dict | None:
        """Enregistre une décision explicite. Les décisions précédentes restent en historique."""
        self.ensure_ready()
        actor = (decided_by or "").strip()
        if not actor:
            raise NormeReferentielError("Le responsable de la décision est obligatoire.")
        when = (decided_at or "").strip() or datetime.now().date().isoformat()
        connection = _connect()
        try:
            norm = connection.execute(
                "SELECT id, reference_edition_id FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norm is None:
                return None
            edition = self._edition_on_norme(connection, norme_id, int(edition_id))
            if edition is None:
                raise NormeReferentielError("L'édition de référence doit appartenir à cette norme.")
            previous_id = norm["reference_edition_id"]
            if previous_id is not None and int(previous_id) == int(edition["id"]):
                raise NormeReferentielError("Cette édition est déjà la référence entreprise.")
            previous = None
            if previous_id is not None:
                previous = connection.execute(
                    "SELECT issue_date, version_label FROM qualite_norme_editions WHERE id = ?",
                    (int(previous_id),),
                ).fetchone()
            connection.execute(
                """
                INSERT INTO qualite_norme_decisions (
                    norme_id, previous_edition_id, previous_label, new_edition_id, new_label,
                    decided_at, decided_by, observations
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    norme_id,
                    None if previous_id is None else int(previous_id),
                    self._edition_caption(previous) or ("Aucune" if previous_id is None else ""),
                    int(edition["id"]),
                    self._edition_caption(edition),
                    when,
                    actor,
                    (observations or "").strip() or None,
                ),
            )
            connection.execute(
                """
                UPDATE qualite_normes
                SET reference_edition_id = ?, reference_basis = 'manuel', reference_source = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    int(edition["id"]),
                    "Décision de l'entreprise enregistrée par le responsable",
                    datetime.now().isoformat(timespec="seconds"),
                    norme_id,
                ),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(norme_id)

    def set_reference_edition(self, norme_id: int, edition_id: int | None) -> dict | None:
        """Enregistre la décision d'entreprise. Une vérification ne choisit pas l'édition."""
        self.ensure_ready()
        connection = _connect()
        try:
            norme = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone()
            if norme is None:
                return None
            if edition_id is not None and self._edition_on_norme(connection, norme_id, edition_id) is None:
                raise NormeReferentielError("L'édition de référence doit appartenir à cette norme.")
            source = (
                "Référence entreprise retirée sur la fiche"
                if edition_id is None
                else "Décision de l'entreprise enregistrée sur la fiche"
            )
            connection.execute(
                """
                UPDATE qualite_normes
                SET reference_edition_id = ?, reference_basis = 'manuel', reference_source = ?, updated_at = ?
                WHERE id = ?
                """,
                (edition_id, source, datetime.now().isoformat(timespec="seconds"), norme_id),
            )
            connection.commit()
        finally:
            connection.close()
        return self.get(norme_id)

    def inventory_norms(self) -> list[dict]:
        connection = _connect()
        try:
            norms = connection.execute("SELECT id, canonical_code FROM qualite_normes").fetchall()
            aliases = connection.execute("SELECT norme_id, reference FROM qualite_norme_aliases").fetchall()
            editions = connection.execute(
                "SELECT norme_id, declared_lifecycle FROM qualite_norme_editions"
            ).fetchall()
        finally:
            connection.close()
        by_norm: dict[int, list[str]] = {}
        for row in aliases:
            by_norm.setdefault(int(row["norme_id"]), []).append(row["reference"])
        lifecycles: dict[int, list[str]] = {}
        for row in editions:
            lifecycles.setdefault(int(row["norme_id"]), []).append(row["declared_lifecycle"] or "")
        visible = []
        for row in norms:
            states = lifecycles.get(int(row["id"]), [])
            if states and all(state == "annulee" for state in states):
                continue
            visible.append({
                "uid": int(row["id"]),
                "canonical_code": row["canonical_code"],
                "aliases": by_norm.get(int(row["id"]), []),
            })
        return visible

    def _edition_on_norme(self, connection: sqlite3.Connection, norme_id: int, edition_id: int) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT * FROM qualite_norme_editions WHERE id = ? AND norme_id = ?",
            (edition_id, norme_id),
        ).fetchone()

    def _assert_supersedes(self, connection: sqlite3.Connection, norme_id: int, edition_id: int | None, supersedes_id: int | None) -> None:
        if supersedes_id is None:
            return
        if edition_id is not None and supersedes_id == edition_id:
            raise NormeReferentielError("Une édition ne peut pas se substituer à elle-même.")
        target = self._edition_on_norme(connection, norme_id, supersedes_id)
        if target is None:
            raise NormeReferentielError("L'édition remplacée doit appartenir à la même norme.")
        seen: set[int] = set()
        current = supersedes_id
        while current is not None:
            if edition_id is not None and current == edition_id:
                raise NormeReferentielError("Cette relation de substitution formerait une boucle.")
            if current in seen:
                break
            seen.add(current)
            row = connection.execute(
                "SELECT supersedes_edition_id FROM qualite_norme_editions WHERE id = ?",
                (current,),
            ).fetchone()
            current = None if row is None else row["supersedes_edition_id"]

    def create_edition(self, norme_id: int, data: EditionWriteSchema) -> dict | None:
        self.ensure_ready()
        connection = _connect()
        try:
            norme = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone()
            if norme is None:
                return None
            self._assert_supersedes(connection, norme_id, None, data.supersedes_edition_id)
            cur = connection.execute(
                """
                INSERT INTO qualite_norme_editions (
                    norme_id, version_label, issue_date, lifecycle, supersedes_edition_id, notes,
                    european_index, french_index, classification_code, documentary_class,
                    declared_lifecycle, review_project_date, cancellation_date_text,
                    replacement_date_text, replacement_reference, replacement_note, lifecycle_verified,
                    designation, category, objet
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    norme_id,
                    data.version_label or "",
                    data.issue_date,
                    data.lifecycle,
                    data.supersedes_edition_id,
                    data.notes,
                    data.european_index,
                    data.french_index,
                    data.classification_code,
                    data.documentary_class,
                    data.declared_lifecycle,
                    data.review_project_date,
                    data.cancellation_date_text,
                    data.replacement_date_text,
                    data.replacement_reference,
                    data.replacement_note,
                    0 if data.lifecycle == "a_confirmer" else 1,
                    data.designation,
                    data.category,
                    data.objet,
                ),
            )
            connection.execute(
                "UPDATE qualite_normes SET updated_at = ? WHERE id = ?",
                (datetime.now().isoformat(timespec="seconds"), norme_id),
            )
            connection.commit()
            edition_id = int(cur.lastrowid)
            row = connection.execute("SELECT * FROM qualite_norme_editions WHERE id = ?", (edition_id,)).fetchone()
            return _edition(row)
        finally:
            connection.close()

    def update_edition(self, norme_id: int, edition_id: int, data: EditionUpdateSchema) -> dict | None:
        """Met à jour une édition sans modifier les autres éditions ni les essais."""
        self.ensure_ready()
        fields = data.model_dump(exclude_unset=True)
        connection = _connect()
        try:
            current = self._edition_on_norme(connection, norme_id, edition_id)
            if current is None:
                return None
            if "supersedes_edition_id" in fields:
                self._assert_supersedes(connection, norme_id, edition_id, fields["supersedes_edition_id"])
            fields = {key: value for key, value in fields.items() if key in _EDITION_WRITABLE}
            if "lifecycle" in fields:
                fields["lifecycle_verified"] = 0 if fields["lifecycle"] == "a_confirmer" else 1
            if fields:
                fields["updated_at"] = datetime.now().isoformat(timespec="seconds")
                sets = ", ".join(f"{key} = ?" for key in fields)
                connection.execute(
                    f"UPDATE qualite_norme_editions SET {sets} WHERE id = ? AND norme_id = ?",
                    list(fields.values()) + [edition_id, norme_id],
                )
                connection.commit()
            row = connection.execute("SELECT * FROM qualite_norme_editions WHERE id = ?", (edition_id,)).fetchone()
            return _edition(row)
        finally:
            connection.close()

    def create_alias(self, norme_id: int, data: AliasCreateSchema) -> dict | None:
        self.ensure_ready()
        connection = _connect()
        try:
            norme = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone()
            if norme is None:
                return None
            try:
                cur = connection.execute(
                    "INSERT INTO qualite_norme_aliases (norme_id, reference, origin) VALUES (?, ?, ?)",
                    (norme_id, data.reference, data.origin),
                )
            except DatabaseIntegrityError as exc:
                raise NormeReferentielError("Cette référence alternative existe déjà pour la norme.") from exc
            connection.commit()
            row = connection.execute("SELECT * FROM qualite_norme_aliases WHERE id = ?", (int(cur.lastrowid),)).fetchone()
            return _alias(row)
        finally:
            connection.close()

    def delete_alias(self, norme_id: int, alias_id: int) -> bool:
        self.ensure_ready()
        connection = _connect()
        try:
            cur = connection.execute(
                "DELETE FROM qualite_norme_aliases WHERE id = ? AND norme_id = ?",
                (alias_id, norme_id),
            )
            connection.commit()
            return cur.rowcount > 0
        finally:
            connection.close()

    def delete(self, norme_id: int) -> bool:
        """Retire une norme, ses éditions et ses PDF déposés. Ne supprime aucun essai."""
        from app.services.norme_document_depot import DEPOT_ORIGIN, absolute_depot_path, depot_root

        self.ensure_ready()
        connection = _connect()
        removed_files: list[Path] = []
        committed = False
        try:
            norm = connection.execute(
                "SELECT id FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norm is None:
                return False
            edition_ids = [
                int(row["id"])
                for row in connection.execute(
                    "SELECT id FROM qualite_norme_editions WHERE norme_id = ?",
                    (norme_id,),
                ).fetchall()
            ]
            for row in connection.execute(
                "SELECT relative_path, origin FROM qualite_norme_documents WHERE norme_id = ?",
                (norme_id,),
            ).fetchall():
                if (row["origin"] or "") != DEPOT_ORIGIN:
                    continue
                try:
                    path = absolute_depot_path(row["relative_path"] or "")
                except NormeReferentielError:
                    continue
                if path.is_file():
                    removed_files.append(path)
            connection.execute(
                "UPDATE qualite_normes SET parent_norme_id = NULL WHERE parent_norme_id = ?",
                (norme_id,),
            )
            if edition_ids:
                marks = ", ".join("?" for _ in edition_ids)
                connection.execute(
                    f"UPDATE qualite_norme_editions SET supersedes_edition_id = NULL WHERE supersedes_edition_id IN ({marks})",
                    edition_ids,
                )
                connection.execute(
                    f"UPDATE qualite_norme_documents SET edition_id = NULL WHERE edition_id IN ({marks})",
                    edition_ids,
                )
                connection.execute(
                    f"UPDATE qualite_norme_verifications SET edition_id = NULL WHERE edition_id IN ({marks})",
                    edition_ids,
                )
                connection.execute(
                    f"UPDATE qualite_essai_applications SET edition_id = NULL WHERE edition_id IN ({marks})",
                    edition_ids,
                )
            connection.execute(
                "UPDATE qualite_essai_applications SET norme_id = NULL WHERE norme_id = ?",
                (norme_id,),
            )
            connection.execute(
                "UPDATE qualite_norme_applications SET norme_id = NULL WHERE norme_id = ?",
                (norme_id,),
            )
            connection.execute(
                """
                DELETE FROM qualite_norme_document_familles
                WHERE document_id IN (
                    SELECT id FROM qualite_norme_documents WHERE norme_id = ?
                )
                """,
                (norme_id,),
            )
            connection.execute("DELETE FROM qualite_norme_documents WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_verifications WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_decisions WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_revues WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_aliases WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_famille_liens WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_norme_editions WHERE norme_id = ?", (norme_id,))
            connection.execute("DELETE FROM qualite_normes WHERE id = ?", (norme_id,))
            connection.commit()
            committed = True
            return True
        finally:
            connection.close()
            if committed:
                root = depot_root().resolve()
                for path in removed_files:
                    try:
                        path.unlink(missing_ok=True)
                        parent = path.parent
                        if parent != root and parent.is_dir() and not any(parent.iterdir()):
                            parent.rmdir()
                    except OSError:
                        continue

    def delete_document(self, norme_id: int, document_id: int) -> bool:
        """Retire un document de la norme. Le PDF déposé est effacé. La norme reste."""
        from app.services.norme_document_depot import DEPOT_ORIGIN, absolute_depot_path, depot_root

        self.ensure_ready()
        connection = _connect()
        removed = None
        committed = False
        try:
            row = connection.execute(
                """
                SELECT id, relative_path, origin
                FROM qualite_norme_documents
                WHERE id = ? AND norme_id = ?
                """,
                (document_id, norme_id),
            ).fetchone()
            if row is None:
                return False
            if (row["origin"] or "") == DEPOT_ORIGIN:
                try:
                    path = absolute_depot_path(row["relative_path"] or "")
                except NormeReferentielError:
                    path = None
                if path is not None and path.is_file():
                    removed = path
            connection.execute(
                "DELETE FROM qualite_norme_document_familles WHERE document_id = ?",
                (document_id,),
            )
            deleted = connection.execute(
                "DELETE FROM qualite_norme_documents WHERE id = ? AND norme_id = ?",
                (document_id, norme_id),
            )
            connection.commit()
            committed = deleted.rowcount > 0
            return committed
        finally:
            connection.close()
            if committed and removed is not None:
                try:
                    removed.unlink(missing_ok=True)
                    parent = removed.parent
                    root = depot_root().resolve()
                    if parent != root and parent.is_dir() and not any(parent.iterdir()):
                        parent.rmdir()
                except OSError:
                    pass

    def duplicates(self) -> list[dict]:
        """Signale les références normalisées partagées. Ne fusionne rien."""
        connection = _connect()
        try:
            normes = connection.execute("SELECT id, canonical_code, title, issuer FROM qualite_normes ORDER BY id").fetchall()
            aliases = connection.execute("SELECT norme_id, reference FROM qualite_norme_aliases").fetchall()
        finally:
            connection.close()

        by_id = {int(row["id"]): row for row in normes}
        groups: dict[str, set[int]] = {}

        def add(key: str, norme_id: int) -> None:
            if not key:
                return
            groups.setdefault(key, set()).add(norme_id)

        for row in normes:
            add(normalize_reference(row["canonical_code"]), int(row["id"]))
        for row in aliases:
            add(normalize_reference(row["reference"]), int(row["norme_id"]))

        result = []
        for key, ids in sorted(groups.items()):
            if len(ids) < 2:
                continue
            result.append({
                "normalized_key": key,
                "normes": [
                    {
                        "uid": norme_id,
                        "canonical_code": by_id[norme_id]["canonical_code"],
                        "title": by_id[norme_id]["title"],
                        "issuer": by_id[norme_id]["issuer"],
                    }
                    for norme_id in sorted(ids)
                ],
            })
        return result

    def create_document(self, norme_id: int, label: str, edition_id: int | None, location: str | None) -> dict | None:
        self.ensure_ready()
        connection = _connect()
        try:
            norme = connection.execute("SELECT id FROM qualite_normes WHERE id = ?", (norme_id,)).fetchone()
            if norme is None:
                return None
            if edition_id is not None and self._edition_on_norme(connection, norme_id, edition_id) is None:
                raise NormeReferentielError("L'édition n'appartient pas à cette norme.")
            cursor = connection.execute(
                """
                INSERT INTO qualite_norme_documents (norme_id, edition_id, label, location)
                VALUES (?, ?, ?, ?)
                """,
                (norme_id, edition_id, label, location),
            )
            connection.commit()
            row = connection.execute(
                "SELECT * FROM qualite_norme_documents WHERE id = ?",
                (int(cursor.lastrowid),),
            ).fetchone()
            return self._documents_for(connection, norme_id)[-1] if row is None else {
                "uid": int(row["id"]),
                "norme_id": int(row["norme_id"]),
                "edition_id": row["edition_id"],
                "label": row["label"] or "",
                "location": row["location"],
                "created_at": row["created_at"] or "",
                "updated_at": row["updated_at"] or "",
            }
        finally:
            connection.close()

    def register_document_path(
        self,
        norme_id: int,
        raw_path: str,
        edition_id: int | None = None,
        root: str | None = None,
    ) -> dict | None:
        """Enregistre le chemin relatif d'un PDF. Le fichier n'est ni lu ni copié."""
        from app.services.norme_document_inventory import _document_kind, _family_for, _read_reference, document_root
        from app.services.norme_document_path import interpret_pasted_path

        self.ensure_ready()
        parsed = interpret_pasted_path(raw_path, root or document_root())
        if not parsed["ok"]:
            raise NormeReferentielError(parsed["message"])
        relative = parsed["relative_path"]
        file_name = parsed["file_name"]
        if "~" in relative:
            raise NormeReferentielError("Ce chemin abrégé ne peut pas être enregistré. Collez le chemin complet.")
        connection = _connect()
        try:
            norme = connection.execute(
                "SELECT id, canonical_code FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norme is None:
                return None
            if edition_id is not None and self._edition_on_norme(connection, norme_id, edition_id) is None:
                raise NormeReferentielError("L'édition n'appartient pas à cette norme.")
            existing = connection.execute(
                "SELECT * FROM qualite_norme_documents WHERE relative_path = ?",
                (relative,),
            ).fetchone()
            if existing is not None and int(existing["norme_id"]) != norme_id:
                raise NormeReferentielError(
                    "Ce chemin est déjà associé à une autre référence. Il n'a pas été déplacé."
                )
            if existing is not None:
                document_id = int(existing["id"])
                if edition_id is not None and existing["edition_id"] is None:
                    connection.execute(
                        "UPDATE qualite_norme_documents SET edition_id = ?, updated_at = ? WHERE id = ?",
                        (edition_id, datetime.now().isoformat(timespec="seconds"), document_id),
                    )
            else:
                kind = _document_kind(file_name, _read_reference(file_name) or "")
                cursor = connection.execute(
                    """
                    INSERT INTO qualite_norme_documents (
                        norme_id, edition_id, label, location, relative_path, file_name,
                        verification_status, document_kind, origin, reference_texte
                    ) VALUES (?, ?, ?, ?, ?, ?, 'reference_non_verifie', ?, 'saisie', ?)
                    """,
                    (
                        norme_id,
                        edition_id,
                        file_name,
                        relative,
                        relative,
                        file_name,
                        kind,
                        norme["canonical_code"],
                    ),
                )
                document_id = int(cursor.lastrowid)
                family_code, subfamily_code = _family_for(relative)
                known = {row["code"] for row in connection.execute("SELECT code FROM qualite_norme_familles")}
                for code in (family_code, subfamily_code):
                    if code in known:
                        connection.execute(
                            """
                            INSERT OR IGNORE INTO qualite_norme_document_familles (document_id, famille_code)
                            VALUES (?, ?)
                            """,
                            (document_id, code),
                        )
            connection.commit()
            documents = self._documents_for(connection, norme_id)
        finally:
            connection.close()
        return next((item for item in documents if item["relative_path"] == relative), None)

    def deposit_pdf(
        self,
        norme_id: int,
        content: bytes,
        original_name: str,
        edition_id: int | None = None,
    ) -> dict | None:
        """Enregistre un PDF dans le dépôt local et son chemin interne en base."""
        from app.services.norme_document_depot import DEPOT_ORIGIN, absolute_depot_path, prepare_pdf

        original = prepare_pdf(content, original_name)
        self.ensure_ready()
        connection = _connect()
        written: Path | None = None
        committed = False
        try:
            norme = connection.execute(
                "SELECT id, canonical_code FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norme is None:
                return None
            if edition_id is not None and self._edition_on_norme(connection, norme_id, edition_id) is None:
                raise NormeReferentielError("L'édition n'appartient pas à cette norme.")
            already = connection.execute(
                """
                SELECT id FROM qualite_norme_documents
                WHERE norme_id = ? AND origin = ?
                LIMIT 1
                """,
                (norme_id, DEPOT_ORIGIN),
            ).fetchone()
            if already is not None:
                raise NormeReferentielError(
                    "Un PDF est déjà déposé pour cette norme. Supprimez-le avant d'en déposer un autre."
                )
            relative = f"{int(norme_id)}/{secrets.token_hex(12)}.pdf"
            written = absolute_depot_path(relative)
            written.parent.mkdir(parents=True, exist_ok=True)
            written.write_bytes(content)
            cursor = connection.execute(
                """
                INSERT INTO qualite_norme_documents (
                    norme_id, edition_id, label, location, relative_path, file_name,
                    verification_status, document_kind, origin, reference_texte
                ) VALUES (?, ?, ?, ?, ?, ?, 'verifie', 'pdf', 'depot', ?)
                """,
                (
                    norme_id,
                    edition_id,
                    original,
                    relative,
                    relative,
                    original,
                    norme["canonical_code"],
                ),
            )
            document_id = int(cursor.lastrowid)
            connection.commit()
            committed = True
            documents = self._documents_for(connection, norme_id)
            found = next((item for item in documents if item["uid"] == document_id), None)
            if found is None:
                raise NormeReferentielError("Le PDF a été enregistré mais n'a pas pu être relu.")
            return found
        except Exception:
            if not committed and written is not None and written.is_file():
                written.unlink()
            raise
        finally:
            connection.close()

    def open_deposited_file(self, norme_id: int, document_id: int) -> tuple[Path, dict] | None:
        """Ouvre uniquement un PDF déposé. Les adresses historiques restent fermées."""
        from app.services.norme_document_depot import DEPOT_ORIGIN, absolute_depot_path

        connection = _connect()
        try:
            norme = connection.execute(
                "SELECT id FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norme is None:
                return None
            documents = self._documents_for(connection, norme_id)
            document = next((item for item in documents if item["uid"] == document_id), None)
            if document is None:
                return None
            if document.get("origin") != DEPOT_ORIGIN:
                raise NormeReferentielError(
                    "Ce document est une adresse historique. Il n'est pas ouvert depuis le dépôt."
                )
            path = absolute_depot_path(document.get("relative_path") or "")
            if not path.is_file():
                raise NormeReferentielError("Le PDF déposé est introuvable.")
            return path, document
        finally:
            connection.close()

    def set_manual_status(self, norme_id: int, official_status: str) -> dict | None:
        """Enregistre le statut choisi sur la fiche. Ne change pas le cycle déclaré de l'édition."""
        self.ensure_ready()
        connection = _connect()
        try:
            norm = connection.execute(
                "SELECT id, canonical_code FROM qualite_normes WHERE id = ?",
                (norme_id,),
            ).fetchone()
            if norm is None:
                return None
            latest = _latest_edition(self._editions_for(connection, norme_id))
            if latest is None:
                raise NormeReferentielError("Cette norme n'a pas d'édition à vérifier.")
            edition_id = latest["uid"]
            today = datetime.now().date().isoformat()
            existing = connection.execute(
                "SELECT id FROM qualite_norme_verifications WHERE edition_id = ? AND source_url = 'manuel'",
                (edition_id,),
            ).fetchone()
            if existing:
                connection.execute(
                    """
                    UPDATE qualite_norme_verifications
                    SET official_status = ?, verified_at = ?, result = ?, source_name = ?, norme_id = ?
                    WHERE id = ?
                    """,
                    (official_status, today, "Statut enregistré sur la fiche", "Vérification manuelle", norme_id, existing["id"]),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO qualite_norme_verifications (
                        norme_id, edition_id, reference_texte, edition_label, publication_date,
                        official_status, source_name, source_url, verified_at, result
                    ) VALUES (?, ?, ?, ?, ?, ?, 'Vérification manuelle', 'manuel', ?, ?)
                    """,
                    (
                        norme_id,
                        edition_id,
                        norm["canonical_code"],
                        f"fiche-{edition_id}",
                        latest.get("issue_date"),
                        official_status,
                        today,
                        "Statut enregistré sur la fiche",
                    ),
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(norme_id)

    def set_document_status(self, norme_id: int, document_id: int, verification_status: str) -> dict | None:
        """Confirme ou refuse l'adresse déjà enregistrée. Le chemin n'est pas modifié."""
        self.ensure_ready()
        connection = _connect()
        try:
            row = connection.execute(
                "SELECT id FROM qualite_norme_documents WHERE id = ? AND norme_id = ?",
                (document_id, norme_id),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                """
                UPDATE qualite_norme_documents
                SET verification_status = ?, updated_at = ?
                WHERE id = ?
                """,
                (verification_status, datetime.now().isoformat(timespec="seconds"), document_id),
            )
            connection.commit()
            documents = self._documents_for(connection, norme_id)
        finally:
            connection.close()
        return next((item for item in documents if item["uid"] == document_id), None)

    def update_document_location(self, norme_id: int, document_id: int, location: str | None, label: str | None = None) -> dict | None:
        self.ensure_ready()
        connection = _connect()
        try:
            row = connection.execute(
                "SELECT * FROM qualite_norme_documents WHERE id = ? AND norme_id = ?",
                (document_id, norme_id),
            ).fetchone()
            if row is None:
                return None
            fields = {"updated_at": datetime.now().isoformat(timespec="seconds")}
            if location is not None or label is None:
                fields["location"] = location
            if label is not None:
                fields["label"] = label
            sets = ", ".join(f"{key} = ?" for key in fields)
            connection.execute(
                f"UPDATE qualite_norme_documents SET {sets} WHERE id = ?",
                list(fields.values()) + [document_id],
            )
            connection.commit()
            updated = connection.execute(
                "SELECT * FROM qualite_norme_documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            return {
                "uid": int(updated["id"]),
                "norme_id": int(updated["norme_id"]),
                "edition_id": updated["edition_id"],
                "label": updated["label"] or "",
                "location": updated["location"],
                "created_at": updated["created_at"] or "",
                "updated_at": updated["updated_at"] or "",
            }
        finally:
            connection.close()
