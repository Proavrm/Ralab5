"""Familles normatives distinctes du classement Excel et du dossier des PDF.

Les dossiers Essais labo, Essais en labo et Essais sur chantier ne sont pas
des familles. La migration est exécutée une fois et conserve les corrections
manuelles ultérieures.
"""
from __future__ import annotations

import re
import sqlite3

from app.repositories.norme_referentiel_repository import normalize_reference
from app.services.norme_documentary_class import _fold, parse_documentary_class
from app.services.norme_referentiel_migration import NON_NORMATIVE_FAMILY_CODES

MIGRATION_KEY = "normative-families-20261020"

_LOCATION = {
    "essais labo",
    "essais en labo",
    "essais sur chantier",
    "essaiss labo",
}
_DROPPED = {"non existante", "?"}
_SOIL_ROCK = {"sols et roches"}
_SPORT = {"sols sportifs"}
_SOL = re.compile(r"\bsols?\b")
_ROCHE = re.compile(r"\broches?\b|\brocheux\b|\brocheuse\b|\brocheuses\b")
_GEOTECH = re.compile(r"\bgeotechni")

# Décisions lues sur la désignation, l'objet et la catégorie. Tuple vide = À classer.
_LOCATION_DECISIONS = {
    "NF EN ISO 22475 - 1": (("geotechnique",), "Prélèvement et piézométrie géotechniques, sans partage sol/roche dans la désignation."),
    "NF EN ISO 22476-2 COMPIL1": (("sols",), "Essai de pénétration dynamique, désigné comme essai de sol."),
    "NF EN ISO 22476-3 COMPIL1": (("sols",), "Essai de pénétration au carottier, désigné comme essai en place de sol."),
    "NF EN ISO 22476 - 6": (("sols",), "Essai pressiométrique, désigné comme essai de sol."),
    "NF EN ISO 22476 - 8": (("sols",), "Essai au pressiomètre refoulant, désigné comme essai de sol."),
    "NF EN ISO 22476 - 10": (("sols",), "Essai de sondage par poids, désigné comme essai de sol."),
    "NF EN ISO 22476 - 11": (("sols",), "Essai au dilatomètre plat, désigné comme essai de sol."),
    "NF EN ISO 22476 - 15": (("sols",), "Enregistrement des paramètres de forage, désigné comme essai de sol."),
    "NF EN ISO 22477 - 1": (("geotechnique",), "Essai de pieu, structure géotechnique."),
    "NF EN ISO 22477 - 5": (("geotechnique",), "Essai de tirant d'ancrage, structure géotechnique."),
    "NF EN ISO 22477 - 10": (("geotechnique",), "Essai de chargement rapide de pieu, structure géotechnique."),
    "NF ISO 3310 - 1": (("materiel",), "Tamis de contrôle, matériel de laboratoire."),
    "NF ISO  3310 - 2": (("materiel",), "Tamis de contrôle, matériel de laboratoire."),
    "NF ISO 565": (("materiel",), "Ouvertures de tamis, matériel de laboratoire."),
    "NF X 11 - 500": (("materiel",), "Terminologie des tamis, matériel de laboratoire."),
    "X 11 - 634": ((), "Granulométrie générale, sans domaine de matériau identifiable."),
    "NF P 94 - 063": (("sols",), "Contrôle de compactage des sols."),
    "XP P 94 - 063": (("sols",), "Contrôle de compactage des sols."),
    "NF P 94 - 105": (("sols",), "Contrôle de compactage des sols."),
    "NF P 94 - 117 - 1": (("sols",), "Portance de plate-forme, essai à la plaque."),
    "NF P 94 - 117 - 2": (("sols",), "Portance de plate-forme, chargement dynamique."),
    "NF P 94 - 117 - 3": (("sols",), "Portance de plate-forme, coefficient de Westergaard."),
    "NF P 98 - 200 - 1": (("chaussees",), "Déflexion de chaussée."),
    "NF P 98 - 200 - 2": (("chaussees",), "Déflexion de chaussée, poutre Benkelman."),
    "NF P 98 - 200 - 3": (("chaussees",), "Déflexion de chaussée, déflectographe 02."),
    "NF P 98 - 200 - 4": (("chaussees",), "Déflexion de chaussée, déflectographe 03."),
    "NF P 98 - 200 - 5": (("chaussees",), "Déflexion de chaussée, déflectographe 04."),
    "NF P 98 - 200 - 6": (("chaussees",), "Déflexion de chaussée, déflectographe béton."),
    "NF P 98 - 200 - 7": (("chaussees",), "Déflexion de chaussée, curviamètre."),
    "NF P 98 - 241 - 1": (("chaussees",), "Masse volumique en place des matériaux de chaussée."),
    "NF X 30 - 418": ((), "Perméabilité de terrain dans le domaine des déchets, domaine non tranché."),
    "NF X 30 - 420": ((), "Perméabilité de terrain dans le domaine des déchets, domaine non tranché."),
    "NF X 30 - 424": ((), "Perméabilité en forage dans le domaine des déchets, domaine non tranché."),
    "NF X 30 - 425": ((), "Perméabilité en forage dans le domaine des déchets, domaine non tranché."),
    "NF EN 12697 - 9": (("bitume-enrobes",), "Méthode d'essai des mélanges bitumineux."),
    "NF EN 12697 - 22 / IN1": (("bitume-enrobes",), "Essai d'orniérage des mélanges bitumineux."),
    "NF EN 12620": (("granulats-gnt",), "Granulats pour béton. Le granulat n'est pas reclassé en roche."),
}

