"""Correspondances explicites entre un modèle de vérification et un matériel.

L'inclusion de libellé n'est pas une preuve. Une correspondance est soit
l'identité exacte du type, soit une ligne de cette table : type entier,
ou matériel identifié.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from app.services.equipment_usability import VERDICT_BLOCKED, summarize_status_rows
from app.services.metrology_control_compatibility import types_match
from app.services.metrology_frequency import fold_text
from app.services.metrology_status import list_status, now_iso

PLATE = "Tamis tôle perforée"
CONTROL_TYPE = "Vérification"
MODE = "Interne"
FREQUENCY_MODE = "calendar"
PERIODICITY_MONTHS = 24
FREQUENCY_TEXT = "2 ans (selon NF EN 932-5)"
SOURCE = "Classeur de maîtrise"
METROLOGY_REFERENCE = "Classeur de maîtrise — tamis ≥ 4 mm, tôles perforées"
METHOD = "Vérification dimensionnelle"
USAGE = "Vérification dimensionnelle des ouvertures et de l'entraxe"
SURCHARGE_NOTE = "demi lune 2,3kg"
AUV_LABS = {"AUV", "PDC"}

TYPE_LINKS = (
    ("plateau_gonflement", "Plateau de gonflement"),
    ("regle_araser", "Règle à araser"),
    ("disque_cbr", "Disque d'espacement"),
    ("tamis_trous", PLATE),
)
MANUAL_DAMES = (
    "RA DN 001",
    "RA DN 002",
    "RA DN 005",
    "RA DM 001",
    "RA DM 002",
    "RA DM 005",
)
AUTOMATIC_DAMES = (
    "RA DN 003",
    "RA DN 004",
    "RA DM 003",
    "RA DM 004",
)
LIVE_TYPE_COUNTS = {
    "Plateau de gonflement": 12,
    "Règle à araser": 5,
    "Disque d'espacement": 7,
    PLATE: 24,
    "Moule CBR": 17,
    "Anneau de surcharge": 32,
}

_SCHEMA = """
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


class TemplateLinkError(Exception):
    pass


def new_batch_code(moment: datetime | None = None) -> str:
    current = moment or datetime.now()
    return "template-link-531-" + current.strftime("%Y%m%dT%H%M%S")


def surcharge_confirmed(notes) -> bool:
    return fold_text(notes) == SURCHARGE_NOTE


def _manual_dame_notes(notes) -> bool:
    folded = fold_text(notes)
    return "manuelle" in folded and "auto" not in folded


def _ensure(conn) -> None:
    conn.executescript(_SCHEMA)


def equipment_accepts_template(conn, equipment_id: int, equipment_type, template) -> bool:
    """Identité de type, ou ligne explicite de type / de matériel."""
    template_id = int(template["id"])
    if types_match(equipment_type, template["equipment_type"]):
        return True
    rows = conn.execute(
        """SELECT equipment_type, equipment_id
           FROM qualite_metrology_template_compatibility
           WHERE template_id = ? AND rolled_back_on IS NULL""",
        [template_id],
    ).fetchall()
    folded = fold_text(equipment_type)
    for row in rows:
        if row["equipment_id"] is not None and int(row["equipment_id"]) == int(equipment_id):
            return True
        if row["equipment_id"] is None and folded and fold_text(row["equipment_type"]) == folded:
            return True
    return False


def plan_offers_template(conn, equipment_id: int, plan, template_id: int) -> bool:
    """Un modèle lié à une règle n'est proposé que depuis cette règle."""
    own = plan["check_template_id"] if "check_template_id" in plan.keys() else None
    if own is not None and str(own).strip() != "":
        return int(own) == int(template_id)
    claimed = conn.execute(
        """SELECT check_template_id FROM qualite_metrology_plan
           WHERE equipment_id = ? AND active = 1 AND id <> ?
             AND check_template_id IS NOT NULL""",
        [int(equipment_id), int(plan["id"])],
    ).fetchall()
    claimed_ids = {int(row["check_template_id"]) for row in claimed}
    return int(template_id) not in claimed_ids


