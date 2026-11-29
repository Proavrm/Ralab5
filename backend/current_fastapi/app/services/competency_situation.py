"""Compétence applicable à une date d'essai.

Le catalogue et les évaluations existants sont lus. Une évaluation postérieure
n'est pas retenue. Plusieurs compétences actives du même code ne sont pas départagées.
"""
from __future__ import annotations

from datetime import date

SCOPE_REAL = "reelle"
SCOPE_PLANNED = "previsionnelle"
SCOPE_UNDATED = "non_datee"
ALLOWED_SCOPES = {SCOPE_REAL, SCOPE_PLANNED, SCOPE_UNDATED}
UNEVALUATED = "Compétence non évaluée"


def _blank(value) -> str:
    return str(value or "").strip()


def _day(value) -> str:
    text = _blank(value)
    return text[:10] if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-" else ""


def _catalog(conn, method_code: str) -> list[dict]:
    rows = conn.execute(
        """SELECT competency_id, domain, context_type, label, reference, trainer_name, rst_code
           FROM competency_catalog
           WHERE COALESCE(is_active, 0) <> 0
             AND upper(trim(coalesce(rst_code, ''))) = ?
           ORDER BY competency_id""",
        [_blank(method_code).upper()],
    ).fetchall()
    return [
        {
            "competency_id": int(row["competency_id"]),
            "domain": row["domain"] or "",
            "context_type": row["context_type"] or "",
            "label": row["label"] or "",
            "reference": row["reference"] or "",
            "trainer_name": row["trainer_name"] or "",
            "rst_code": row["rst_code"] or "",
        }
        for row in rows
    ]


def _reason(rows: list[dict]) -> str:
    if not rows:
        return "Aucune compétence active ne porte ce code d'essai."
    details = " ; ".join(
        f"« {row['label']} » ({row['reference'] or 'référence non renseignée'})"
        for row in rows
    )
    return (
        f"{len(rows)} compétences actives portent le code {rows[0]['rst_code']} : {details}. "
        "Aucune n'est retenue automatiquement."
    )


def _operator(email: str, *, texte: str, **extra) -> dict:
    payload = {
        "email": email,
        "situation": "non_evaluee",
        "texte": texte,
        "level_code": "",
        "level_description": "",
        "assessed_at": "",
        "assessor_name": "",
        "trainer_name": "",
        "posterior_assessment_on": "",
    }
    payload.update(extra)
    return payload


def _assessments(conn, email: str, competency_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT assessments.assessment_id, assessments.assessed_at, assessments.assessor_name,
                  assessments.level_code, levels.description AS level_description
           FROM user_competency_assessments assessments
           JOIN competency_levels levels ON levels.level_code = assessments.level_code
           WHERE lower(assessments.user_email) = lower(?)
             AND assessments.competency_id = ?
           ORDER BY assessments.assessed_at, assessments.assessment_id""",
        [email, competency_id],
    ).fetchall()
    return [dict(row) for row in rows]


def _one_competency(conn, competency: dict, emails: list[str], on_day: str) -> list[dict]:
    operators = []
    for email in emails:
        rows = _assessments(conn, email, competency["competency_id"])
        applicable = [row for row in rows if _day(row.get("assessed_at")) and _day(row.get("assessed_at")) <= on_day]
        posterior = [row for row in rows if _day(row.get("assessed_at")) and _day(row.get("assessed_at")) > on_day]
        later = _day(posterior[-1].get("assessed_at")) if posterior else ""
        if not applicable:
            texte = UNEVALUATED
            if later:
                texte = f"{UNEVALUATED}. Une évaluation du {later} est postérieure et n'est pas retenue."
            operators.append(_operator(
                email,
                texte=texte,
                trainer_name=competency["trainer_name"],
                posterior_assessment_on=later,
            ))
            continue
        chosen = applicable[-1]
        level = _blank(chosen.get("level_code")).upper()
        description = _blank(chosen.get("level_description"))
        assessed = _day(chosen.get("assessed_at"))
        assessor = _blank(chosen.get("assessor_name"))
        texte = f"{level} — {description}".strip(" —")
        if assessor:
            texte = f"{texte} Évaluateur : {assessor}."
        if assessed:
            texte = f"{texte} Évalué le {assessed}."
        if competency["trainer_name"]:
            texte = f"{texte} Formateur : {competency['trainer_name']}."
        if later:
            texte = f"{texte} Une évaluation du {later} est postérieure et n'est pas retenue."
        operators.append(_operator(
            email,
            texte=texte,
            situation="evaluee",
            level_code=level,
            level_description=description,
            assessed_at=assessed,
            assessor_name=assessor,
            trainer_name=competency["trainer_name"],
            posterior_assessment_on=later,
        ))
    return operators


def competency_situation(
    conn,
    method_code: str,
    on_date: date | None,
    emails: list[str],
    evaluation_scope: str = SCOPE_REAL,
) -> dict:
    scope = _blank(evaluation_scope).lower() or SCOPE_REAL
    if scope not in ALLOWED_SCOPES:
        raise ValueError("Portée d'évaluation inconnue.")
    identities = []
    for email in emails:
        cleaned = _blank(email).lower()
        if cleaned and cleaned not in identities:
            identities.append(cleaned)
    catalog = _catalog(conn, method_code)
    on_day = on_date.isoformat() if isinstance(on_date, date) else ""
    dated = scope in {SCOPE_REAL, SCOPE_PLANNED} and bool(on_day)
    base = {
        "method": _blank(method_code).upper(),
        "on_date": on_day,
        "evaluation_scope": scope if dated or scope == SCOPE_UNDATED else SCOPE_UNDATED,
        "competencies": catalog,
    }
    if len(catalog) != 1:
        return {
            **base,
            "choice": "non_automatique" if len(catalog) > 1 else "absente",
            "reason": _reason(catalog),
            "operators": [_operator(email, texte=UNEVALUATED) for email in identities],
        }
    if not dated:
        return {
            **base,
            "evaluation_scope": SCOPE_UNDATED,
            "choice": "unique",
            "reason": "",
            "operators": [_operator(
                email,
                texte=f"{UNEVALUATED}. La date de réalisation est absente.",
            ) for email in identities],
        }
    return {
        **base,
        "method": _blank(method_code).upper(),
        "on_date": on_day,
        "evaluation_scope": scope,
        "choice": "unique",
        "reason": "",
        "competencies": catalog,
        "operators": _one_competency(conn, catalog[0], identities, on_day),
    }
