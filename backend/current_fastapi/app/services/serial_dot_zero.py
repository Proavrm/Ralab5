"""Correction contrôlée des numéros de série « .0 ».

Le classement ne suppose pas que toute valeur se terminant par .0 est fausse.
L'application ne fait pas d'UPDATE global : chaque ligne confirmée est vérifiée
par son code matériel et par la valeur actuelle exacte.
"""
from __future__ import annotations

import csv
from pathlib import Path

from app.services.equipment_inventory_reprise import _cell_text

CONFIRMED = "Confirmé"
AMBIGUOUS = "Ambigu"
MISSING = "Source introuvable"
REAL_DOT_ZERO = "Valeur réellement terminée par .0"
COLUMNS = [
    "Equipment ID Beta",
    "Code matériel",
    "Désignation",
    "Laboratoire",
    "N° série actuel",
    "Valeur source",
    "Type cellule source",
    "N° série proposé",
    "Statut",
    "Justification",
]
SHEETS = (
    ("Matériel", 2, 5),
    ("Vérifications", 1, 4),
    ("Tamis", 2, 5),
)


class SerialCorrectionError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def observe_cell(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        text = _cell_text(value)
        return {"kind": "texte", "raw": text, "proposed": text}
    if isinstance(value, float) and value.is_integer():
        return {"kind": "nombre", "raw": str(value), "proposed": str(int(value))}
    if isinstance(value, int):
        return {"kind": "nombre", "raw": str(value), "proposed": str(value)}
    text = _cell_text(value)
    if not text:
        return None
    return {"kind": "texte", "raw": text, "proposed": text}


def classify_serial(current: str, matches: list[dict], *, duplicate_code: bool = False) -> dict:
    current_text = str(current or "")
    if not matches:
        return {
            "proposed": "",
            "status": MISSING,
            "justification": "Aucun code correspondant dans le classeur source.",
            "source": "",
            "kind": "",
        }
    if duplicate_code:
        return {
            "proposed": "",
            "status": AMBIGUOUS,
            "justification": "Le code matériel n'est pas unique dans la base cible.",
            "source": " | ".join(item["raw"] for item in matches),
            "kind": " | ".join(item["kind"] for item in matches),
        }
    proposals = {item["proposed"] for item in matches}
    if len(proposals) != 1:
        return {
            "proposed": "",
            "status": AMBIGUOUS,
            "justification": "Plusieurs cellules source donnent des numéros différents pour ce code.",
            "source": " | ".join(item["raw"] for item in matches),
            "kind": " | ".join(item["kind"] for item in matches),
        }
    proposed = next(iter(proposals))
    kinds = {item["kind"] for item in matches}
    source = " | ".join(dict.fromkeys(item["raw"] for item in matches))
    kind = "nombre" if kinds == {"nombre"} else ("texte" if kinds == {"texte"} else "mixte")
    if kind == "texte" and current_text == proposed and current_text.endswith(".0"):
        return {
            "proposed": "",
            "status": REAL_DOT_ZERO,
            "justification": "La cellule source est du texte et se termine réellement par .0.",
            "source": source,
            "kind": kind,
        }
    if current_text == f"{proposed}.0" and proposed != current_text:
        if kind == "nombre":
            reason = "Nombre Excel entier. La décimale vient de str(). Les zéros initiaux ne sont pas récupérables."
        elif kind == "texte":
            reason = "La cellule source est textuelle et ne contient pas la décimale ajoutée en base."
        else:
            reason = "Les cellules source concordent sur le numéro, sans la décimale enregistrée en base."
        return {"proposed": proposed, "status": CONFIRMED, "justification": reason, "source": source, "kind": kind}
    return {
        "proposed": "",
        "status": AMBIGUOUS,
        "justification": "La valeur source ne correspond pas au numéro actuellement enregistré.",
        "source": source,
        "kind": kind,
    }


def read_source_serials(path: Path) -> dict[str, list[dict]]:
    from pyxlsb import open_workbook

    found: dict[str, list[dict]] = {}
    with open_workbook(path) as workbook:
        for sheet_name, code_index, serial_index in SHEETS:
            with workbook.get_sheet(sheet_name) as sheet:
                for row_number, row in enumerate(sheet.rows(), start=1):
                    if row_number <= 2:
                        continue
                    cells = [cell.v for cell in row]
                    if len(cells) <= max(code_index, serial_index):
                        continue
                    code = _cell_text(cells[code_index])
                    observed = observe_cell(cells[serial_index])
                    if not code or observed is None:
                        continue
                    found.setdefault(code, []).append({
                        **observed,
                        "sheet": sheet_name,
                        "row": row_number,
                        "format": "",
                    })
    return found


def correction_rows(equipment_rows, source_by_code: dict[str, list[dict]], duplicate_codes: set[str]) -> list[dict]:
    rows = []
    for equipment in equipment_rows:
        code = str(equipment["code"] or "")
        decision = classify_serial(
            str(equipment["serial_number"] or ""),
            source_by_code.get(code, []),
            duplicate_code=code in duplicate_codes,
        )
        rows.append({
            "Equipment ID Beta": equipment["id"],
            "Code matériel": code,
            "Désignation": equipment["label"] or "",
            "Laboratoire": equipment["labo_code"] or "",
            "N° série actuel": equipment["serial_number"] or "",
            "Valeur source": decision["source"],
            "Type cellule source": decision["kind"],
            "N° série proposé": decision["proposed"],
            "Statut": decision["status"],
            "Justification": decision["justification"],
        })
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _plans(rows: list[dict], *, restore: bool = False) -> list[dict]:
    plans = []
    for row in rows:
        if row.get("Statut") != CONFIRMED:
            continue
        current = row["N° série proposé" if restore else "N° série actuel"]
        new_value = row["N° série actuel" if restore else "N° série proposé"]
        if not row.get("Code matériel") or not current or not new_value or current == new_value:
            raise SerialCorrectionError(f"{row.get('Code matériel') or 'ligne'} : correction confirmée incomplète.")
        plans.append({
            "code": row["Code matériel"],
            "current": current,
            "new_value": new_value,
            "beta_id": row.get("Equipment ID Beta") or "",
        })
    return plans


def inspect_plans(connection, rows: list[dict], *, restore: bool = False) -> list[dict]:
    """Contrôle sans écriture. Une divergence est signalée, pas corrigée ici."""
    report = []
    for plan in _plans(rows, restore=restore):
        found = connection.execute(
            """SELECT id, code, serial_number, label, labo_code, status, supplier, manufacturer
               FROM qualite_equipment WHERE code=?""",
            [plan["code"]],
        ).fetchall()
        if len(found) != 1:
            report.append({**plan, "action": "arrêt", "reason": f"{len(found)} matériel(s) pour ce code."})
            continue
        current = str(found[0]["serial_number"] or "")
        if current == plan["new_value"]:
            report.append({**plan, "action": "déjà corrigé", "reason": ""})
            continue
        if current != plan["current"]:
            report.append({**plan, "action": "arrêt", "reason": f"valeur actuelle {current!r}, attendue {plan['current']!r}."})
            continue
        report.append({**plan, "action": "remplacer", "reason": ""})
    return report


def apply_plans(connection, rows: list[dict], *, restore: bool = False) -> dict:
    """Écrit seulement les lignes confirmées. Annule tout si une ligne diverge."""
    from datetime import datetime

    report = inspect_plans(connection, rows, restore=restore)
    blocked = [item for item in report if item["action"] == "arrêt"]
    if blocked:
        raise SerialCorrectionError(blocked[0]["code"] + " : " + blocked[0]["reason"])
    pending = [item for item in report if item["action"] == "remplacer"]
    stamp = datetime.now().isoformat()
    fingerprints = []
    for item in pending:
        row = connection.execute(
            "SELECT * FROM qualite_equipment WHERE code=?",
            [item["code"]],
        ).fetchone()
        fingerprints.append((item["code"], _fingerprint(row)))
        connection.execute(
            "UPDATE qualite_equipment SET serial_number=?, updated_at=? WHERE code=? AND serial_number=?",
            [item["new_value"], stamp, item["code"], item["current"]],
        )
        changed = connection.execute(
            "SELECT * FROM qualite_equipment WHERE code=?",
            [item["code"]],
        ).fetchone()
        if str(changed["serial_number"] or "") != item["new_value"]:
            raise SerialCorrectionError(f"{item['code']} : la valeur n'a pas été mise à jour.")
        if _fingerprint(changed) != fingerprints[-1][1]:
            raise SerialCorrectionError(f"{item['code']} : une autre donnée a changé.")
    return {
        "updated": len(pending),
        "unchanged": sum(1 for item in report if item["action"] == "déjà corrigé"),
        "rows": report,
    }


def _fingerprint(row) -> tuple:
    ignored = {"serial_number", "updated_at"}
    names = [name for name in row.keys()] if hasattr(row, "keys") else []
    if not names:
        try:
            names = list(row._columns)
        except AttributeError:
            names = []
    return tuple((name, "" if name in ignored else str(row[name] if row[name] is not None else "")) for name in names)