def record_compatibility(
    conn,
    *,
    template_id: int,
    equipment_type: str | None = None,
    equipment_id: int | None = None,
    batch_id: str | None = None,
    applied_on: str | None = None,
) -> int | None:
    """Ajoute une ligne. Retourne None si elle existe déjà."""
    moment = applied_on or now_iso()
    if equipment_id is not None:
        existing = conn.execute(
            """SELECT id FROM qualite_metrology_template_compatibility
               WHERE template_id = ? AND equipment_id = ?""",
            [int(template_id), int(equipment_id)],
        ).fetchone()
    else:
        if not str(equipment_type or "").strip():
            raise TemplateLinkError("Une correspondance de type exige un equipment_type.")
        existing = conn.execute(
            """SELECT id FROM qualite_metrology_template_compatibility
               WHERE template_id = ? AND equipment_id IS NULL AND equipment_type = ?""",
            [int(template_id), equipment_type],
        ).fetchone()
    if existing:
        return None
    cursor = conn.execute(
        """INSERT INTO qualite_metrology_template_compatibility
           (template_id, equipment_type, equipment_id, batch_id, applied_on)
           VALUES (?,?,?,?,?)""",
        [int(template_id), equipment_type, equipment_id, batch_id, moment],
    )
    link_id = int(cursor.lastrowid)
    if batch_id:
        conn.execute(
            """INSERT INTO qualite_metrology_template_link_batch
               (batch_id, kind, row_id, applied_on) VALUES (?,?,?,?)""",
            [batch_id, "compatibility", link_id, moment],
        )
    return link_id


def _template(conn, catalog_key: str):
    row = conn.execute(
        """SELECT * FROM qualite_metrology_check_template
           WHERE catalog_key = ? AND active = 1 AND review_status = 'valide'""",
        [catalog_key],
    ).fetchone()
    if row is None or int(row["version"]) != 1:
        raise TemplateLinkError(f"Modèle validé version 1 introuvable : {catalog_key}")
    return row


def _equipment_of_type(conn, equipment_type: str) -> list:
    return conn.execute(
        """SELECT id, code, equipment_type, notes, labo_code, status, metrology_required
           FROM qualite_equipment WHERE equipment_type = ? ORDER BY code, id""",
        [equipment_type],
    ).fetchall()


def _by_codes(conn, codes: tuple[str, ...]) -> dict:
    marks = ",".join("?" for _ in codes)
    rows = conn.execute(
        f"""SELECT id, code, equipment_type, notes, labo_code, status, metrology_required
            FROM qualite_equipment WHERE code IN ({marks})""",
        list(codes),
    ).fetchall()
    return {str(row["code"]): row for row in rows}


def _reject_auv(rows) -> None:
    foreign = [
        f"{row['code']} ({row['labo_code']})"
        for row in rows
        if str(row["labo_code"] or "").strip().upper() in AUV_LABS
    ]
    if foreign:
        raise TemplateLinkError("Périmètre AUV exclu : " + ", ".join(foreign))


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


def _equipment_fingerprint(conn) -> list:
    return [
        tuple(row)
        for row in conn.execute(
            """SELECT id, code, equipment_type, status, metrology_required, notes, labo_code
               FROM qualite_equipment ORDER BY id"""
        )
    ]


def _plan_fingerprint(conn) -> dict[int, tuple]:
    rows = conn.execute(
        """SELECT id, equipment_id, control_type, mode, periodicity_months, frequency_mode,
                  check_template_id, active, reference
           FROM qualite_metrology_plan ORDER BY id"""
    ).fetchall()
    return {int(row["id"]): tuple(row) for row in rows}


def _operation_fingerprint(conn) -> list:
    return [
        tuple(row)
        for row in conn.execute(
            """SELECT id, equipment_id, metrology_plan_id, control_type, status, performed_on, valid_until
               FROM qualite_metrology ORDER BY id"""
        )
    ]


def _template_fingerprint(conn) -> list:
    return [
        tuple(row)
        for row in conn.execute(
            """SELECT id, catalog_key, name, equipment_type, version, review_status, active
               FROM qualite_metrology_check_template ORDER BY id"""
        )
    ]


def _watched_counts(conn) -> dict[str, int]:
    names = [
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    ]
    watched = [
        name
        for name in names
        if "essai" in name.lower() or "feuille" in name.lower() or name == "qualite_metrology_check_session"
    ]
    return {
        name: int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
        for name in watched
    }


