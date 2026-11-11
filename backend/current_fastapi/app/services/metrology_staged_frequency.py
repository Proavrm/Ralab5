"""Fréquence évolutive 1 / an => 2 ans.

La phase initiale dure 12 mois. La phase nominale dure 24 mois.
Le passage n'est jamais déduit du temps, du nombre de contrôles
ou d'un résultat. Seule une validation explicite le fait.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from app.services.equipment_usability import VERDICT_BLOCKED, summarize_status_rows
from app.services.metrology_frequency import (
    PHASE_INITIAL,
    PHASE_NOMINAL,
    fold_text,
)
from app.services.metrology_status import add_months, list_status, now_iso
from app.services.metrology_template_link import (
    MANUAL_DAMES,
    AUTOMATIC_DAMES,
    _manual_dame_notes,
    surcharge_confirmed,
)

SOURCE_TEXT = "1 / an => 2 ans"
CONTROL_TYPE = "Vérification"
MODE = "Interne"
FREQUENCY_MODE = "staged_calendar"
TRANSITION_MODE = "manual"
INITIAL_MONTHS = 12
NOMINAL_MONTHS = 24
DECISION_ACTOR = "reprise planning source"
DECISION_REASON = (
    "Planning 0034 : contrôle interne 2025, prochain contrôle interne 2027. "
    "La fréquence source 1 / an => 2 ans se lit comme une phase initiale annuelle, "
    "puis une phase biennale. Le passage reste manuel. "
    "Le parc déjà suivi démarre en phase biennale."
)
METROLOGY_REFERENCE = "Classeur de maîtrise — contrôle / vérification internes"
AUV_LABS = {"AUV", "PDC"}

FAMILIES = (
    {
        "catalog": "dame_proctor",
        "equipment_type": "Dame de compactage",
        "selection": "manual_dames",
        "expected": 6,
    },
    {
        "catalog": "plateau_gonflement",
        "equipment_type": "Plateau de gonflement",
        "selection": "type",
        "expected": 12,
    },
    {
        "catalog": "regle_araser",
        "equipment_type": "Règle à araser",
        "selection": "type",
        "expected": 5,
    },
    {
        "catalog": "disque_cbr",
        "equipment_type": "Disque d'espacement",
        "selection": "type",
        "expected": 7,
    },
    {
        "catalog": "anneau_surcharge",
        "equipment_type": "Anneau de surcharge",
        "selection": "confirmed_anneaux",
        "expected": 32,
    },
)

_SCHEMA = """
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


class StagedFrequencyError(Exception):
    pass


def new_batch_code(moment: datetime | None = None) -> str:
    current = moment or datetime.now()
    return "staged-frequency-" + current.strftime("%Y%m%dT%H%M%S")


def months_for_phase(phase: str) -> int:
    if phase == PHASE_INITIAL:
        return INITIAL_MONTHS
    if phase == PHASE_NOMINAL:
        return NOMINAL_MONTHS
    raise StagedFrequencyError("Phase inconnue. Valeurs attendues : initiale ou biennale.")


def _ensure(conn) -> None:
    from app.core.db_engine import selected_engine
    from app.core.domain_connection import relation_exists
    from app.services.metrology_migration import _ensure_column

    if selected_engine() == "postgres" and relation_exists(conn, "qualite_metrology_plan_phase"):
        return
    conn.executescript(_SCHEMA)
    for table in ("qualite_metrology_plan", "qualite_metrology_reference"):
        _ensure_column(conn, table, "initial_periodicity_months", "INTEGER")
        _ensure_column(conn, table, "nominal_periodicity_months", "INTEGER")
        _ensure_column(conn, table, "transition_mode", "TEXT")
    _ensure_column(conn, "qualite_metrology_plan", "frequency_phase", "TEXT")


def _template(conn, catalog_key: str):
    row = conn.execute(
        """SELECT * FROM qualite_metrology_check_template
           WHERE catalog_key = ? AND active = 1 AND review_status = 'valide' AND version = 1""",
        [catalog_key],
    ).fetchone()
    if row is None:
        raise StagedFrequencyError(f"Modèle validé version 1 introuvable : {catalog_key}")
    return row