_LOCATION_BY_KEY = {normalize_reference(code): value for code, value in _LOCATION_DECISIONS.items()}

# Le texte enregistré ne permet pas de trancher, même si la série documentaire est « Sols ».
_UNDECIDED = {
    normalize_reference("NF P 94 - 077"): (
        "Essai de compression uniaxiale : le titre ne dit ni sol ni roche."
    ),
}


def _segments(value: str | None) -> list[str]:
    parsed = parse_documentary_class(value)
    return [_fold(item) for item in parsed["unmapped"]]


def _bucket(documentary_class: str | None) -> str:
    parsed = parse_documentary_class(documentary_class)
    if parsed["codes"]:
        return "mapped"
    segments = _segments(documentary_class)
    if not segments and not (documentary_class or "").strip():
        return "empty"
    if segments and all(item in _LOCATION or item in _DROPPED for item in segments):
        return "location" if any(item in _LOCATION for item in segments) else "ignored"
    if segments and all(item in _SOIL_ROCK or item in _SPORT or item in _DROPPED for item in segments):
        return "content"
    if not segments:
        return "empty"
    return "unknown"


def _content_decision(designation: str, objet: str, title: str, technical_family: str) -> tuple[tuple[str, ...], str]:
    text = _fold(" ".join([designation, objet, title]))
    has_sol = _SOL.search(text) is not None
    has_roche = _ROCHE.search(text) is not None
    if has_sol and has_roche:
        return ("roches", "sols"), "La désignation ou l'objet couvre à la fois les sols et les roches."
    if has_roche:
        return ("roches",), "La désignation ou l'objet porte sur les roches."
    if has_sol:
        return ("sols",), "La désignation ou l'objet porte sur les sols."
    if _GEOTECH.search(text):
        return ("geotechnique",), "La désignation porte sur la géotechnique, sans objet sol ou roche distinct."
    family = " ".join(_fold(technical_family).replace(":", " ").split())
    if "qualite du sol" in family or (
        family.startswith("sols ")
        and not family.startswith("sols et roches")
        and not family.startswith("sols sportifs")
    ):
        return ("sols",), "La catégorie technique d'origine place la norme dans les sols, et la désignation ne parle pas de roche."
    if family.startswith("sols sportifs"):
        return (), "Sol sportif dont l'objet ne décrit pas la caractérisation des sols."
    return (), "Le titre et l'objet ne permettent pas de choisir Sols ou Roches."


def decide_family(record: dict) -> tuple[tuple[str, ...], str, str]:
    """Retourne les codes normatifs, le motif et le type de classement."""
    bucket = _bucket(record.get("documentary_class"))
    if bucket == "mapped":
        codes = tuple(parse_documentary_class(record.get("documentary_class"))["codes"])
        return codes, "Famille lue dans le classement documentaire.", bucket
    if bucket in {"location", "ignored"}:
        found = _LOCATION_BY_KEY.get(normalize_reference(record.get("canonical_code")))
        if found is None:
            return (), "Lieu d'essai ou valeur administrative, sans domaine identifiable.", bucket
        return found[0], found[1], bucket
    if bucket == "content":
        pending = _UNDECIDED.get(normalize_reference(record.get("canonical_code")))
        if pending:
            return (), pending, bucket
        codes, reason = _content_decision(
            record.get("designation") or "",
            record.get("objet") or "",
            record.get("title") or "",
            record.get("technical_family") or "",
        )
        return codes, reason, bucket
    return (), "Aucun classement documentaire exploitable.", bucket


