"""
import_liste_ars.py — Importe Liste_ARS.xlsb dans qualite_equipment.

Le numéro de série et les autres textes passent par excel_text().
Un nombre Excel entier n'est pas enregistré avec une décimale « .0 ».
Une cellule déjà textuelle, y compris « 001245 » ou « AB-0254.0 », est conservée.

Usage: python import_liste_ars.py <chemin_vers_Liste_ARS.xlsb>
"""
from __future__ import annotations

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def excel_text(value):
    """Texte d'identification. Un float entier Excel perd seulement sa décimale artificielle."""
    from app.services.equipment_inventory_reprise import _cell_text

    if value is None:
        return ""
    return _cell_text(value)


def xl_date(value):
    """Convertit un nombre Excel en date ISO ou None."""
    if not value or not isinstance(value, (int, float)):
        return None
    try:
        from datetime import datetime as clock
        parsed = clock.fromordinal(clock(1899, 12, 30).toordinal() + int(value))
        return parsed.date().isoformat()
    except Exception:
        return None


def main() -> None:
    try:
        from pyxlsb import open_workbook
    except ImportError:
        print("pip install pyxlsb")
        sys.exit(1)

    from app.core.database import get_db_path

    source = Path(sys.argv[1] if len(sys.argv) > 1 else "Liste_ARS.xlsb")
    database = Path(get_db_path())
    if not source.exists():
        print(f"Fichier non trouvé: {source}")
        sys.exit(1)
    if not database.exists():
        print(f"DB non trouvée: {database}")
        sys.exit(1)

    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    total = 0
    skipped = 0

    def optional(value):
        return excel_text(value) or None

    with open_workbook(source) as workbook:
        with workbook.get_sheet("Matériel") as sheet:
            for row in list(sheet.rows())[2:]:
                cells = [cell.v for cell in row]
                if not cells or not cells[0]:
                    continue
                label = excel_text(cells[0])
                domain = optional(cells[1]) if len(cells) > 1 else None
                code = excel_text(cells[2]) if len(cells) > 2 else ""
                if not code or not label:
                    continue
                if connection.execute("SELECT id FROM qualite_equipment WHERE code=?", [code]).fetchone():
                    skipped += 1
                    continue
                connection.execute(
                    """INSERT INTO qualite_equipment
                       (code,label,category,domain,status,serial_number,
                        purchase_date,lieu,etalonnage_interval,verification_interval,presence,notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    [
                        code, label, "Labo" if not (domain and any(token in domain.upper() for token in ("TERRAIN", "G3", "SOL"))) else "Terrain",
                        domain,
                        optional(cells[4]) if len(cells) > 4 and cells[4] else "En service",
                        optional(cells[5]) if len(cells) > 5 else None,
                        xl_date(cells[3]) if len(cells) > 3 else None,
                        optional(cells[7]) if len(cells) > 7 else None,
                        int(cells[9]) if len(cells) > 9 and cells[9] and isinstance(cells[9], (int, float)) else None,
                        int(cells[10]) if len(cells) > 10 and cells[10] and isinstance(cells[10], (int, float)) else None,
                        "Oui" if len(cells) > 11 and cells[11] == "X" else ("Non" if len(cells) > 12 and cells[12] == "X" else None),
                        optional(cells[6]) if len(cells) > 6 else None,
                    ],
                )
                total += 1

        with workbook.get_sheet("Vérifications") as sheet:
            for row in list(sheet.rows())[2:]:
                cells = [cell.v for cell in row]
                if not cells or not cells[0]:
                    continue
                label = excel_text(cells[0])
                code = excel_text(cells[1]) if len(cells) > 1 else ""
                if not code or not label:
                    continue
                if connection.execute("SELECT id FROM qualite_equipment WHERE code=?", [code]).fetchone():
                    skipped += 1
                    continue
                connection.execute(
                    """INSERT INTO qualite_equipment
                       (code,label,category,status,serial_number,
                        purchase_date,lieu,etalonnage_interval,presence,notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    [
                        code, label, "Vérification",
                        optional(cells[3]) if len(cells) > 3 and cells[3] else "En service",
                        optional(cells[4]) if len(cells) > 4 else None,
                        xl_date(cells[2]) if len(cells) > 2 else None,
                        optional(cells[6]) if len(cells) > 6 else None,
                        int(cells[9]) if len(cells) > 9 and cells[9] and isinstance(cells[9], (int, float)) else None,
                        "Oui" if len(cells) > 10 and cells[10] else None,
                        optional(cells[5]) if len(cells) > 5 else None,
                    ],
                )
                total += 1

        with workbook.get_sheet("Tamis") as sheet:
            for row in list(sheet.rows())[2:]:
                cells = [cell.v for cell in row]
                if not cells or not cells[0]:
                    continue
                label = excel_text(cells[0])
                code = excel_text(cells[2]) if len(cells) > 2 else ""
                if not code or not label:
                    continue
                if connection.execute("SELECT id FROM qualite_equipment WHERE code=?", [code]).fetchone():
                    skipped += 1
                    continue
                connection.execute(
                    """INSERT INTO qualite_equipment
                       (code,label,category,status,serial_number,
                        purchase_date,lieu,etalonnage_interval,notes)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    [
                        code, label, "Tamis",
                        optional(cells[4]) if len(cells) > 4 and cells[4] else "En service",
                        optional(cells[5]) if len(cells) > 5 else None,
                        xl_date(cells[3]) if len(cells) > 3 else None,
                        optional(cells[7]) if len(cells) > 7 else None,
                        int(cells[9]) if len(cells) > 9 and cells[9] and isinstance(cells[9], (int, float)) else None,
                        optional(cells[6]) if len(cells) > 6 else None,
                    ],
                )
                total += 1

    connection.commit()
    connection.close()
    print(f"Import terminé: {total} équipements importés, {skipped} ignorés (déjà présents)")


if __name__ == "__main__":
    main()