def _of_type(conn, equipment_type: str) -> list:
    return conn.execute(
        """SELECT id, code, equipment_type, notes, labo_code, status, metrology_required
           FROM qualite_equipment WHERE equipment_type = ? ORDER BY code, id""",
        [equipment_type],
    ).fetchall()


def _by_codes(conn, codes) -> dict:
    marks = ",".join("?" for _ in codes)
    rows = conn.execute(
        f"""SELECT id, code, equipment_type, notes, labo_code, status, metrology_required
            FROM qualite_equipment WHERE code IN ({marks})""",
        list(codes),
    ).fetchall()
    return {str(row["code"]): row for row in rows}


def _targets(conn, family: dict, *, live_gate: bool) -> list:
    if family["selection"] == "manual_dames":
        found = _by_codes(conn, MANUAL_DAMES + AUTOMATIC_DAMES)
        if live_gate and set(found) != set(MANUAL_DAMES + AUTOMATIC_DAMES):
            raise StagedFrequencyError("Les dix dames de compactage attendues ne sont pas toutes présentes.")
        chosen = []
        for code in MANUAL_DAMES:
            row = found.get(code)
            if row is None:
                continue
            if str(row["equipment_type"] or "") != "Dame de compactage" or not _manual_dame_notes(row["notes"]):
                raise StagedFrequencyError(f"{code} n'est pas une dame manuelle de compactage.")
            chosen.append(row)
        for code in AUTOMATIC_DAMES:
            row = found.get(code)
            if row is not None and "auto" not in fold_text(row["notes"]):
                raise StagedFrequencyError(f"{code} devrait rester une dame automatique, hors de ce plan.")
        return chosen
    if family["selection"] == "confirmed_anneaux":
        rows = _of_type(conn, family["equipment_type"])
        chosen = [row for row in rows if surcharge_confirmed(row["notes"])]
        if live_gate and (len(rows) != family["expected"] or len(chosen) != family["expected"]):
            raise StagedFrequencyError(
                f"Anneaux confirmés 2,3 kg : {len(chosen)} sur {len(rows)}, {family['expected']} attendus."
            )
        return chosen
    rows = _of_type(conn, family["equipment_type"])
    if live_gate and len(rows) != family["expected"]:
        raise StagedFrequencyError(
            f"{family['equipment_type']} : {len(rows)} matériels, {family['expected']} attendus."
        )
    return rows


def _reject_auv(rows) -> None:
    foreign = [
        f"{row['code']} ({row['labo_code']})"
        for row in rows
        if str(row["labo_code"] or "").strip().upper() in AUV_LABS
    ]
    if foreign:
        raise StagedFrequencyError("Périmètre AUV exclu : " + ", ".join(foreign))


def _verdicts(conn) -> dict[int, str]:
    rows = list_status(conn, include_inactive=True, include_not_applicable=True)
    grouped: dict[int, list] = defaultdict(list)
    for row in rows:
        grouped[int(row["equipment_id"])].append(row)
    verdicts = {}
    for equipment_id, items in grouped.items():
        summary = summarize_status_rows(items)
        if summary:
            verdicts[equipment_id] = summary["verdict"]
    return verdicts


def _log(conn, batch_code: str, kind: str, row_id: int, moment: str, previous: str | None = None) -> None:
    conn.execute(
        """INSERT INTO qualite_metrology_staged_batch
           (batch_id, kind, row_id, previous_value, applied_on) VALUES (?,?,?,?,?)""",
        [batch_code, kind, int(row_id), previous, moment],
    )