def apply_demonstrated_links(conn, *, batch_code: str, live_gate: bool = False) -> dict:
    """Enregistre les correspondances démontrées et les 24 plans de tamis tôle."""
    _ensure(conn)
    moment = now_iso()
    tamis = _template(conn, "tamis_trous")
    dame = _template(conn, "dame_proctor")
    anneau = _template(conn, "anneau_surcharge")
    templates = {key: _template(conn, key) for key, _equipment_type in TYPE_LINKS}

    selected_type_rows = []
    for key, equipment_type in TYPE_LINKS:
        rows = _equipment_of_type(conn, equipment_type)
        if live_gate and len(rows) != LIVE_TYPE_COUNTS[equipment_type]:
            raise TemplateLinkError(
                f"{equipment_type} : {len(rows)} matériels, {LIVE_TYPE_COUNTS[equipment_type]} attendus."
            )
        selected_type_rows.extend(rows)

    dames = _by_codes(conn, MANUAL_DAMES + AUTOMATIC_DAMES)
    if live_gate and set(dames) != set(MANUAL_DAMES + AUTOMATIC_DAMES):
        raise TemplateLinkError("Les dix dames de compactage attendues ne sont pas toutes présentes.")
    manual = []
    for code in MANUAL_DAMES:
        row = dames.get(code)
        if row is None:
            continue
        if str(row["equipment_type"] or "") != "Dame de compactage" or not _manual_dame_notes(row["notes"]):
            raise TemplateLinkError(f"{code} n'est pas une dame manuelle de compactage.")
        manual.append(row)
    for code in AUTOMATIC_DAMES:
        row = dames.get(code)
        if row is None:
            continue
        if "auto" not in fold_text(row["notes"]):
            raise TemplateLinkError(f"{code} devrait rester une dame automatique, hors correspondance.")

    anneaux = _equipment_of_type(conn, "Anneau de surcharge")
    confirmed = [row for row in anneaux if surcharge_confirmed(row["notes"])]
    if live_gate and (len(anneaux) != 32 or len(confirmed) != 32):
        raise TemplateLinkError(
            f"Anneaux confirmés 2,3 kg : {len(confirmed)} sur {len(anneaux)}, 32 attendus."
        )
    moules = _equipment_of_type(conn, "Moule CBR")
    if live_gate and len(moules) != 17:
        raise TemplateLinkError(f"Moule CBR : {len(moules)} matériels, 17 attendus.")

    _reject_auv([*selected_type_rows, *manual, *confirmed])
    before_verdicts = _verdicts(conn)
    equipment_before = _equipment_fingerprint(conn)
    plans_before = _plan_fingerprint(conn)
    operations_before = _operation_fingerprint(conn)
    templates_before = _template_fingerprint(conn)
    watched_before = _watched_counts(conn)

    created_type = 0
    created_equipment = 0
    already_type = 0
    already_equipment = 0
    created_plans = 0
    already_plans = 0
    try:
        for key, equipment_type in TYPE_LINKS:
            link_id = record_compatibility(
                conn,
                template_id=int(templates[key]["id"]),
                equipment_type=equipment_type,
                batch_id=batch_code,
                applied_on=moment,
            )
            if link_id is None:
                already_type += 1
            else:
                created_type += 1
        for row in manual:
            link_id = record_compatibility(
                conn,
                template_id=int(dame["id"]),
                equipment_type=row["equipment_type"],
                equipment_id=int(row["id"]),
                batch_id=batch_code,
                applied_on=moment,
            )
            if link_id is None:
                already_equipment += 1
            else:
                created_equipment += 1
        for row in confirmed:
            link_id = record_compatibility(
                conn,
                template_id=int(anneau["id"]),
                equipment_type=row["equipment_type"],
                equipment_id=int(row["id"]),
                batch_id=batch_code,
                applied_on=moment,
            )
            if link_id is None:
                already_equipment += 1
            else:
                created_equipment += 1

        plates = _equipment_of_type(conn, PLATE)
        for row in plates:
            present = conn.execute(
                """SELECT id FROM qualite_metrology_plan
                   WHERE equipment_id = ? AND active = 1 AND control_type = ?
                     AND mode = ? AND frequency_mode = ? AND periodicity_months = ?
                     AND check_template_id = ?""",
                [
                    int(row["id"]), CONTROL_TYPE, MODE, FREQUENCY_MODE,
                    PERIODICITY_MONTHS, int(tamis["id"]),
                ],
            ).fetchone()
            if present:
                already_plans += 1
                continue
            cursor = conn.execute(
                """INSERT INTO qualite_metrology_plan (
                       equipment_id, control_type, periodicity_months, mode, reference, active,
                       frequency_text, frequency_mode, metrology_reference, control_method,
                       usage_instructions, check_template_id, created_at, updated_at
                   ) VALUES (?,?,?,?,?,1,?,?,?,?,?,?,?,?)""",
                [
                    int(row["id"]), CONTROL_TYPE, PERIODICITY_MONTHS, MODE, SOURCE,
                    FREQUENCY_TEXT, FREQUENCY_MODE, METROLOGY_REFERENCE, METHOD,
                    USAGE, int(tamis["id"]), moment, moment,
                ],
            )
            plan_id = int(cursor.lastrowid)
            conn.execute(
                """INSERT INTO qualite_metrology_template_link_batch
                   (batch_id, kind, row_id, applied_on) VALUES (?,?,?,?)""",
                [batch_code, "plan", plan_id, moment],
            )
            created_plans += 1

        if live_gate and created_plans + already_plans != 24:
            raise TemplateLinkError(
                f"Plans de vérification tôle : {created_plans} créés, {already_plans} déjà présents."
            )
        after_verdicts = _verdicts(conn)
        newly_blocked = sorted(
            equipment_id
            for equipment_id, verdict in before_verdicts.items()
            if verdict != VERDICT_BLOCKED and after_verdicts.get(equipment_id) == VERDICT_BLOCKED
        )
        if newly_blocked:
            raise TemplateLinkError(
                "Des matériels utilisables deviendraient non utilisables : "
                + ", ".join(str(item) for item in newly_blocked)
            )
        if _equipment_fingerprint(conn) != equipment_before:
            raise TemplateLinkError("Le parc matériel a été modifié.")
        if _operation_fingerprint(conn) != operations_before:
            raise TemplateLinkError("Des opérations métrologiques ont été modifiées.")
        if _template_fingerprint(conn) != templates_before:
            raise TemplateLinkError("Des modèles de vérification ont été modifiés.")
        if _watched_counts(conn) != watched_before:
            raise TemplateLinkError("Des essais ou des sessions ont été modifiés.")
        plans_after = _plan_fingerprint(conn)
        for plan_id, signature in plans_before.items():
            if plans_after.get(plan_id) != signature:
                raise TemplateLinkError(f"Le plan {plan_id} a été modifié.")
        new_plan_ids = set(plans_after) - set(plans_before)
        if len(new_plan_ids) != created_plans:
            raise TemplateLinkError("Le nombre de plans nouveaux ne correspond pas au journal.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "type_links_created": created_type,
        "equipment_links_created": created_equipment,
        "type_links_already": already_type,
        "equipment_links_already": already_equipment,
        "plans_created": created_plans,
        "plans_already": already_plans,
        "newly_blocked": newly_blocked,
        "usable_before": sum(1 for verdict in before_verdicts.values() if verdict != VERDICT_BLOCKED),
        "usable_after": sum(1 for verdict in after_verdicts.values() if verdict != VERDICT_BLOCKED),
    }


