"""Socle temporel commun ARCH-TEMPS.

Parent : 0041_pmt_finalisation.
Chaque intervention, feuille terrain et essai porte sa programmation et sa
réalisation en DATE/TIME. Les colonnes historiques correspondantes sont
converties puis retirées. Les valeurs ambiguës sont listées à part.
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0042_arch_temps"
down_revision: str | Sequence[str] | None = "0041_pmt_finalisation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADD_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.arch_temps_ambiguities (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        object_kind text NOT NULL,
        object_id bigint NOT NULL,
        field_name text NOT NULL,
        raw_value text NOT NULL,
        reason text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS date_debut_prevue date",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS heure_debut_prevue time",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS date_fin_prevue date",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS heure_fin_prevue time",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS date_debut_reelle date",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS heure_debut_reelle time",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS date_fin_reelle date",
    "ALTER TABLE core.interventions ADD COLUMN IF NOT EXISTS heure_fin_reelle time",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS date_debut_prevue date",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS heure_debut_prevue time",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS date_fin_prevue date",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS heure_fin_prevue time",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS date_debut_reelle date",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS heure_debut_reelle time",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS date_fin_reelle date",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS heure_fin_reelle time",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS date_debut_prevue date",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS heure_debut_prevue time",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS date_fin_prevue date",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS heure_fin_prevue time",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS date_debut_reelle date",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS heure_debut_reelle time",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS date_fin_reelle date",
    "ALTER TABLE core.essais ADD COLUMN IF NOT EXISTS heure_fin_reelle time",
)

DROP_STATEMENTS = (
    "ALTER TABLE core.interventions DROP COLUMN IF EXISTS date_intervention",
    "ALTER TABLE core.interventions DROP COLUMN IF EXISTS date_fin",
    "ALTER TABLE core.interventions DROP COLUMN IF EXISTS heure_debut",
    "ALTER TABLE core.interventions DROP COLUMN IF EXISTS heure_fin",
    "ALTER TABLE core.feuilles_terrain DROP COLUMN IF EXISTS date_feuille",
    "ALTER TABLE core.essais DROP COLUMN IF EXISTS date_debut",
    "ALTER TABLE core.essais DROP COLUMN IF EXISTS date_fin",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS date_prevue",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS date_fin_prevue",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS heure_debut",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS heure_fin",
)


def _column_exists(connection, table: str, column: str) -> bool:
    row = connection.execute(
        text(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = :table AND column_name = :column
            """
        ),
        {"table": table, "column": column},
    ).fetchone()
    return row is not None


def _record_ambiguity(connection, kind: str, object_id: int, field: str, raw: str, reason: str) -> None:
    connection.execute(
        text(
            """
            INSERT INTO core.arch_temps_ambiguities (object_kind, object_id, field_name, raw_value, reason)
            VALUES (:kind, :object_id, :field, :raw, :reason)
            """
        ),
        {"kind": kind, "object_id": int(object_id), "field": field, "raw": raw, "reason": reason},
    )


def _convert_period(connection, kind: str, object_id: int, field: str, raw: object):
    from app.services.temporal_parse import parse_clock, parse_period

    parsed = parse_period(raw)
    if parsed["ambiguous"]:
        _record_ambiguity(connection, kind, object_id, field, parsed["raw"], "periode_ambigue")
        return None, None
    clock = parse_clock(raw)
    if parsed["raw"] and parsed["start"] is None and clock is None and field.startswith("heure"):
        _record_ambiguity(connection, kind, object_id, field, parsed["raw"], "heure_ambigue")
    return parsed["start"], parsed["end"]


def _convert_clock(connection, kind: str, object_id: int, field: str, raw: object):
    from app.services.temporal_parse import parse_clock, parse_period

    text_value = "" if raw is None else str(raw).strip()
    if not text_value:
        return None
    parsed = parse_clock(text_value)
    if parsed is None:
        _record_ambiguity(connection, kind, object_id, field, text_value, "heure_ambigue")
        return None
    return parsed