def _ensure_rule(conn, family: dict, template_id: int, batch_code: str, moment: str) -> tuple[int, bool]:
    existing = conn.execute(
        """SELECT id FROM qualite_metrology_reference
           WHERE equipment_type = ? AND control_type = ? AND frequency_mode = ? AND active = 1
           ORDER BY id""",
        [family["equipment_type"], CONTROL_TYPE, FREQUENCY_MODE],
    ).fetchone()
    if existing:
        return int(existing["id"]), False
    cursor = conn.execute(
        """INSERT INTO qualite_metrology_reference (
               equipment_type, control_type, mode, active, frequency_text, frequency_mode,
               initial_periodicity_months, nominal_periodicity_months, transition_mode,
               metrology_reference, check_template_id, needs_validation, validation_note,
               created_at, updated_at
           ) VALUES (?,?,?,1,?,?,?,?,?,?,?,0,?,?,?)""",
        [
            family["equipment_type"], CONTROL_TYPE, MODE, SOURCE_TEXT, FREQUENCY_MODE,
            INITIAL_MONTHS, NOMINAL_MONTHS, TRANSITION_MODE,
            METROLOGY_REFERENCE, int(template_id),
            "Phase initiale 12 mois, phase nominale 24 mois. Le passage est manuel.",
            moment, moment,
        ],
    )
    rule_id = int(cursor.lastrowid)
    _log(conn, batch_code, "reference", rule_id, moment)
    return rule_id, True


def _equivalent_plan(conn, equipment_id: int, template_id: int):
    return conn.execute(
        """SELECT id FROM qualite_metrology_plan
           WHERE equipment_id = ? AND active = 1 AND control_type = ? AND mode = ?
             AND frequency_mode = ? AND check_template_id = ?""",
        [int(equipment_id), CONTROL_TYPE, MODE, FREQUENCY_MODE, int(template_id)],
    ).fetchone()


def _record_phase(
    conn,
    *,
    plan_id: int,
    previous_phase: str | None,
    new_phase: str,
    previous_months: int | None,
    new_months: int,
    moment: str,
    changed_by: str,
    reason: str,
    batch_code: str | None,
) -> int:
    cursor = conn.execute(
        """INSERT INTO qualite_metrology_plan_phase (
               plan_id, previous_phase, new_phase, previous_periodicity_months,
               new_periodicity_months, changed_on, changed_by, reason, batch_id
           ) VALUES (?,?,?,?,?,?,?,?,?)""",
        [
            int(plan_id), previous_phase, new_phase, previous_months, new_months,
            moment, changed_by, reason, batch_code,
        ],
    )
    return int(cursor.lastrowid)


def _recalculate_open_due(conn, plan_id: int, months: int, moment: str) -> bool:
    """Recalcule l'échéance future de la dernière opération calculée.

    Une échéance issue d'une source ou saisie manuellement reste en place.
    Les opérations plus anciennes ne sont pas réécrites.
    """
    latest = conn.execute(
        """SELECT id, performed_on, due_date_overridden, due_origin
           FROM qualite_metrology
           WHERE metrology_plan_id = ?
           ORDER BY CASE WHEN performed_on IS NULL OR trim(performed_on) = '' THEN 1 ELSE 0 END,
                    performed_on DESC, id DESC
           LIMIT 1""",
        [int(plan_id)],
    ).fetchone()
    if latest is None:
        return False
    if int(latest["due_date_overridden"] or 0):
        return False
    if str(latest["due_origin"] or "").strip() == "source":
        return False
    performed = str(latest["performed_on"] or "").strip()
    if not performed:
        return False
    due = add_months(performed, months)
    if not due:
        return False
    conn.execute(
        "UPDATE qualite_metrology SET valid_until = ?, updated_at = ? WHERE id = ?",
        [due, moment, int(latest["id"])],
    )
    return True