def rollback_template_link_batch(conn, batch_code: str, *, rolled_on: str | None = None) -> dict:
    """Supprime seulement les correspondances et plans de ce lot."""
    _ensure(conn)
    moment = rolled_on or now_iso()
    rows = conn.execute(
        """SELECT id, kind, row_id, rolled_back_on
           FROM qualite_metrology_template_link_batch
           WHERE batch_id = ?
           ORDER BY CASE kind WHEN 'plan' THEN 0 ELSE 1 END, id""",
        [batch_code],
    ).fetchall()
    if not rows:
        raise TemplateLinkError(f"Lot introuvable : {batch_code}")
    pending = [row for row in rows if not str(row["rolled_back_on"] or "").strip()]
    if not pending:
        return {
            "batch": batch_code,
            "deleted_plans": 0,
            "deleted_links": 0,
            "already_rolled_back": True,
        }
    deleted_plans = 0
    deleted_links = 0
    try:
        for row in pending:
            if row["kind"] == "plan":
                _delete_created_plan(conn, int(row["row_id"]))
                deleted_plans += 1
            elif row["kind"] == "compatibility":
                conn.execute(
                    "DELETE FROM qualite_metrology_template_compatibility WHERE id = ? AND batch_id = ?",
                    [int(row["row_id"]), batch_code],
                )
                deleted_links += 1
            else:
                raise TemplateLinkError(f"Journal de lot inconnu : {row['kind']}")
            conn.execute(
                "UPDATE qualite_metrology_template_link_batch SET rolled_back_on = ? WHERE id = ?",
                [moment, int(row["id"])],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "deleted_plans": deleted_plans,
        "deleted_links": deleted_links,
        "already_rolled_back": False,
    }


def _delete_created_plan(conn, plan_id: int) -> None:
    plan = conn.execute(
        """SELECT id, control_type, mode, frequency_mode, periodicity_months, check_template_id
           FROM qualite_metrology_plan WHERE id = ?""",
        [plan_id],
    ).fetchone()
    if plan is None:
        return
    if (
        str(plan["control_type"] or "") != CONTROL_TYPE
        or str(plan["mode"] or "") != MODE
        or str(plan["frequency_mode"] or "") != FREQUENCY_MODE
        or plan["periodicity_months"] != PERIODICITY_MONTHS
        or plan["check_template_id"] is None
    ):
        raise TemplateLinkError(f"Le plan {plan_id} n'a pas la signature de cette phase.")
    operations = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology WHERE metrology_plan_id = ?",
        [plan_id],
    ).fetchone()[0]
    sessions = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_check_session WHERE metrology_plan_id = ?",
        [plan_id],
    ).fetchone()[0]
    if int(operations) or int(sessions):
        raise TemplateLinkError(f"Le plan {plan_id} porte déjà une opération ou une session.")
    conn.execute("DELETE FROM qualite_metrology_plan WHERE id = ?", [plan_id])
