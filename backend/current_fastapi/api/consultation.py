"""Liste commune des fiches d'essai pour le Laboratoire.

Les filtres sont ceux déjà utilisés par la page : année, laboratoire,
statut et texte. La recherche avancée reste hors de ce point d'entrée.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from app.core.database import connect_domain, ensure_ralab4_schema
from app.services.fiche_consultation import present_laboratoire_essai, present_terrain_feuille

router = APIRouter()


def _conn():
    ensure_ralab4_schema()
    return connect_domain("core")


def _like(value: str) -> str:
    return f"%{value.lower()}%"


@router.get("/fiches")
def list_fiches(
    annee: Optional[int] = Query(None),
    labo_code: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: Optional[int] = Query(None),
):
    text_query = str(q or "").strip()
    bounded = max(1, min(int(limit), 500)) if limit is not None else None
    with _conn() as conn:
        essais = _list_essais(conn, annee, labo_code, statut, text_query, bounded)
        feuilles = _list_feuilles(conn, annee, labo_code, statut, text_query, bounded)
    rows = essais + feuilles
    rows.sort(key=lambda item: (str(item.get("date_essai") or ""), int(item["uid"])), reverse=True)
    if bounded is not None:
        rows = rows[:bounded]
    return rows


def _list_essais(conn, annee, labo_code, statut, text_query, bounded):
    sql = """
        SELECT
            e.id AS uid,
            e.essai_code,
            e.type_essai,
            e.statut,
            e.lifecycle_status,
            e.date_debut,
            e.date_fin,
            e.operateur,
            e.resultats,
            e.source_label,
            e.resultat_principal,
            e.resultat_unite,
            e.resultat_label,
            e.echantillon_id,
            e.intervention_id,
            ech.reference AS echantillon_reference,
            i.reference AS intervention_reference,
            COALESCE(ech.labo_code, d.labo_code) AS labo_code,
            d.id AS demande_id,
            d.reference AS demande_reference,
            d.affaire_rst_id AS affaire_rst_id,
            a.reference AS affaire_reference,
            a.chantier AS chantier,
            a.site AS site
        FROM essais e
        LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
        LEFT JOIN interventions i ON i.id = e.intervention_id
        JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        WHERE 1 = 1
    """
    params: list = []
    if annee is not None:
        sql += " AND substr(COALESCE(e.date_debut, e.date_fin, ''), 1, 4) = ?"
        params.append(str(annee))
    if labo_code:
        sql += " AND COALESCE(ech.labo_code, d.labo_code) = ?"
        params.append(labo_code)
    if statut:
        sql += " AND e.statut = ?"
        params.append(statut)
    if text_query:
        sql += (
            " AND ("
            "CAST(e.id AS TEXT) = ?"
            " OR LOWER(COALESCE(e.essai_code, '')) LIKE ?"
            " OR LOWER(COALESCE(e.type_essai, '')) LIKE ?"
            " OR LOWER(COALESCE(e.source_label, '')) LIKE ?"
            " OR LOWER(COALESCE(ech.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(i.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(d.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(a.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(a.chantier, '')) LIKE ?"
            " OR LOWER(COALESCE(a.site, '')) LIKE ?"
            ")"
        )
        like_query = _like(text_query)
        params.extend([text_query, like_query, like_query, like_query, like_query, like_query, like_query, like_query, like_query, like_query])
    sql += " ORDER BY e.id DESC"
    if bounded is not None:
        sql += " LIMIT ?"
        params.append(bounded)
    rows = conn.execute(sql, tuple(params)).fetchall()
    return [present_laboratoire_essai(dict(row)) for row in rows]


def _list_feuilles(conn, annee, labo_code, statut, text_query, bounded):
    sql = """
        SELECT
            f.id AS uid,
            f.reference,
            f.code_feuille,
            f.label,
            f.date_feuille,
            f.operateur,
            f.statut,
            f.lifecycle_status,
            f.resultats_json,
            f.resultat_principal,
            f.resultat_unite,
            f.resultat_label,
            f.intervention_id,
            f.demande_id,
            i.reference AS intervention_reference,
            d.reference AS demande_reference,
            d.affaire_rst_id AS affaire_rst_id,
            d.labo_code AS labo_code,
            a.reference AS affaire_reference,
            a.chantier AS chantier,
            a.site AS site,
            COALESCE((
                SELECT COUNT(*)
                FROM points_terrain pt
                WHERE pt.serie_id = f.serie_id
            ), 0) AS points_count
        FROM feuilles_terrain f
        LEFT JOIN interventions i ON i.id = f.intervention_id
        LEFT JOIN demandes d ON d.id = COALESCE(f.demande_id, i.demande_id)
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        WHERE 1=1
    """
    params: list = []
    if annee is not None:
        sql += " AND substr(COALESCE(NULLIF(f.date_feuille, ''), f.created_at, ''), 1, 4) = ?"
        params.append(str(annee))
    if labo_code:
        sql += " AND d.labo_code = ?"
        params.append(labo_code)
    if statut:
        sql += " AND f.statut = ?"
        params.append(statut)
    if text_query:
        sql += (
            " AND ("
            "CAST(f.id AS TEXT) = ?"
            " OR LOWER(COALESCE(f.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(f.code_feuille, '')) LIKE ?"
            " OR LOWER(COALESCE(f.label, '')) LIKE ?"
            " OR LOWER(COALESCE(i.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(d.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(a.reference, '')) LIKE ?"
            " OR LOWER(COALESCE(a.chantier, '')) LIKE ?"
            " OR LOWER(COALESCE(a.site, '')) LIKE ?"
            ")"
        )
        like_query = _like(text_query)
        params.extend([text_query, like_query, like_query, like_query, like_query, like_query, like_query, like_query, like_query])
    sql += " ORDER BY f.id DESC"
    if bounded is not None:
        sql += " LIMIT ?"
        params.append(bounded)
    rows = conn.execute(sql, tuple(params)).fetchall()
    from app.services.pmt_relational import hydrate_feuille_rows

    presented = []
    for row in hydrate_feuille_rows(conn, [dict(item) for item in rows]):
        item = present_terrain_feuille(row)
        item["echantillon_id"] = None
        item["echantillon_reference"] = ""
        item["essai_code"] = item["code"]
        item["type_essai"] = item["designation"]
        presented.append(item)
    return presented
