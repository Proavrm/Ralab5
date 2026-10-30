"""Ajout idempotent du plan métrologique sur une base déjà en service.

Les colonnes etalonnage_interval et verification_interval restent en place.
La décision de créer une règle n'est prise qu'une fois par équipement.
"""
from __future__ import annotations

import sqlite3

from app.core.database import _ensure_column

PHASE1_DDL = """
CREATE TABLE IF NOT EXISTS qualite_metrology_plan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL REFERENCES qualite_equipment(id) ON DELETE CASCADE,
    control_type TEXT NOT NULL,
    periodicity_months INTEGER,
    mode TEXT,
    reference TEXT,
    intermediate_check INTEGER NOT NULL DEFAULT 0,
    intermediate_description TEXT,
    default_provider TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qualite_metrology_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metrology_id INTEGER NOT NULL REFERENCES qualite_metrology(id) ON DELETE CASCADE,
    document_kind TEXT NOT NULL DEFAULT '',
    file_name TEXT NOT NULL DEFAULT '',
    stored_path TEXT NOT NULL DEFAULT '',
    content_type TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    created_by TEXT
);

CREATE INDEX IF NOT EXISTS idx_qmp_eq ON qualite_metrology_plan(equipment_id);
CREATE INDEX IF NOT EXISTS idx_qmd_op ON qualite_metrology_documents(metrology_id);
"""