def change_plan_phase(
    conn,
    plan_id: int,
    phase: str,
    reason: str,
    changed_by: str,
    *,
    commit: bool = True,
) -> dict:
    """Passe un plan évolutif d'une phase à l'autre. Le motif est obligatoire."""
    _ensure(conn)
    motive = str(reason or "").strip()
    actor = str(changed_by or "").strip()
    if not motive:
        raise StagedFrequencyError("Le changement de phase exige un motif.")
    if not actor:
        raise StagedFrequencyError("Le changement de phase exige un utilisateur identifié.")
    target = phase if phase in {PHASE_INITIAL, PHASE_NOMINAL} else {
        "initiale": PHASE_INITIAL,
        "biennale": PHASE_NOMINAL,
    }.get(fold_text(phase))
    if target not in {PHASE_INITIAL, PHASE_NOMINAL}:
        raise StagedFrequencyError("Phase inconnue. Valeurs attendues : initiale ou biennale.")
    plan = conn.execute("SELECT * FROM qualite_metrology_plan WHERE id = ?", [int(plan_id)]).fetchone()
    if plan is None:
        raise StagedFrequencyError("Règle métrologique introuvable.")
    if str(plan["frequency_mode"] or "") != FREQUENCY_MODE:
        raise StagedFrequencyError("Cette règle n'a pas une fréquence évolutive.")
    current = str(plan["frequency_phase"] or "")
    if current == target:
        raise StagedFrequencyError("Le plan est déjà dans cette phase.")
    months = months_for_phase(target)
    moment = now_iso()
    try:
        conn.execute(
            """UPDATE qualite_metrology_plan
               SET frequency_phase = ?, periodicity_months = ?, updated_at = ?
               WHERE id = ?""",
            [target, months, moment, int(plan_id)],
        )
        phase_id = _record_phase(
            conn,
            plan_id=int(plan_id),
            previous_phase=current or None,
            new_phase=target,
            previous_months=plan["periodicity_months"],
            new_months=months,
            moment=moment,
            changed_by=actor,
            reason=motive,
            batch_code=None,
        )
        recalculated = _recalculate_open_due(conn, int(plan_id), months, moment)
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "plan_id": int(plan_id),
        "previous_phase": current,
        "phase": target,
        "periodicity_months": months,
        "phase_log_id": phase_id,
        "due_recalculated": recalculated,
    }