def _latest(editions: list[sqlite3.Row]) -> sqlite3.Row | None:
    if not editions:
        return None
    dated = [item for item in editions if item["issue_date"]]
    pool = dated or editions
    return max(pool, key=lambda item: (item["issue_date"] or "", int(item["id"])))


def reclassify_normative_families(connection: sqlite3.Connection) -> dict:
    """Remplace les familles de lieu par le domaine technique. Ne touche pas aux PDF."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS qualite_norme_migrations (
            key TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    norms = connection.execute("SELECT id, canonical_code, title, technical_family FROM qualite_normes").fetchall()
    editions: dict[int, list[sqlite3.Row]] = {}
    for row in connection.execute(
        "SELECT id, norme_id, issue_date, designation, objet, documentary_class FROM qualite_norme_editions"
    ):
        editions.setdefault(int(row["norme_id"]), []).append(row)
    removed = 0
    inserted = 0
    decisions = []
    for norm in norms:
        current = _latest(editions.get(int(norm["id"]), []))
        record = {
            "canonical_code": norm["canonical_code"],
            "title": norm["title"] or "",
            "technical_family": norm["technical_family"] or "",
            "documentary_class": (current["documentary_class"] if current else "") or "",
            "designation": (current["designation"] if current else "") or "",
            "objet": (current["objet"] if current else "") or "",
        }
        codes, reason, bucket = decide_family(record)
        if bucket in {"mapped", "location", "ignored", "content"}:
            wanted = set(codes)
            rows = connection.execute(
                "SELECT id, famille_code, origin FROM qualite_norme_famille_liens WHERE norme_id = ?",
                (norm["id"],),
            ).fetchall()
            for link in rows:
                if link["origin"] == "manuel":
                    continue
                if link["famille_code"] in NON_NORMATIVE_FAMILY_CODES or link["famille_code"] not in wanted:
                    connection.execute("DELETE FROM qualite_norme_famille_liens WHERE id = ?", (link["id"],))
                    removed += 1
            present = {
                row["famille_code"]
                for row in connection.execute(
                    "SELECT famille_code FROM qualite_norme_famille_liens WHERE norme_id = ?",
                    (norm["id"],),
                )
            }
            for code in codes:
                if code in present:
                    continue
                connection.execute(
                    """
                    INSERT OR IGNORE INTO qualite_norme_famille_liens (norme_id, famille_code, origin)
                    VALUES (?, ?, 'classement')
                    """,
                    (norm["id"], code),
                )
                inserted += 1
        else:
            cursor = connection.execute(
                f"""
                DELETE FROM qualite_norme_famille_liens
                WHERE norme_id = ? AND famille_code IN ({",".join("?" for _ in NON_NORMATIVE_FAMILY_CODES)})
                """,
                (norm["id"], *NON_NORMATIVE_FAMILY_CODES),
            )
            removed += cursor.rowcount
        decisions.append({
            "id": int(norm["id"]),
            "code": norm["canonical_code"],
            "bucket": bucket,
            "families": list(codes),
            "reason": reason,
            "documentary_class": record["documentary_class"],
        })
    return {"removed": removed, "inserted": inserted, "decisions": decisions}


def ensure_normative_family_migration(connection: sqlite3.Connection) -> dict:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS qualite_norme_migrations (
            key TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    if connection.execute(
        "SELECT 1 FROM qualite_norme_migrations WHERE key = ?",
        (MIGRATION_KEY,),
    ).fetchone():
        return {"applied": False, "removed": 0, "inserted": 0}
    summary = reclassify_normative_families(connection)
    connection.execute(
        "INSERT INTO qualite_norme_migrations (key) VALUES (?)",
        (MIGRATION_KEY,),
    )
    summary["applied"] = True
    summary.pop("decisions", None)
    return summary
