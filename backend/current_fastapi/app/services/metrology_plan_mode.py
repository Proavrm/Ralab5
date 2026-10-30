"""Modes certains des plans. N'importe aucune opération historique.

La correspondance de type est exacte, plus les deux alias tamis validés.
Un plan Vérification prend le mode Interne lorsque la source dit
Vérification interne. Le type de contrôle n'est pas réécrit.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Optional

from app.core.database import _ensure_column, connect_db, get_db_path
from app.services.equipment_inventory_reprise import apply_equipment_reprise_schema, inventory_path
from app.services.metrology_frequency import fold_text
from app.services.metrology_reference_import import preview_workbook

EXPECTED_CLASSES = {
    "Externe certain": 145,
    "Interne certain": 38,
    "Mixte certain": 0,
    "À valider": 132,
}
TOILE = "Tamis toile métallique"
TOLE = "Tamis tôle perforée"
ALIAS_GROUPS = (
    frozenset({
        "tamis toile metallique",
        "tamis en toile metallique (maille tissee)",
        "tamis en toile metallique",
    }),
    frozenset({
        "tamis tole perforee",
        "tamis en tole perforee",
    }),
)


class PlanModePreviewError(RuntimeError):
    """Le parc ne correspond plus à la prévisualisation validée."""


def same_type(left, right) -> bool:
    first, second = fold_text(left), fold_text(right)
    if not first or not second:
        return False
    if first == second:
        return True
    return any(first in group and second in group for group in ALIAS_GROUPS)


def _canonical_mode(value) -> str:
    folded = fold_text(value)
    if folded == "interne":
        return "Interne"
    if folded == "externe":
        return "Externe"
    if folded == "mixte":
        return "Mixte"
    return ""


def mode_vote(plan_control, rule) -> str:
    plan_fold = fold_text(plan_control)
    rule_fold = fold_text(rule.get("control_type"))
    mode = _canonical_mode(rule.get("mode"))
    if "etalonnage" in plan_fold:
        if "etalonnage" not in rule_fold:
            return ""
        return mode
    if plan_fold == "verification":
        if rule_fold == "verification interne":
            if mode and mode != "Interne":
                return "conflit"
            return "Interne"
        if rule_fold == "verification" and mode:
            return mode
        return ""
    if rule_fold == plan_fold and mode:
        return mode
    return ""


def _collect(plan, rules, origin):
    found = []
    for rule in rules:
        if not same_type(plan["equipment_type"], rule.get("equipment_type")):
            continue
        choice = mode_vote(plan["control_type"], rule)
        if choice:
            found.append({
                "mode": choice,
                "origin": origin,
                "source_type": rule.get("equipment_type") or "",
                "source_control": rule.get("control_type") or "",
                "source_sheet": rule.get("source_sheet") or "",
            })
    return found


def _classify(votes):
    modes = {item["mode"] for item in votes}
    if not votes:
        return "À valider", None
    if "conflit" in modes or len(modes) != 1:
        return "À valider", votes[0]
    mode = next(iter(modes))
    if mode == "Interne":
        return "Interne certain", votes[0]
    if mode == "Externe":
        return "Externe certain", votes[0]
    if mode == "Mixte":
        return "Mixte certain", votes[0]
    return "À valider", votes[0]


def _maitrise_path():
    folder = inventory_path().parent
    return next(path for path in folder.iterdir() if "tableau" in path.name.lower())


def preview_certain_modes(conn) -> dict:
    equipment = [dict(row) for row in conn.execute(
        "SELECT id, code, equipment_type FROM qualite_equipment"
    )]
    plans = [dict(row) for row in conn.execute(
        """SELECT id, equipment_id, control_type, mode, periodicity_months, active
           FROM qualite_metrology_plan"""
    )]
    by_id = {int(item["id"]): item for item in equipment}
    for plan in plans:
        item = by_id[int(plan["equipment_id"])]
        plan["equipment_type"] = item["equipment_type"] or ""
        plan["code"] = item["code"] or ""
    suivi = inventory_path()
    maitrise = _maitrise_path()
    dst = preview_workbook(suivi, equipment, plans)["rules"]
    mastery = preview_workbook(maitrise, equipment, plans)["rules"]
    layers = (
        ("Intervalles DST", dst, suivi.name),
        ("Classeur de maîtrise", mastery, maitrise.name),
    )
    classes = Counter()
    changes = []
    for plan in plans:
        label = "À valider"
        vote = None
        source_file = ""
        for origin, rules, filename in layers:
            votes = _collect(plan, rules, origin)
            if not votes:
                continue
            label, vote = _classify(votes)
            source_file = filename
            break
        classes[label] += 1
        if label not in {"Externe certain", "Interne certain", "Mixte certain"}:
            continue
        new_mode = {"Externe certain": "Externe", "Interne certain": "Interne", "Mixte certain": "Mixte"}[label]
        old_months = plan["periodicity_months"]
        new_months = old_months
        if plan["equipment_type"] == TOLE and fold_text(plan["control_type"]) == "etalonnage":
            new_months = 24
        changes.append({
            "plan_id": int(plan["id"]),
            "equipment_id": int(plan["equipment_id"]),
            "code": plan["code"],
            "equipment_type": plan["equipment_type"],
            "control_type": plan["control_type"] or "",
            "old_mode": str(plan["mode"] or ""),
            "new_mode": new_mode,
            "old_months": old_months,
            "new_months": new_months,
            "source_file": source_file,
            "source_sheet": (vote or {}).get("source_sheet") or "",
            "suggestion": f"{(vote or {}).get('source_type')} · {(vote or {}).get('source_control')}",
            "label": label,
        })
    return {
        "plans": len(plans),
        "classes": {name: classes.get(name, 0) for name in EXPECTED_CLASSES},
        "changes": changes,
    }


def assert_validated_preview(preview: dict) -> None:
    if preview["plans"] != 315 or preview["classes"] != EXPECTED_CLASSES:
        raise PlanModePreviewError(
            f"Prévisualisation différente de la phase validée : {preview['classes']} sur {preview['plans']} plans."
        )
    changes = preview["changes"]
    if len(changes) != 183:
        raise PlanModePreviewError(f"{len(changes)} plans certains, 183 attendus.")
    if any(str(item["old_mode"]).strip() for item in changes):
        raise PlanModePreviewError("Un plan certain a déjà un mode.")
    toile = [item for item in changes if item["equipment_type"] == TOILE]
    tole = [item for item in changes if item["equipment_type"] == TOLE]
    balances = [
        item for item in changes
        if item["equipment_type"] == "Balance" and item["control_type"] == "Vérification"
    ]
    if len(toile) != 116 or any(item["new_mode"] != "Externe" or item["old_months"] != 12 or item["new_months"] != 12 for item in toile):
        raise PlanModePreviewError("Les 116 plans de tamis toile ne sont pas tous à 12 mois, en étalonnage externe.")
    if len(tole) != 24 or any(
        item["new_mode"] != "Interne" or item["control_type"] != "Étalonnage" or item["old_months"] != 12 or item["new_months"] != 24
        for item in tole
    ):
        raise PlanModePreviewError("Les 24 plans de tamis tôle ne sont pas tous à corriger de 12 vers 24 mois.")
    if len(balances) != 14 or any(item["new_mode"] != "Interne" or item["old_months"] != item["new_months"] for item in balances):
        raise PlanModePreviewError("Les 14 vérifications de balance ne sont pas un simple changement de mode.")
    other_period = [
        item for item in changes
        if item["equipment_type"] != TOLE and item["old_months"] != item["new_months"]
    ]
    if other_period:
        raise PlanModePreviewError("Une périodicité changerait hors des tamis tôle perforée.")


def apply_certain_modes(conn=None, *, applied_on: Optional[str] = None) -> dict:
    """Écrit les 183 modes certains et les 24 périodicités de tôle. Rien d'autre."""
    own = conn is None
    if own:
        conn = connect_db(get_db_path())
    try:
        preview = preview_certain_modes(conn)
        assert_validated_preview(preview)
        apply_equipment_reprise_schema(conn)
        moment = applied_on or datetime.now().isoformat(timespec="seconds")
        batch = "phase-5.2.3-" + moment.replace("-", "").replace(":", "")
        before = {
            int(row["id"]): (row["control_type"], row["mode"], row["periodicity_months"])
            for row in conn.execute("SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan")
        }
        conn.execute(
            """INSERT INTO qualite_equipment_reprise_batch
               (batch_code, phase, created_on, source_file, site_scope)
               VALUES (?, '5.2.3', ?, ?, 'SP')""",
            [batch, moment, inventory_path().name],
        )
        for change in preview["changes"]:
            conn.execute(
                """UPDATE qualite_metrology_plan
                   SET mode=?, periodicity_months=?, updated_at=?
                   WHERE id=?""",
                [change["new_mode"], change["new_months"], moment, change["plan_id"]],
            )
            conn.execute(
                """INSERT INTO qualite_equipment_reprise_log
                   (equipment_id, equipment_code, field_name, source_file, source_sheet,
                    old_value, new_value, decision, applied_on, batch_id, site_scope, suggestion_rule, match_method)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [
                    change["equipment_id"], change["code"], "mode", change["source_file"], change["source_sheet"],
                    change["old_mode"], change["new_mode"], "mode_certain", moment, batch, "SP",
                    change["suggestion"], change["label"],
                ],
            )
            if change["old_months"] != change["new_months"]:
                conn.execute(
                    """INSERT INTO qualite_equipment_reprise_log
                       (equipment_id, equipment_code, field_name, source_file, source_sheet,
                        old_value, new_value, decision, applied_on, batch_id, site_scope, suggestion_rule, match_method)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    [
                        change["equipment_id"], change["code"], "periodicity_months",
                        change["source_file"], change["source_sheet"],
                        str(change["old_months"]), str(change["new_months"]), "periodicity_source",
                        moment, batch, "SP", change["suggestion"], change["label"],
                    ],
                )
        after = list(conn.execute("SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan"))
        changed_ids = {item["plan_id"] for item in preview["changes"]}
        for row in after:
            previous = before[int(row["id"])]
            if int(row["id"]) not in changed_ids:
                if (row["control_type"], row["mode"], row["periodicity_months"]) != previous:
                    raise PlanModePreviewError("Un plan À valider a été modifié.")
                continue
            if row["control_type"] != previous[0]:
                raise PlanModePreviewError("Le type de contrôle d'un plan a changé.")
        modes = Counter(str(row["mode"] or "") for row in after)
        if modes.get("Externe") != 145 or modes.get("Interne") != 38 or modes.get("") != 132 or modes.get("Mixte"):
            raise PlanModePreviewError(f"Modes après écriture inattendus : {dict(modes)}")
        tole_ids = {item["plan_id"] for item in preview["changes"] if item["equipment_type"] == TOLE}
        tole_months = [row["periodicity_months"] for row in after if int(row["id"]) in tole_ids]
        if len(tole_months) != 24 or any(item != 24 for item in tole_months):
            raise PlanModePreviewError("Les tamis tôle ne sont pas tous à 24 mois.")
        conn.commit()
        return {
            "batch": batch,
            "mode_updates": 183,
            "periodicity_updates": 24,
            "classes": preview["classes"],
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        if own:
            conn.close()


def rollback_plan_batch(conn, batch_code: str, *, rolled_on: Optional[str] = None) -> dict:
    """Restaure les modes et périodicités d'un lot 5.2.3. Ne touche pas aux opérations."""
    _ensure_column(conn, "qualite_equipment_reprise_log", "rolled_back_on", "TEXT")
    moment = rolled_on or datetime.now().isoformat(timespec="seconds")
    rows = conn.execute(
        """SELECT id, equipment_id, field_name, old_value, new_value, rolled_back_on
           FROM qualite_equipment_reprise_log
           WHERE batch_id = ? AND decision IN ('mode_certain', 'periodicity_source')
           ORDER BY id DESC""",
        [batch_code],
    ).fetchall()
    if not rows:
        raise PlanModePreviewError(f"Lot de plans introuvable : {batch_code}")
    pending = [row for row in rows if not str(row["rolled_back_on"] or "").strip()]
    if not pending:
        return {"batch": batch_code, "restored": 0, "already_rolled_back": True}
    restored = []
    try:
        return _restore_plan_rows(conn, batch_code, pending, moment, restored)
    except Exception:
        conn.rollback()
        raise


def _restore_plan_rows(conn, batch_code: str, pending, moment: str, restored: list) -> dict:
    for row in pending:
        equipment_id = int(row["equipment_id"])
        if row["field_name"] == "mode":
            matches = conn.execute(
                """SELECT id FROM qualite_metrology_plan
                   WHERE equipment_id = ? AND COALESCE(mode, '') = ?""",
                [equipment_id, str(row["new_value"] or "")],
            ).fetchall()
            value = str(row["old_value"] or "") or None
            assignment = "mode = ?"
            parameters = [value]
        elif row["field_name"] == "periodicity_months":
            matches = conn.execute(
                """SELECT id FROM qualite_metrology_plan
                   WHERE equipment_id = ? AND periodicity_months = ?""",
                [equipment_id, int(row["new_value"])],
            ).fetchall()
            assignment = "periodicity_months = ?"
            parameters = [int(row["old_value"]) if str(row["old_value"] or "").strip() else None]
        else:
            raise PlanModePreviewError(f"Champ de lot inconnu : {row['field_name']}")
        if len(matches) != 1:
            raise PlanModePreviewError(
                f"Le matériel {equipment_id} n'a pas une seule règle à restaurer pour {row['field_name']}."
            )
        plan_id = int(matches[0]["id"])
        conn.execute(
            f"UPDATE qualite_metrology_plan SET {assignment}, updated_at = ? WHERE id = ?",
            [*parameters, moment, plan_id],
        )
        conn.execute(
            "UPDATE qualite_equipment_reprise_log SET rolled_back_on = ? WHERE id = ?",
            [moment, int(row["id"])],
        )
        restored.append(plan_id)
    conn.commit()
    return {"batch": batch_code, "restored": len(restored), "already_rolled_back": False}