def apply_staged_plans(conn, *, batch_code: str, live_gate: bool = False) -> dict:
    """Crée les plans biennaux des correspondances certaines. Idempotent."""
    _ensure(conn)
    moment = now_iso()
    prepared = []
    for family in FAMILIES:
        template = _template(conn, family["catalog"])
        chosen = _targets(conn, family, live_gate=live_gate)
        prepared.append((family, template, chosen))
    selected = [row for _family, _template_row, rows in prepared for row in rows]
    _reject_auv(selected)
    if live_gate and len(selected) != 62:
        raise StagedFrequencyError(f"{len(selected)} matériels sélectionnés, 62 attendus.")

    before = _verdicts(conn)
    selected_ids = {int(row["id"]) for row in selected}
    usable_ids = [item for item in selected_ids if before.get(item) != VERDICT_BLOCKED]
    blocked_ids = [item for item in selected_ids if before.get(item) == VERDICT_BLOCKED]
    equipment_before = {
        int(row["id"]): (row["code"], row["equipment_type"], row["status"], row["notes"], row["labo_code"])
        for row in conn.execute(
            "SELECT id, code, equipment_type, status, notes, labo_code FROM qualite_equipment"
        )
    }
    plans_before = {
        int(row["id"]): tuple(row)
        for row in conn.execute(
            """SELECT id, equipment_id, control_type, mode, periodicity_months, frequency_mode,
                      frequency_phase, check_template_id, active
               FROM qualite_metrology_plan"""
        )
    }
    operations_before = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM qualite_metrology").fetchone()
    watched_before = _watched_counts(conn)

    created_plans = 0
    already_plans = 0
    created_rules = 0
    by_family = {}
    try:
        for family, template, chosen in prepared:
            rule_id, rule_created = _ensure_rule(conn, family, int(template["id"]), batch_code, moment)
            if rule_created:
                created_rules += 1
            made = 0
            for row in chosen:
                present = _equivalent_plan(conn, int(row["id"]), int(template["id"]))
                if present:
                    already_plans += 1
                    continue
                cursor = conn.execute(
                    """INSERT INTO qualite_metrology_plan (
                           equipment_id, control_type, periodicity_months, mode, reference, active,
                           reference_rule_id, frequency_text, frequency_mode,
                           initial_periodicity_months, nominal_periodicity_months, transition_mode,
                           frequency_phase, metrology_reference, check_template_id,
                           needs_validation, created_at, updated_at
                       ) VALUES (?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,0,?,?)""",
                    [
                        int(row["id"]), CONTROL_TYPE, NOMINAL_MONTHS, MODE, METROLOGY_REFERENCE,
                        rule_id, SOURCE_TEXT, FREQUENCY_MODE,
                        INITIAL_MONTHS, NOMINAL_MONTHS, TRANSITION_MODE,
                        PHASE_NOMINAL, METROLOGY_REFERENCE, int(template["id"]),
                        moment, moment,
                    ],
                )
                plan_id = int(cursor.lastrowid)
                _log(conn, batch_code, "plan", plan_id, moment)
                phase_id = _record_phase(
                    conn,
                    plan_id=plan_id,
                    previous_phase=None,
                    new_phase=PHASE_NOMINAL,
                    previous_months=None,
                    new_months=NOMINAL_MONTHS,
                    moment=moment,
                    changed_by=DECISION_ACTOR,
                    reason=DECISION_REASON,
                    batch_code=batch_code,
                )
                _log(conn, batch_code, "phase", phase_id, moment)
                required = int(row["metrology_required"] or 0)
                if required == 0:
                    conn.execute(
                        "UPDATE qualite_equipment SET metrology_required = 1 WHERE id = ?",
                        [int(row["id"])],
                    )
                    _log(conn, batch_code, "requirement", int(row["id"]), moment, "0")
                created_plans += 1
                made += 1
            by_family[family["equipment_type"]] = {
                "targets": len(chosen),
                "created": made,
            }
        if live_gate and created_plans + already_plans != 62:
            raise StagedFrequencyError(
                f"Plans évolutifs : {created_plans} créés, {already_plans} déjà présents."
            )
        after = _verdicts(conn)
        newly_blocked = sorted(
            equipment_id
            for equipment_id, verdict in before.items()
            if verdict != VERDICT_BLOCKED and after.get(equipment_id) == VERDICT_BLOCKED
        )
        outside = [item for item in newly_blocked if item not in selected_ids]
        if outside:
            raise StagedFrequencyError(
                "Des matériels hors périmètre deviendraient non utilisables : "
                + ", ".join(str(item) for item in outside)
            )
        equipment_after = {
            int(row["id"]): (row["code"], row["equipment_type"], row["status"], row["notes"], row["labo_code"])
            for row in conn.execute(
                "SELECT id, code, equipment_type, status, notes, labo_code FROM qualite_equipment"
            )
        }
        if equipment_after != equipment_before:
            raise StagedFrequencyError("Un matériel a été modifié en dehors du suivi métrologique.")
        operations_after = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM qualite_metrology").fetchone()
        if tuple(operations_after) != tuple(operations_before):
            raise StagedFrequencyError("Des opérations métrologiques ont été modifiées.")
        if _watched_counts(conn) != watched_before:
            raise StagedFrequencyError("Des essais ou des sessions ont été modifiés.")
        plans_after = {
            int(row["id"]): tuple(row)
            for row in conn.execute(
                """SELECT id, equipment_id, control_type, mode, periodicity_months, frequency_mode,
                          frequency_phase, check_template_id, active
                   FROM qualite_metrology_plan"""
            )
        }
        for plan_id, signature in plans_before.items():
            if plans_after.get(plan_id) != signature:
                raise StagedFrequencyError(f"Le plan {plan_id} a été modifié.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "plans_created": created_plans,
        "plans_already": already_plans,
        "rules_created": created_rules,
        "by_family": by_family,
        "usable_before": len(usable_ids),
        "blocked_before": len(blocked_ids),
        "newly_blocked": len(newly_blocked),
        "usable_after": sum(1 for item in selected_ids if after.get(item) != VERDICT_BLOCKED),
        "blocked_after": sum(1 for item in selected_ids if after.get(item) == VERDICT_BLOCKED),
    }