def _json_object(raw: object) -> dict:
    import json

    if isinstance(raw, dict):
        return raw
    try:
        payload = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _transfer(connection) -> None:
    if _column_exists(connection, "interventions", "date_intervention"):
        rows = connection.execute(
            text("SELECT id, date_intervention, date_fin, heure_debut, heure_fin FROM core.interventions")
        ).fetchall()
        for row in rows:
            start, end = _convert_period(connection, "intervention", row[0], "date_intervention", row[1])
            finish, finish_end = _convert_period(connection, "intervention", row[0], "date_fin", row[2])
            if end and not finish:
                finish = end
            elif finish_end and not finish:
                finish = finish_end
            connection.execute(
                text(
                    """
                    UPDATE core.interventions SET
                        date_debut_prevue = :start,
                        date_fin_prevue = :finish,
                        heure_debut_prevue = :heure_debut,
                        heure_fin_prevue = :heure_fin
                    WHERE id = :id
                    """
                ),
                {
                    "id": int(row[0]),
                    "start": start,
                    "finish": finish,
                    "heure_debut": _convert_clock(connection, "intervention", row[0], "heure_debut", row[3]),
                    "heure_fin": _convert_clock(connection, "intervention", row[0], "heure_fin", row[4]),
                },
            )

    feuille_has_date = _column_exists(connection, "feuilles_terrain", "date_feuille")
    pmt_has_prevue = _column_exists(connection, "pmt_fiche", "date_prevue")
    feuilles = connection.execute(
        text("SELECT id, date_feuille, resultats_json, code_feuille FROM core.feuilles_terrain")
        if feuille_has_date
        else text("SELECT id, NULL, resultats_json, code_feuille FROM core.feuilles_terrain")
    ).fetchall()
    for row in feuilles:
        payload = _json_object(row[2])
        preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        planned_start_raw = preparation.get("date_prevue")
        planned_end_raw = preparation.get("date_fin_prevue")
        planned_hd = preparation.get("heure_debut")
        planned_hf = preparation.get("heure_fin")
        if pmt_has_prevue and str(row[3] or "").upper() == "PMT":
            fiche = connection.execute(
                text(
                    """
                    SELECT date_prevue, date_fin_prevue, heure_debut, heure_fin
                    FROM core.pmt_fiche WHERE feuille_id = :id
                    """
                ),
                {"id": int(row[0])},
            ).fetchone()
            if fiche:
                planned_start_raw = planned_start_raw or fiche[0]
                planned_end_raw = planned_end_raw or fiche[1]
                planned_hd = planned_hd or fiche[2]
                planned_hf = planned_hf or fiche[3]
        real_raw = row[1] or meta.get("date_essai") or payload.get("date_essai")
        real_start, real_end = _convert_period(connection, "feuille", row[0], "date_feuille", real_raw)
        planned_start, planned_end_from_start = _convert_period(
            connection, "feuille", row[0], "date_prevue", planned_start_raw
        )
        planned_end, planned_end_extra = _convert_period(
            connection, "feuille", row[0], "date_fin_prevue", planned_end_raw
        )
        connection.execute(
            text(
                """
                UPDATE core.feuilles_terrain SET
                    date_debut_prevue = :planned_start,
                    date_fin_prevue = :planned_end,
                    heure_debut_prevue = :planned_hd,
                    heure_fin_prevue = :planned_hf,
                    date_debut_reelle = :real_start,
                    date_fin_reelle = :real_end
                WHERE id = :id
                """
            ),
            {
                "id": int(row[0]),
                "planned_start": planned_start,
                "planned_end": planned_end or planned_end_from_start or planned_end_extra,
                "planned_hd": _convert_clock(connection, "feuille", row[0], "heure_debut", planned_hd),
                "planned_hf": _convert_clock(connection, "feuille", row[0], "heure_fin", planned_hf),
                "real_start": real_start,
                "real_end": real_end,
            },
        )

    essai_has_debut = _column_exists(connection, "essais", "date_debut")
    essais = connection.execute(
        text("SELECT id, date_debut, date_fin, resultats FROM core.essais")
        if essai_has_debut
        else text("SELECT id, NULL, NULL, resultats FROM core.essais")
    ).fetchall()
    for row in essais:
        payload = _json_object(row[3])
        preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
        real_start, real_end_from_start = _convert_period(connection, "essai", row[0], "date_debut", row[1])
        real_end, real_end_extra = _convert_period(connection, "essai", row[0], "date_fin", row[2])
        planned_start, planned_end_from_start = _convert_period(
            connection, "essai", row[0], "date_prevue", preparation.get("date_prevue")
        )
        planned_end, planned_end_extra = _convert_period(
            connection, "essai", row[0], "date_fin_prevue", preparation.get("date_fin_prevue")
        )
        connection.execute(
            text(
                """
                UPDATE core.essais SET
                    date_debut_prevue = :planned_start,
                    date_fin_prevue = :planned_end,
                    heure_debut_prevue = :planned_hd,
                    heure_fin_prevue = :planned_hf,
                    date_debut_reelle = :real_start,
                    date_fin_reelle = :real_end
                WHERE id = :id
                """
            ),
            {
                "id": int(row[0]),
                "planned_start": planned_start,
                "planned_end": planned_end or planned_end_from_start or planned_end_extra,
                "planned_hd": _convert_clock(connection, "essai", row[0], "heure_debut", preparation.get("heure_debut")),
                "planned_hf": _convert_clock(connection, "essai", row[0], "heure_fin", preparation.get("heure_fin")),
                "real_start": real_start,
                "real_end": real_end or real_end_from_start or real_end_extra,
            },
        )


