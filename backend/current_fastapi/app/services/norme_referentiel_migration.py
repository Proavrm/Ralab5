"""Création du référentiel normatif et copie non destructive de qualite_standards.

Chaque ligne héritée devient une norme et une édition distinctes.
Aucun rapprochement n'est décidé ici : les codes identiques restent des
normes séparées tant qu'une personne ne les a pas reliées.
"""
from __future__ import annotations

import sqlite3

from app.models.norme_referentiel import LEGACY_LIFECYCLE

NORME_REFERENTIEL_DDL = """
CREATE TABLE IF NOT EXISTS qualite_normes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_code   TEXT NOT NULL,
    title            TEXT NOT NULL,
    issuer           TEXT,
    technical_family TEXT,
    cobaz_listed     INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qualite_norme_aliases (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id   INTEGER NOT NULL REFERENCES qualite_normes(id) ON DELETE CASCADE,
    reference  TEXT NOT NULL,
    origin     TEXT NOT NULL DEFAULT 'manuel',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (norme_id, reference)
);

CREATE TABLE IF NOT EXISTS qualite_norme_editions (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id              INTEGER NOT NULL REFERENCES qualite_normes(id) ON DELETE CASCADE,
    version_label         TEXT NOT NULL DEFAULT '',
    issue_date            TEXT,
    lifecycle             TEXT NOT NULL DEFAULT 'a_confirmer',
    supersedes_edition_id INTEGER REFERENCES qualite_norme_editions(id) ON DELETE SET NULL,
    notes                 TEXT,
    legacy_standard_id    INTEGER,
    legacy_status         TEXT,
    created_at            TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at            TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (lifecycle IN ('projet', 'publiee', 'remplacee', 'annulee', 'a_confirmer'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_editions_legacy
    ON qualite_norme_editions(legacy_standard_id)
    WHERE legacy_standard_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_qualite_normes_code ON qualite_normes(canonical_code);
CREATE INDEX IF NOT EXISTS idx_qualite_normes_family ON qualite_normes(technical_family);
CREATE INDEX IF NOT EXISTS idx_qualite_norme_aliases_norme ON qualite_norme_aliases(norme_id);
CREATE INDEX IF NOT EXISTS idx_qualite_norme_editions_norme ON qualite_norme_editions(norme_id);
CREATE INDEX IF NOT EXISTS idx_qualite_norme_editions_lifecycle ON qualite_norme_editions(lifecycle);

CREATE TABLE IF NOT EXISTS qualite_norme_documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id   INTEGER NOT NULL REFERENCES qualite_normes(id) ON DELETE CASCADE,
    edition_id INTEGER REFERENCES qualite_norme_editions(id) ON DELETE SET NULL,
    label      TEXT NOT NULL DEFAULT '',
    location   TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_qualite_norme_documents_norme ON qualite_norme_documents(norme_id);
CREATE INDEX IF NOT EXISTS idx_qualite_norme_documents_edition ON qualite_norme_documents(edition_id);

CREATE TABLE IF NOT EXISTS qualite_norme_familles (
    code        TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    parent_code TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS qualite_norme_famille_liens (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id     INTEGER NOT NULL REFERENCES qualite_normes(id) ON DELETE CASCADE,
    famille_code TEXT NOT NULL,
    origin       TEXT NOT NULL DEFAULT 'manuel',
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (norme_id, famille_code)
);

CREATE INDEX IF NOT EXISTS idx_qualite_norme_famille_liens_norme ON qualite_norme_famille_liens(norme_id);

CREATE TABLE IF NOT EXISTS qualite_norme_document_familles (
    document_id  INTEGER NOT NULL REFERENCES qualite_norme_documents(id) ON DELETE CASCADE,
    famille_code TEXT NOT NULL,
    PRIMARY KEY (document_id, famille_code)
);

CREATE TABLE IF NOT EXISTS qualite_norme_revues (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id       INTEGER REFERENCES qualite_normes(id) ON DELETE CASCADE,
    canonical_code TEXT,
    kind           TEXT NOT NULL,
    source_file    TEXT,
    source_sheet   TEXT,
    source_row     INTEGER,
    detail         TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_revues_source
    ON qualite_norme_revues(source_file, source_sheet, source_row, kind);

CREATE TABLE IF NOT EXISTS qualite_norme_applications (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id          INTEGER REFERENCES qualite_normes(id) ON DELETE SET NULL,
    essai_code        TEXT NOT NULL,
    essai_label       TEXT NOT NULL DEFAULT '',
    domain            TEXT,
    source            TEXT NOT NULL,
    reference_texte   TEXT NOT NULL DEFAULT '',
    location          TEXT,
    conformity        TEXT NOT NULL DEFAULT 'a_verifier',
    procedure_state   TEXT NOT NULL DEFAULT 'non_identifiee',
    procedure_ref     TEXT,
    feuille_state     TEXT NOT NULL DEFAULT 'non_identifiee',
    feuille_ref       TEXT,
    feuille_kind      TEXT,
    feuille_location  TEXT,
    rapport_location  TEXT,
    note              TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (essai_code, source, reference_texte)
);

CREATE INDEX IF NOT EXISTS idx_qualite_norme_applications_norme
    ON qualite_norme_applications(norme_id);

CREATE TABLE IF NOT EXISTS qualite_norme_verifications (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    norme_id               INTEGER REFERENCES qualite_normes(id) ON DELETE SET NULL,
    edition_id             INTEGER REFERENCES qualite_norme_editions(id) ON DELETE SET NULL,
    reference_texte        TEXT NOT NULL,
    edition_label          TEXT NOT NULL DEFAULT '',
    publication_date       TEXT,
    official_status        TEXT NOT NULL DEFAULT 'non_verifiee',
    replacement_reference  TEXT,
    source_name            TEXT,
    source_url             TEXT NOT NULL DEFAULT '',
    verified_at            TEXT,
    result                 TEXT,
    reserves               TEXT,
    created_at             TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (official_status IN ('en_vigueur', 'remplacee', 'annulee', 'non_verifiee'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_verifications_source
    ON qualite_norme_verifications(reference_texte, edition_label, source_url);

CREATE TABLE IF NOT EXISTS qualite_essai_applications (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    essai_code          TEXT NOT NULL,
    norme_id            INTEGER REFERENCES qualite_normes(id) ON DELETE SET NULL,
    reference_texte     TEXT NOT NULL DEFAULT '',
    edition_id          INTEGER REFERENCES qualite_norme_editions(id) ON DELETE SET NULL,
    application_date    TEXT,
    validated_by        TEXT,
    method_version      TEXT,
    feuille_version     TEXT,
    procedure_version   TEXT,
    rapport_version     TEXT,
    technical_state     TEXT NOT NULL DEFAULT 'reference_a_verifier',
    note                TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (technical_state IN (
        'reference_a_verifier', 'edition_verifiee', 'application_labo_a_valider',
        'methode_a_mettre_a_jour', 'methode_validee', 'documents_a_mettre_a_jour'
    )),
    UNIQUE (essai_code, reference_texte)
);
"""