def rollback_staged_batch(conn, batch_code: str, *, rolled_on: str | None = None) -> dict:
    """Retire les plans, règles et obligations créés par ce lot.

    Les correspondances de modèles de la phase précédente restent en place.
    """
    _ensure(conn)
    moment = rolled_on or now_iso()
    rows = conn.execute(
        """SELECT id, kind, row_id, previous_value, rolled_back_on
           FROM qualite_metrology_staged_batch
           WHERE batch_id = ?
           ORDER BY CASE kind
               WHEN 'plan' THEN 0
               WHEN 'phase' THEN 1
               WHEN 'reference' THEN 2
               ELSE 3
           END, id""",
        [batch_code],
    ).fetchall()
    if not rows:
        raise StagedFrequencyError(f"Lot introuvable : {batch_code}")
    pending = [row for row in rows if not str(row["rolled_back_on"] or "").strip()]
    if not pending:
        return {
            "batch": batch_code,
            "deleted_plans": 0,
            "deleted_rules": 0,
            "restored_requirements": 0,
            "already_rolled_back": True,
        }
    deleted_plans = 0
    deleted_rules = 0
    restored = 0
    try:
        for row in pending:
            kind = row["kind"]
            if kind == "plan":
                _delete_created_plan(conn, int(row["row_id"]))
                deleted_plans += 1
            elif kind == "phase":
                conn.execute("DELETE FROM qualite_metrology_plan_phase WHERE id = ?", [int(row["row_id"])])
            elif kind == "reference":
                used = conn.execute(
                    "SELECT COUNT(*) FROM qualite_metrology_plan WHERE reference_rule_id = ?",
                    [int(row["row_id"])],
                ).fetchone()[0]
                if int(used) == 0:
                    conn.execute("DELETE FROM qualite_metrology_reference WHERE id = ?", [int(row["row_id"])])
                    deleted_rules += 1
            elif kind == "requirement":
                conn.execute(
                    "UPDATE qualite_equipment SET metrology_required = ? WHERE id = ?",
                    [int(row["previous_value"] or 0), int(row["row_id"])],
                )
                restored += 1
            else:
                raise StagedFrequencyError(f"Journal de lot inconnu : {kind}")
            conn.execute(
                "UPDATE qualite_metrology_staged_batch SET rolled_back_on = ? WHERE id = ?",
                [moment, int(row["id"])],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "deleted_plans": deleted_plans,
        "deleted_rules": deleted_rules,
        "restored_requirements": restored,
        "already_rolled_back": False,
    }


def _delete_created_plan(conn, plan_id: int) -> None:
    plan = conn.execute(
        """SELECT id, control_type, mode, frequency_mode, frequency_text
           FROM qualite_metrology_plan WHERE id = ?""",
        [plan_id],
    ).fetchone()
    if plan is None:
        return
    if (
        str(plan["control_type"] or "") != CONTROL_TYPE
        or str(plan["mode"] or "") != MODE
        or str(plan["frequency_mode"] or "") != FREQUENCY_MODE
        or str(plan["frequency_text"] or "") != SOURCE_TEXT
    ):
        raise StagedFrequencyError(f"Le plan {plan_id} n'a pas la signature de cette phase.")
    operations = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology WHERE metrology_plan_id = ?",
        [plan_id],
    ).fetchone()[0]
    sessions = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_check_session WHERE metrology_plan_id = ?",
        [plan_id],
    ).fetchone()[0]
    if int(operations) or int(sessions):
        raise StagedFrequencyError(f"Le plan {plan_id} porte déjà une opération ou une session.")
    conn.execute("DELETE FROM qualite_metrology_plan_phase WHERE plan_id = ?", [plan_id])
    conn.execute("DELETE FROM qualite_metrology_plan WHERE id = ?", [plan_id])


def _watched_counts(conn) -> dict[str, int]:
    names = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    watched = [
        name
        for name in names
        if "essai" in name.lower() or "feuille" in name.lower() or name == "qualite_metrology_check_session"
    ]
    return {name: int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]) for name in watched}