def upgrade() -> None:
    connection = op.get_bind()
    for statement in ADD_STATEMENTS:
        op.execute(statement)
    _transfer(connection)
    op.execute("DROP VIEW IF EXISTS core.vw_intervention_creation_candidates")
    for statement in DROP_STATEMENTS:
        op.execute(statement)
    op.execute(
        """
        CREATE OR REPLACE VIEW core.vw_intervention_creation_candidates AS
        SELECT
            'prelevement' AS candidate_type,
            p.id AS candidate_id,
            p.reference AS reference,
            p.demande_id AS demande_id,
            p.date_prelevement AS candidate_date,
            p.zone AS zone,
            p.technicien AS technicien,
            p.finalite AS finalite,
            p.notes AS notes,
            (
                SELECT COUNT(i.id)
                FROM core.interventions AS i
                WHERE i.prelevement_id = p.id
            ) AS source_count
        FROM core.prelevements AS p
        WHERE p.intervention_reelle_id IS NULL
        UNION ALL
        SELECT
            'raw_intervention' AS candidate_type,
            i.id AS candidate_id,
            i.reference AS reference,
            i.demande_id AS demande_id,
            i.date_debut_prevue::text AS candidate_date,
            COALESCE(
                CASE
                    WHEN i.observations IS NOT NULL
                     AND btrim(i.observations) <> ''
                     AND pg_input_is_valid(i.observations, 'jsonb')
                    THEN i.observations::jsonb ->> 'zone_intervention'
                    ELSE NULL
                END,
                ''
            ) AS zone,
            i.technicien AS technicien,
            COALESCE(
                CASE
                    WHEN i.observations IS NOT NULL
                     AND btrim(i.observations) <> ''
                     AND pg_input_is_valid(i.observations, 'jsonb')
                    THEN i.observations::jsonb ->> 'finalite_intervention'
                    ELSE NULL
                END,
                ''
            ) AS finalite,
            i.tri_comment AS notes,
            1 AS source_count
        FROM core.interventions AS i
        WHERE i.nature_reelle IN ('Essai terrain', 'Sondage', 'Intervention')
          AND COALESCE(i.intervention_reelle_id, 0) = 0
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait le socle temporel commun. "
        "Restaurer la sauvegarde locale."
    )