EDITION_TRACE_COLUMNS = {
    "source_file": "TEXT",
    "source_sheet": "TEXT",
    "source_row": "INTEGER",
    "source_rows": "TEXT",
    "european_index": "TEXT",
    "french_index": "TEXT",
    "classification_code": "TEXT",
    "documentary_class": "TEXT",
    "declared_lifecycle": "TEXT",
    "change_kind": "TEXT",
    "issue_date_raw": "TEXT",
    "cancellation_date_text": "TEXT",
    "replacement_date_text": "TEXT",
    "replacement_reference": "TEXT",
    "replacement_note": "TEXT",
    "review_project_date": "TEXT",
    "lifecycle_verified": "INTEGER NOT NULL DEFAULT 0",
    "designation": "TEXT",
    "category": "TEXT",
    "objet": "TEXT",
}

NORM_TRACE_COLUMNS = {
    "cobaz_listed": "INTEGER NOT NULL DEFAULT 0",
    "reference_edition_id": "INTEGER",
    "reference_role": "TEXT",
    "parent_reference": "TEXT",
    "parent_norme_id": "INTEGER",
    "reference_basis": "TEXT",
    "reference_source": "TEXT",
}

DOCUMENT_TRACE_COLUMNS = {
    "relative_path": "TEXT",
    "file_name": "TEXT",
    "verification_status": "TEXT NOT NULL DEFAULT 'reference_non_verifie'",
    "document_kind": "TEXT",
    "origin": "TEXT",
    "reference_texte": "TEXT",
}

