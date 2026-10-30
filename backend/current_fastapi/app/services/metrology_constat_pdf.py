"""PDF du constat à partir du snapshot figé de la session.

Réutilise PyMuPDF, déjà employé pour les fiches de calcul.
"""
from __future__ import annotations

import os
from pathlib import Path

CONCLUSION = {
    "conforme": "Conforme",
    "non_conforme": "Non conforme",
    "a_completer": "À compléter",
}
STATUS = {
    "draft": "Brouillon",
    "in_progress": "En cours",
    "completed": "Terminé",
    "validated": "Validé",
}


def storage_root() -> Path:
    override = os.environ.get("RALAB5_METROLOGY_STORAGE")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[4] / "storage" / "qualite" / "metrology"


def _lines(text: str, width: int = 95) -> list[str]:
    words = str(text or "").replace("\n", " ").split()
    if not words:
        return ["—"]
    rows = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if len(trial) > width and current:
            rows.append(current)
            current = word
        else:
            current = trial
    if current:
        rows.append(current)
    return rows


def _write(page, text: str, x: float, y: float, size: int = 9, color=(0.1, 0.12, 0.16)) -> float:
    for line in _lines(text):
        page.insert_text((x, y), line, fontsize=size, fontname="helv", color=color)
        y += size + 3
    return y


def build_constat_pdf(snapshot: dict) -> bytes:
    import fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    blue = (0, 0.192, 0.439)
    page.draw_rect(fitz.Rect(0, 0, 595, 42), color=blue, fill=blue)
    page.insert_text((16, 18), "RaLab — Laboratoire géotechnique", fontsize=9, fontname="helv", color=(1, 1, 1))
    page.insert_text((16, 34), "Constat de vérification", fontsize=13, fontname="helv", color=(1, 1, 1))
    y = 60
    number = snapshot.get("report_number") or "Numéro non attribué"
    lab = snapshot.get("issuing_lab_code") or "—"
    status = STATUS.get(snapshot.get("status"), snapshot.get("status") or "")
    y = _write(page, f"{number}  ·  Laboratoire d'émission {lab}  ·  {status}", 16, y, 10)
    equipment = snapshot.get("equipment") or {}
    identity = " · ".join(part for part in [
        equipment.get("code"),
        equipment.get("label"),
        equipment.get("equipment_type"),
        f"série {equipment.get('serial_number')}" if equipment.get("serial_number") else "",
    ] if part)
    y = _write(page, identity or "Équipement", 16, y)
    y = _write(page, f"Date {snapshot.get('performed_on') or '—'}  ·  Opérateur {snapshot.get('operator_name') or '—'}", 16, y)
    y = _write(page, f"Lieu {snapshot.get('place') or '—'}  ·  Température {snapshot.get('temperature_start') if snapshot.get('temperature_start') is not None else '—'} / {snapshot.get('temperature_end') if snapshot.get('temperature_end') is not None else '—'}", 16, y)
    template = snapshot.get("template") or snapshot.get("template_snapshot") or {}
    reference = template.get("normative_reference") or ""
    name = template.get("name") or ""
    y = _write(page, f"Références {name} {reference}".strip(), 16, y)
    y += 4
    y = _write(page, "Moyens de contrôle", 16, y, 10, blue)
    means = snapshot.get("means") or []
    if not means:
        y = _write(page, "Aucun moyen enregistré.", 16, y)
    for mean in means:
        y = _write(page, " · ".join(part for part in [
            mean.get("code"), mean.get("label"), mean.get("equipment_type"),
            mean.get("equipment_status"), mean.get("situation"),
            f"dernier contrôle {mean.get('last_calibration_on')}" if mean.get("last_calibration_on") else "",
            f"échéance {mean.get('valid_until')}" if mean.get("valid_until") else "",
            mean.get("warning") or "",
        ] if part), 16, y)
    y += 4
    y = _write(page, "Critères et mesures", 16, y, 10, blue)
    for result in snapshot.get("results") or []:
        if y > 780:
            page = doc.new_page(width=595, height=842)
            y = 40
        tolerance = result.get("source_tolerance") or " – ".join(
            str(value) for value in (result.get("tolerance_min"), result.get("tolerance_max")) if value is not None
        ) or "—"
        measures = " · ".join(
            str(measure.get("numeric_value"))
            for measure in (result.get("measures") or [])
            if measure.get("numeric_value") is not None
        ) or "—"
        conformity = CONCLUSION.get(result.get("final_conformity") or result.get("computed_conformity"), "—")
        y = _write(
            page,
            f"{result.get('label') or result.get('item_key')} ({result.get('unit') or '—'})  nominal {result.get('nominal_value') or '—'}  tolérance {tolerance}  mesures {measures}  résultat {result.get('numeric_value') if result.get('numeric_value') is not None else '—'}  {conformity}",
            16,
            y,
        )
    y += 4
    y = _write(page, "Observations", 16, y, 10, blue)
    y = _write(page, snapshot.get("observations") or "—", 16, y)
    conclusion = CONCLUSION.get(snapshot.get("final_conclusion") or snapshot.get("conclusion"), "—")
    visa = snapshot.get("validated_by") or ""
    when = snapshot.get("validated_on") or ""
    visa_line = f"Validé par {visa} le {when}" if visa else ("Validé" if snapshot.get("status") == "validated" else "Terminé, en attente de validation")
    y = _write(page, f"Conclusion {conclusion}", 16, y + 4, 11)
    _write(page, f"Visa {visa_line}", 16, y, 11)
    payload = doc.tobytes()
    doc.close()
    return payload