def apply_metrology_phase1(conn: sqlite3.Connection) -> None:
    _ensure_column(conn, "qualite_equipment", "equipment_type", "TEXT")
    _ensure_column(conn, "qualite_equipment", "usage_scope", "TEXT")
    _ensure_column(conn, "qualite_equipment", "metrology_required", "INTEGER")
    _ensure_column(conn, "qualite_equipment", "metrology_plan_backfill_done", "INTEGER")
    _ensure_column(conn, "qualite_metrology", "due_date_overridden", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "qualite_metrology", "override_reason", "TEXT")
    _ensure_column(conn, "qualite_metrology", "updated_at", "TEXT")
    _ensure_column(conn, "qualite_metrology", "created_by", "TEXT")
    _ensure_column(conn, "qualite_metrology", "source_periodicity_months", "INTEGER")
    _ensure_column(conn, "qualite_metrology", "source_file", "TEXT")
    _ensure_column(conn, "qualite_metrology", "source_sheet", "TEXT")
    _ensure_column(conn, "qualite_metrology", "source_row", "INTEGER")
    _ensure_column(conn, "qualite_metrology", "source_fingerprint", "TEXT")
    _ensure_column(conn, "qualite_metrology", "due_origin", "TEXT")
    _ensure_column(conn, "qualite_metrology", "import_batch", "TEXT")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS qualite_metrology_import_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            operation_id INTEGER,
            equipment_id INTEGER NOT NULL,
            source_fingerprint TEXT NOT NULL,
            source_file TEXT,
            source_sheet TEXT,
            source_row INTEGER,
            applied_on TEXT NOT NULL,
            rolled_back_on TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_qm_source_fingerprint
            ON qualite_metrology(source_fingerprint)
            WHERE source_fingerprint IS NOT NULL AND trim(source_fingerprint) != '';
        """
    )
    conn.executescript(PHASE1_DDL)
    _ensure_column(
        conn,
        "qualite_metrology",
        "metrology_plan_id",
        "INTEGER REFERENCES qualite_metrology_plan(id) ON DELETE SET NULL",
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_qm_plan ON qualite_metrology(metrology_plan_id)"
    )

    pending = conn.execute(
        """
        SELECT id, category, etalonnage_interval, verification_interval, metrology_required
        FROM qualite_equipment
        WHERE metrology_plan_backfill_done IS NULL
        """
    ).fetchall()
    for row in pending:
        equipment_id = int(row["id"])
        if row["etalonnage_interval"] is not None:
            _insert_plan_once(conn, equipment_id, "Étalonnage", int(row["etalonnage_interval"]))
        if row["verification_interval"] is not None:
            _insert_plan_once(conn, equipment_id, "Vérification", int(row["verification_interval"]))

        has_history = conn.execute(
            "SELECT 1 FROM qualite_metrology WHERE equipment_id = ? LIMIT 1",
            (equipment_id,),
        ).fetchone()
        required = row["metrology_required"]
        if required is None:
            required = 1 if (
                row["etalonnage_interval"] is not None
                or row["verification_interval"] is not None
                or has_history is not None
            ) else 0

        usage_scope = None
        category = str(row["category"] or "").strip()
        if category in ("Labo", "Terrain"):
            usage_scope = category

        conn.execute(
            """
            UPDATE qualite_equipment
            SET metrology_required = COALESCE(metrology_required, ?),
                usage_scope = COALESCE(usage_scope, ?),
                metrology_plan_backfill_done = 1
            WHERE id = ?
            """,
            (required, usage_scope, equipment_id),
        )

    _attach_unambiguous_operations(conn)
    apply_metrology_reference_schema(conn)
    apply_metrology_check_schema(conn)


def _insert_plan_once(conn: sqlite3.Connection, equipment_id: int, control_type: str, months: int) -> None:
    exists = conn.execute(
        """
        SELECT 1 FROM qualite_metrology_plan
        WHERE equipment_id = ? AND control_type = ?
        LIMIT 1
        """,
        (equipment_id, control_type),
    ).fetchone()
    if exists:
        return
    conn.execute(
        """
        INSERT INTO qualite_metrology_plan
            (equipment_id, control_type, periodicity_months, active)
        VALUES (?, ?, ?, 1)
        """,
        (equipment_id, control_type, months),
    )


def _attach_unambiguous_operations(conn: sqlite3.Connection) -> None:
    """Rattache une opération historique seulement s'il existe une seule règle active du même type.

    Les autres colonnes de l'historique ne sont pas réécrites.
    Relancer la migration ne crée pas de second rattachement.
    """
    if "metrology_plan_id" not in {
        row[1] for row in conn.execute("PRAGMA table_info(qualite_metrology)")
    }:
        return
    pending = conn.execute(
        """
        SELECT id, equipment_id, control_type
        FROM qualite_metrology
        WHERE metrology_plan_id IS NULL
        """
    ).fetchall()
    for operation in pending:
        matches = conn.execute(
            """
            SELECT id
            FROM qualite_metrology_plan
            WHERE equipment_id = ? AND control_type = ? AND active = 1
            """,
            (operation["equipment_id"], operation["control_type"]),
        ).fetchall()
        if len(matches) != 1:
            continue
        conn.execute(
            """
            UPDATE qualite_metrology
            SET metrology_plan_id = ?
            WHERE id = ? AND metrology_plan_id IS NULL
            """,
            (int(matches[0]["id"]), int(operation["id"])),
        )


REFERENCE_DDL = """
CREATE TABLE IF NOT EXISTS qualite_metrology_reference (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_type TEXT NOT NULL,
    control_type TEXT NOT NULL,
    mode TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    test_reference TEXT,
    metrology_reference TEXT,
    procedure_reference TEXT,
    acceptance_criteria TEXT,
    emt TEXT,
    control_method TEXT,
    control_equipment_type TEXT,
    usage_instructions TEXT,
    frequency_text TEXT,
    frequency_mode TEXT,
    interval_value INTEGER,
    interval_unit TEXT,
    occurrences INTEGER,
    occurrence_period_unit TEXT,
    trigger_event TEXT,
    minimum_interval_value INTEGER,
    minimum_interval_unit TEXT,
    periodicity_months INTEGER,
    needs_validation INTEGER NOT NULL DEFAULT 0,
    validation_note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qualite_metrology_control_link (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference_rule_id INTEGER REFERENCES qualite_metrology_reference(id) ON DELETE CASCADE,
    plan_id INTEGER REFERENCES qualite_metrology_plan(id) ON DELETE CASCADE,
    equipment_id INTEGER REFERENCES qualite_equipment(id) ON DELETE SET NULL,
    control_equipment_type TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_qmr_type ON qualite_metrology_reference(equipment_type);
CREATE INDEX IF NOT EXISTS idx_qmcl_ref ON qualite_metrology_control_link(reference_rule_id);
CREATE INDEX IF NOT EXISTS idx_qmcl_plan ON qualite_metrology_control_link(plan_id);
"""

PLAN_REFERENCE_COLUMNS = (
    ("reference_rule_id", "INTEGER"),
    ("frequency_text", "TEXT"),
    ("frequency_mode", "TEXT"),
    ("interval_value", "INTEGER"),
    ("interval_unit", "TEXT"),
    ("occurrences", "INTEGER"),
    ("occurrence_period_unit", "TEXT"),
    ("trigger_event", "TEXT"),
    ("minimum_interval_value", "INTEGER"),
    ("minimum_interval_unit", "TEXT"),
    ("test_reference", "TEXT"),
    ("metrology_reference", "TEXT"),
    ("procedure_reference", "TEXT"),
    ("acceptance_criteria", "TEXT"),
    ("emt", "TEXT"),
    ("control_method", "TEXT"),
    ("control_equipment_type", "TEXT"),
    ("usage_instructions", "TEXT"),
    ("needs_validation", "INTEGER NOT NULL DEFAULT 0"),
    ("validation_note", "TEXT"),
)


def apply_metrology_reference_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(REFERENCE_DDL)
    for name, ddl in PLAN_REFERENCE_COLUMNS:
        _ensure_column(conn, "qualite_metrology_plan", name, ddl)
    _ensure_column(conn, "qualite_metrology_plan", "check_template_id", "INTEGER")
    _ensure_column(conn, "qualite_metrology_reference", "check_template_id", "INTEGER")
    for table in ("qualite_metrology_plan", "qualite_metrology_reference"):
        _ensure_column(conn, table, "initial_periodicity_months", "INTEGER")
        _ensure_column(conn, table, "nominal_periodicity_months", "INTEGER")
        _ensure_column(conn, table, "transition_mode", "TEXT")
    _ensure_column(conn, "qualite_metrology_plan", "frequency_phase", "TEXT")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS qualite_metrology_plan_phase (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            previous_phase TEXT,
            new_phase TEXT NOT NULL,
            previous_periodicity_months INTEGER,
            new_periodicity_months INTEGER,
            changed_on TEXT NOT NULL,
            changed_by TEXT,
            reason TEXT,
            batch_id TEXT
        );
        CREATE TABLE IF NOT EXISTS qualite_metrology_staged_batch (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            row_id INTEGER NOT NULL,
            previous_value TEXT,
            applied_on TEXT NOT NULL,
            rolled_back_on TEXT
        );
        """
    )


CHECK_DDL = """
CREATE TABLE IF NOT EXISTS qualite_metrology_check_template (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id INTEGER,
    name TEXT NOT NULL,
    equipment_type TEXT NOT NULL,
    control_type TEXT NOT NULL,
    normative_reference TEXT,
    procedure_reference TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    context_fields TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL REFERENCES qualite_metrology_check_template(id) ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL,
    description TEXT,
    result_kind TEXT NOT NULL DEFAULT 'numeric',
    unit TEXT,
    nominal_value TEXT,
    tolerance_min REAL,
    tolerance_max REAL,
    emt TEXT,
    measurement_count INTEGER NOT NULL DEFAULT 1,
    calculation_method TEXT,
    calculation_spec TEXT,
    auto_conform INTEGER NOT NULL DEFAULT 0,
    required INTEGER NOT NULL DEFAULT 1,
    allow_observation INTEGER NOT NULL DEFAULT 1,
    choice_options TEXT
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_session (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL REFERENCES qualite_equipment(id),
    metrology_plan_id INTEGER REFERENCES qualite_metrology_plan(id),
    metrology_operation_id INTEGER REFERENCES qualite_metrology(id),
    template_id INTEGER NOT NULL,
    template_version INTEGER NOT NULL,
    template_snapshot TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    performed_on TEXT,
    operator_name TEXT,
    temperature_start REAL,
    temperature_end REAL,
    place TEXT,
    observations TEXT,
    report_number TEXT,
    conclusion TEXT,
    conclusion_note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_result (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES qualite_metrology_check_session(id) ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    numeric_value REAL,
    text_value TEXT,
    choice_value TEXT,
    conform_status TEXT,
    observation TEXT
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_measure (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    result_id INTEGER NOT NULL REFERENCES qualite_metrology_check_result(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    numeric_value REAL,
    text_value TEXT
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_mean (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES qualite_metrology_check_session(id) ON DELETE CASCADE,
    equipment_id INTEGER,
    code_snapshot TEXT,
    label_snapshot TEXT,
    serial_snapshot TEXT,
    situation_snapshot TEXT,
    last_calibration_on TEXT,
    valid_until TEXT,
    warning TEXT
);

CREATE TABLE IF NOT EXISTS qualite_metrology_check_parameter (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL,
    equipment_id INTEGER,
    metrology_plan_id INTEGER,
    parameter_key TEXT NOT NULL,
    numeric_value REAL,
    text_value TEXT,
    unit TEXT,
    source_text TEXT,
    source_file TEXT,
    source_location TEXT
);

CREATE INDEX IF NOT EXISTS idx_qmct_type ON qualite_metrology_check_template(equipment_type, active);
CREATE INDEX IF NOT EXISTS idx_qmci_template ON qualite_metrology_check_item(template_id, position);
CREATE INDEX IF NOT EXISTS idx_qmcs_equipment ON qualite_metrology_check_session(equipment_id, status);
CREATE INDEX IF NOT EXISTS idx_qmcp_equipment ON qualite_metrology_check_parameter(template_id, equipment_id);
"""

_ITEM_EXTRA = (
    ("group_key", "TEXT"),
    ("measurement_count_mode", "TEXT"),
    ("measurement_count_parameter", "TEXT"),
    ("parameter_bindings", "TEXT"),
    ("conformity_scope", "TEXT"),
    ("tolerance_operator", "TEXT"),
    ("low_inclusive", "INTEGER"),
    ("high_inclusive", "INTEGER"),
    ("source_tolerance", "TEXT"),
    ("tolerance_status", "TEXT"),
)
_RESULT_EXTRA = (
    ("computed_conformity", "TEXT"),
    ("declared_conformity", "TEXT"),
    ("final_conformity", "TEXT"),
    ("conformity_override", "TEXT"),
    ("override_reason", "TEXT"),
    ("conformity_conflict", "INTEGER"),
    ("source_value", "TEXT"),
    ("source_tolerance", "TEXT"),
    ("source_conformity", "TEXT"),
    ("source_formula", "TEXT"),
    ("source_location", "TEXT"),
    ("source_file", "TEXT"),
)
_MEASURE_EXTRA = (
    ("source_text", "TEXT"),
    ("source_formula", "TEXT"),
    ("source_location", "TEXT"),
    ("computed_conformity", "TEXT"),
)
_TEMPLATE_EXTRA = (
    ("review_status", "TEXT NOT NULL DEFAULT 'brouillon'"),
    ("catalog_key", "TEXT"),
    ("source_file", "TEXT"),
    ("source_sheets", "TEXT"),
    ("analyzed_on", "TEXT"),
    ("source_warnings", "TEXT"),
    ("required_means", "TEXT"),
    ("parameter_definitions", "TEXT"),
    ("pending_points", "TEXT"),
    ("validated_on", "TEXT"),
    ("validated_by", "TEXT"),
    ("simulation_snapshot", "TEXT"),
)
_SESSION_EXTRA = (
    ("computed_conclusion", "TEXT"),
    ("declared_conclusion", "TEXT"),
    ("final_conclusion", "TEXT"),
    ("conclusion_override", "TEXT"),
    ("conclusion_override_reason", "TEXT"),
    ("conclusion_conflict", "INTEGER"),
    ("source_file", "TEXT"),
    ("source_conclusion", "TEXT"),
    ("parameter_snapshot", "TEXT"),
    ("issuing_lab_code", "TEXT"),
    ("validated_by", "TEXT"),
    ("validated_on", "TEXT"),
    ("constat_document_id", "INTEGER"),
    ("constat_version", "INTEGER"),
    ("constat_snapshot", "TEXT"),
)


def apply_metrology_check_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(CHECK_DDL)
    _ensure_column(conn, "qualite_metrology_plan", "check_template_id", "INTEGER")
    _ensure_column(conn, "qualite_metrology_reference", "check_template_id", "INTEGER")
    for name, ddl in _ITEM_EXTRA:
        _ensure_column(conn, "qualite_metrology_check_item", name, ddl)
    for name, ddl in _RESULT_EXTRA:
        _ensure_column(conn, "qualite_metrology_check_result", name, ddl)
    for name, ddl in _MEASURE_EXTRA:
        _ensure_column(conn, "qualite_metrology_check_measure", name, ddl)
    for name, ddl in _SESSION_EXTRA:
        _ensure_column(conn, "qualite_metrology_check_session", name, ddl)
    for name, ddl in _TEMPLATE_EXTRA:
        _ensure_column(conn, "qualite_metrology_check_template", name, ddl)
    conn.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS idx_qmct_catalog
           ON qualite_metrology_check_template(catalog_key)
           WHERE catalog_key IS NOT NULL AND catalog_key <> ''"""
    )
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS qualite_metrology_template_compatibility (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id INTEGER NOT NULL,
            equipment_type TEXT,
            equipment_id INTEGER,
            batch_id TEXT,
            applied_on TEXT NOT NULL,
            rolled_back_on TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_qmtc_type
            ON qualite_metrology_template_compatibility(template_id, equipment_type)
            WHERE equipment_id IS NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_qmtc_equipment
            ON qualite_metrology_template_compatibility(template_id, equipment_id)
            WHERE equipment_id IS NOT NULL;
        CREATE TABLE IF NOT EXISTS qualite_metrology_template_link_batch (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            row_id INTEGER NOT NULL,
            applied_on TEXT NOT NULL,
            rolled_back_on TEXT
        );
        """
    )