VERIFICATION_TRACE_COLUMNS = {
    "verified_by": "TEXT",
    "source_link": "TEXT",
    "follow_up": "TEXT",
}

DOCUMENT_FAMILIES = (
    ("bitume-enrobes", "Bitume - Enrobés", None, 1),
    ("granulats-gnt", "Granulats - GNT", None, 2),
    ("traitement", "Traitement", None, 3),
    ("essais-labo", "Essais labo", None, 4),
    ("essais-en-labo", "Essais en labo", "essais-labo", 5),
    ("essais-sur-chantier", "Essais sur chantier", "essais-labo", 6),
    ("assainissement", "Assainissement et Canalisations", None, 7),
    ("beton", "Béton", None, 8),
    ("geotextiles", "Géotextiles", None, 9),
    ("materiel", "Matériel", None, 10),
    ("chaussees", "Chaussées", None, 11),
    ("calculs-geotechniques", "Calculs géotechniques", None, 12),
    ("assises", "Assises de chaussées", None, 13),
    ("terrassements", "Terrassements", None, 14),
    ("geotechnique", "Géotechnique", None, 15),
    ("enrochements", "Enrochements", None, 16),
    ("sols", "Sols", None, 17),
    ("roches", "Roches", None, 18),
)

# Dossiers de rangement. Ils restent disponibles pour l'emplacement des PDF.
NON_NORMATIVE_FAMILY_CODES = (
    "essais-labo",
    "essais-en-labo",
    "essais-sur-chantier",
)


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _clean(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def lifecycle_from_legacy_status(status: str | None) -> str:
    """Ne traduit que les statuts dont le sens de publication est univoque."""
    text = str(status or "").strip()
    return LEGACY_LIFECYCLE.get(text, "a_confirmer")


def migrate_legacy_standards(conn: sqlite3.Connection) -> dict[str, int]:
    """Copie les lignes absentes. Une seconde exécution ne réécrit rien."""
    if not _table_exists(conn, "qualite_standards"):
        return {"standards": 0, "created": 0, "skipped": 0}

    rows = conn.execute(
        """
        SELECT id, code, title, technical_family, issuer, version, status,
               issue_date, notes, created_at, updated_at
        FROM qualite_standards
        ORDER BY id
        """
    ).fetchall()
    created = 0
    skipped = 0
    for row in rows:
        legacy_id = int(row["id"])
        already = conn.execute(
            "SELECT id FROM qualite_norme_editions WHERE legacy_standard_id = ?",
            (legacy_id,),
        ).fetchone()
        if already is not None:
            skipped += 1
            continue

        code = str(row["code"] or "").strip()
        title = str(row["title"] or "").strip()
        legacy_status = _clean(row["status"])
        cur = conn.execute(
            """
            INSERT INTO qualite_normes
                (canonical_code, title, issuer, technical_family, created_at, updated_at)
            VALUES (?, ?, ?, ?, COALESCE(?, datetime('now')), COALESCE(?, datetime('now')))
            """,
            (
                code,
                title,
                _clean(row["issuer"]),
                _clean(row["technical_family"]),
                _clean(row["created_at"]),
                _clean(row["updated_at"]),
            ),
        )
        conn.execute(
            """
            INSERT INTO qualite_norme_editions
                (norme_id, version_label, issue_date, lifecycle, supersedes_edition_id,
                 notes, legacy_standard_id, legacy_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, NULL, ?, ?, ?, COALESCE(?, datetime('now')), COALESCE(?, datetime('now')))
            """,
            (
                int(cur.lastrowid),
                str(row["version"] or "").strip(),
                _clean(row["issue_date"]),
                lifecycle_from_legacy_status(row["status"]),
                _clean(row["notes"]),
                legacy_id,
                legacy_status,
                _clean(row["created_at"]),
                _clean(row["updated_at"]),
            ),
        )
        created += 1

    return {"standards": len(rows), "created": created, "skipped": skipped}


def ensure_edition_trace_columns(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(qualite_norme_editions)")}
    for name, declaration in EDITION_TRACE_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE qualite_norme_editions ADD COLUMN {name} {declaration}")
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_editions_source
            ON qualite_norme_editions(source_file, source_sheet, source_row)
            WHERE source_row IS NOT NULL
        """
    )


def ensure_norm_trace_columns(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(qualite_normes)")}
    for name, declaration in NORM_TRACE_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE qualite_normes ADD COLUMN {name} {declaration}")


def ensure_decision_table(conn: sqlite3.Connection) -> None:
    """Historique des décisions de référence. L'identifiant s'incrémente sur les deux moteurs."""
    if _table_exists(conn, "qualite_norme_decisions"):
        return
    from app.core.db_engine import selected_engine

    if selected_engine() == "postgres":
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS qualite_norme_decisions (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                norme_id INTEGER REFERENCES qualite_normes(id) ON DELETE SET NULL,
                previous_edition_id INTEGER,
                previous_label TEXT NOT NULL DEFAULT '',
                new_edition_id INTEGER,
                new_label TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL,
                decided_by TEXT NOT NULL,
                observations TEXT,
                created_at TEXT NOT NULL DEFAULT (to_char(LOCALTIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'))
            )
            """
        )
    else:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS qualite_norme_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                norme_id INTEGER REFERENCES qualite_normes(id) ON DELETE SET NULL,
                previous_edition_id INTEGER,
                previous_label TEXT NOT NULL DEFAULT '',
                new_edition_id INTEGER,
                new_label TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL,
                decided_by TEXT NOT NULL,
                observations TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_qualite_norme_decisions_norme
            ON qualite_norme_decisions(norme_id)
        """
    )


def ensure_verification_trace_columns(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "qualite_norme_verifications"):
        return
    existing = {row[1] for row in conn.execute("PRAGMA table_info(qualite_norme_verifications)")}
    for name, declaration in VERIFICATION_TRACE_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE qualite_norme_verifications ADD COLUMN {name} {declaration}")


def ensure_document_trace_columns(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "qualite_norme_documents"):
        return
    existing = {row[1] for row in conn.execute("PRAGMA table_info(qualite_norme_documents)")}
    for name, declaration in DOCUMENT_TRACE_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE qualite_norme_documents ADD COLUMN {name} {declaration}")
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_documents_path
            ON qualite_norme_documents(relative_path)
            WHERE relative_path IS NOT NULL AND relative_path != ''
        """
    )


def ensure_document_families(conn: sqlite3.Connection) -> None:
    """Acrescenta famílias em falta. Não altera rótulos nem marcas já gravados."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(qualite_norme_familles)")}
    if "normative" not in columns:
        conn.execute("ALTER TABLE qualite_norme_familles ADD COLUMN normative INTEGER NOT NULL DEFAULT 1")
    non_normative = set(NON_NORMATIVE_FAMILY_CODES)
    for code, label, parent, order in DOCUMENT_FAMILIES:
        conn.execute(
            """
            INSERT INTO qualite_norme_familles (code, label, parent_code, sort_order, normative)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(code) DO NOTHING
            """,
            (code, label, parent, order, 0 if code in non_normative else 1),
        )


def apply_norme_referentiel_schema(conn: sqlite3.Connection) -> dict[str, int]:
    conn.executescript(NORME_REFERENTIEL_DDL)
    ensure_norm_trace_columns(conn)
    ensure_edition_trace_columns(conn)
    ensure_verification_trace_columns(conn)
    ensure_decision_table(conn)
    ensure_document_trace_columns(conn)
    ensure_document_families(conn)
    stats = migrate_legacy_standards(conn)
    conn.commit()
    return stats
