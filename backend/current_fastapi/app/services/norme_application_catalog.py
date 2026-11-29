"""Références normatives réellement présentes dans les catalogues, feuilles et calculs.

Aucune formule n'est modifiée. L'absence d'une procédure dans RaLab ne prouve pas
qu'elle n'existe pas dans l'entreprise.
"""
from __future__ import annotations

import re
import sqlite3

from app.core.domain_connection import DatabaseOperationalError

from app.repositories.norme_referentiel_repository import normalize_reference

_REFERENCE = re.compile(
    r"(NF\s*EN\s*ISO|NF\s*EN|NF\s*ISO|ISO|NF\s*P|NF\s*X|XP\s*P|XP\s*S)"
    r"\s*\d+(?:\s*[-–]\s*\d+)*",
    re.IGNORECASE,
)

# source: catalogue | fiche | rapport | calcul
ESSAI_REFERENCES = (
    {"code": "WE", "label": "Teneur en eau", "domain": "sols", "source": "catalogue", "texte": "NF P 94-050", "location": "laboEssaiTypes.js", "feuille": "/modeles/we", "rapport": "/rapports/we/view"},
    {"code": "WE", "label": "Teneur en eau", "domain": "sols", "source": "catalogue", "texte": "NF P 94-049", "location": "laboEssaiTypes.js", "feuille": "/modeles/we", "rapport": "/rapports/we/view", "note": "Citée avec NF P 94-050 dans le catalogue, absente de la feuille."},
    {"code": "WE", "label": "Teneur en eau", "domain": "sols", "source": "fiche", "texte": "NF P 94-050", "location": "FeuilleWePage.jsx", "feuille": "/modeles/we", "rapport": "/rapports/we/view"},
    {"code": "GR", "label": "Granulométrie", "domain": "sols", "source": "catalogue", "texte": "NF P 94-056", "location": "laboEssaiTypes.js", "feuille": "/modeles/gr", "rapport": "/rapports/gr/view"},
    {"code": "GR", "label": "Granulométrie", "domain": "granulats", "source": "catalogue", "texte": "NF EN 933-1", "location": "laboEssaiTypes.js", "feuille": "/modeles/gr", "rapport": "/rapports/gr/view", "note": "Citée au catalogue avec NF P 94-056. La feuille n'affiche que NF P 94-056."},
    {"code": "GR", "label": "Granulométrie", "domain": "sols", "source": "fiche", "texte": "NF P 94-056", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/gr", "rapport": "/rapports/gr/view"},
    {"code": "EL", "label": "Extraction de liant", "domain": "enrobes", "source": "catalogue", "texte": "NF EN 12697-1", "location": "laboEssaiTypes.js", "feuille": "/modeles/el", "rapport": "/rapports/el/view"},
    {"code": "EL", "label": "Extraction de liant", "domain": "enrobes", "source": "fiche", "texte": "NF EN 12697-1", "location": "FeuilleElPage.jsx", "feuille": "/modeles/el", "rapport": "/rapports/el/view"},
    {"code": "CFE", "label": "Contrôle de fabrication enrobés", "domain": "enrobes", "source": "fiche", "texte": "", "location": "/modeles/cfe", "feuille": "/modeles/cfe", "rapport": "/rapports/cfe/view", "note": "Feuille React sans référence normative fixe."},
    {"code": "LCP", "label": "Limites d'Atterberg", "domain": "sols", "source": "catalogue", "texte": "NF P 94-051", "location": "laboEssaiTypes.js", "feuille": "/modeles/lcp", "rapport": "/rapports/lcp/view"},
    {"code": "LCP", "label": "Limites d'Atterberg", "domain": "sols", "source": "fiche", "texte": "NF P 94-051", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/lcp", "rapport": "/rapports/lcp/view"},
    {"code": "VBS", "label": "Valeur de bleu", "domain": "sols", "source": "catalogue", "texte": "NF P 94-068", "location": "laboEssaiTypes.js", "feuille": "/modeles/vbs", "rapport": "/rapports/vbs/view"},
    {"code": "VBS", "label": "Valeur de bleu", "domain": "sols", "source": "fiche", "texte": "NF P 94-068", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/vbs", "rapport": "/rapports/vbs/view"},
    {"code": "MB", "label": "Valeur au bleu 0/2", "domain": "granulats", "source": "catalogue", "texte": "NF EN 933-9", "location": "laboEssaiTypes.js", "feuille": "/modeles/mb", "rapport": "/rapports/mb/view"},
    {"code": "MB", "label": "Valeur au bleu 0/2", "domain": "granulats", "source": "fiche", "texte": "NF EN 933-9", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/mb", "rapport": "/rapports/mb/view"},
    {"code": "MBF", "label": "Valeur au bleu 0/0.125", "domain": "granulats", "source": "catalogue", "texte": "NF EN 933-9", "location": "laboEssaiTypes.js", "feuille": "/modeles/mbf", "rapport": "/rapports/mbf/view"},
    {"code": "MBF", "label": "Valeur au bleu 0/0.125", "domain": "granulats", "source": "fiche", "texte": "NF EN 933-9", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/mbf", "rapport": "/rapports/mbf/view"},
    {"code": "ES", "label": "Équivalent de sable", "domain": "granulats", "source": "catalogue", "texte": "NF EN 933-8", "location": "laboEssaiTypes.js", "feuille": "/modeles/es", "rapport": "/rapports/es/view"},
    {"code": "ES", "label": "Équivalent de sable", "domain": "sols", "source": "catalogue", "texte": "NF P 94-055", "location": "laboEssaiTypes.js", "feuille": "/modeles/es", "rapport": "/rapports/es/view", "note": "Citée au catalogue. La feuille n'affiche que NF EN 933-8."},
    {"code": "ES", "label": "Équivalent de sable", "domain": "granulats", "source": "fiche", "texte": "NF EN 933-8", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/es", "rapport": "/rapports/es/view"},
    {"code": "PN", "label": "Proctor Normal", "domain": "sols", "source": "catalogue", "texte": "NF P 94-093", "location": "laboEssaiTypes.js", "feuille": "/modeles/pn", "rapport": "/rapports/pn/view"},
    {"code": "PN", "label": "Proctor Normal", "domain": "sols", "source": "calcul", "texte": "NF P 94-093", "location": "pnEssai.js", "feuille": "/modeles/pn", "rapport": "/rapports/pn/view", "note": "Correction GTR 0/20 programmée, non une substitution de norme."},
    {"code": "IPI", "label": "Indice Portant Immédiat", "domain": "sols", "source": "catalogue", "texte": "NF P 94-078", "location": "laboEssaiTypes.js", "feuille": "/modeles/ipi", "rapport": "/rapports/ipi/view"},
    {"code": "CBRI", "label": "CBR immédiat", "domain": "sols", "source": "catalogue", "texte": "NF P 94-090-1", "location": "laboEssaiTypes.js", "feuille": "/modeles/cbri", "rapport": "/rapports/cbri/view"},
    {"code": "CBR", "label": "CBR après immersion", "domain": "sols", "source": "catalogue", "texte": "NF P 94-090-1", "location": "laboEssaiTypes.js", "feuille": "/modeles/cbr", "rapport": "/rapports/cbr/view"},
    {"code": "ID", "label": "Identification GTR", "domain": "sols", "source": "catalogue", "texte": "NF P 11-300", "location": "laboEssaiTypes.js", "feuille": "/modeles/id", "rapport": "/rapports/id/view"},
    {"code": "ID", "label": "Identification GTR", "domain": "sols", "source": "fiche", "texte": "NF P 11-300", "location": "essaiFeuilleRoutes.js", "feuille": "/modeles/id", "rapport": "/rapports/id/view"},
    {"code": "ID", "label": "Identification GTR", "domain": "sols", "source": "calcul", "texte": "NF P 11-300", "location": "gtrEssai.js", "feuille": "/modeles/id", "rapport": "/rapports/id/view", "note": "Classification GTR 1992 programmée. Référentiel à vérifier."},
    {"code": "ID", "label": "Identification GTR", "domain": "sols", "source": "calcul", "texte": "NF EN 16907-2", "location": "gtrEssai.js", "feuille": "/modeles/id", "rapport": "/rapports/id/view", "note": "Correspondance programmée depuis la classe GTR 1992. Ce n'est pas une substitution validée de NF P 11-300."},
    {"code": "ID", "label": "Identification GTR", "domain": "sols", "source": "calcul", "texte": "ISO 14688-2", "location": "gtrEssai.js", "feuille": "/modeles/id", "rapport": "/rapports/id/view", "note": "Classification eurocode calculée en parallèle. Référentiel à vérifier."},
    {"code": "MVA", "label": "Masse volumique des enrobés", "domain": "enrobes", "source": "catalogue", "texte": "NF EN 12697-6", "location": "laboEssaiTypes.js", "feuille": "/modeles/mva", "rapport": "/rapports/mva/view"},
    {"code": "MVA", "label": "Masse volumique des enrobés", "domain": "enrobes", "source": "fiche", "texte": "NF EN 12697-6", "location": "FeuilleMvaPage.jsx", "feuille": "/modeles/mva", "rapport": "/rapports/mva/view"},
    {"code": "DE", "label": "Densité enrobés", "domain": "chantier", "source": "fiche", "texte": "NF P 98-241-1", "location": "ModeleBasePage.jsx", "feuille": "/modeles/de", "rapport": "", "note": "Référence du modèle de base. Le catalogue terrain direct n'a pas de norme."},
    {"code": "DE", "label": "Densité enrobés", "domain": "chantier", "source": "catalogue", "texte": "", "location": "directEssaiTemplates.js", "feuille": "/modeles/de", "rapport": "", "note": "Catalogue terrain sans norme."},
    {"code": "DF", "label": "Déflexions", "domain": "chaussees", "source": "catalogue", "texte": "NF P 98-200-2", "location": "directEssaiTemplates.js", "feuille": "/modeles/df", "rapport": ""},
    {"code": "PL", "label": "Plaque statique", "domain": "geotechnique", "source": "catalogue", "texte": "NF P 94-117-1", "location": "directEssaiTemplates.js", "feuille": "/modeles/pl", "rapport": "/rapports/pl/view", "note": "Grandeur principale EV2 (MPa). EV1 et EV2/EV1 sont complémentaires. Pas de conversion vers le module Dynaplaque ni vers Kw."},
    {"code": "PLD", "label": "Dynaplaque", "domain": "geotechnique", "source": "catalogue", "texte": "NF P 94-117-2", "location": "directEssaiTemplates.js", "feuille": "/modeles/pld", "rapport": "/rapports/pld/view", "note": "Grandeur principale : module dynamique Dynaplaque (MPa). Ce n'est pas l'EV2 statique NF P 94-117-1."},
    {"code": "WES", "label": "Westergaard", "domain": "geotechnique", "source": "catalogue", "texte": "NF P 94-117-3", "location": "directEssaiTemplates.js", "feuille": "/modeles/wes", "rapport": "/rapports/wes/view", "note": "Grandeur principale Kw (MPa/m). Aucune conversion avec EV2 ou le module Dynaplaque."},
    {"code": "TX", "label": "Texture", "domain": "sols", "source": "fiche", "texte": "", "location": "/modeles/tx", "feuille": "/modeles/tx", "rapport": "/rapports/tx/view", "note": "Norme configurable, aucune référence fixe."},
    {"code": "PH", "label": "pH", "domain": "sols", "source": "fiche", "texte": "", "location": "/modeles/ph", "feuille": "/modeles/ph", "rapport": "/rapports/ph/view", "note": "Norme configurable, aucune référence fixe."},
    {"code": "MO", "label": "Matière organique", "domain": "sols", "source": "fiche", "texte": "", "location": "/modeles/mo", "feuille": "/modeles/mo", "rapport": "/rapports/mo/view", "note": "Norme configurable, aucune référence fixe."},
    {"code": "CA", "label": "Calcaire actif", "domain": "sols", "source": "fiche", "texte": "", "location": "/modeles/ca", "feuille": "/modeles/ca", "rapport": "/rapports/ca/view", "note": "Norme configurable, aucune référence fixe."},
    {"code": "QS", "label": "Contrôle de compactage", "domain": "chantier", "source": "catalogue", "texte": "", "location": "directEssaiTemplates.js", "feuille": "", "rapport": "", "note": "Libellé GTR sans norme fixée."},
    {"code": "PMT", "label": "Profondeur de macrotexture", "domain": "chantier", "source": "catalogue", "texte": "", "location": "directEssaiTemplates.js", "feuille": "/modeles/pmt", "rapport": ""},
)


def _split_references(texte: str) -> list[str]:
    found = [match.group(0).strip() for match in _REFERENCE.finditer(texte or "")]
    return found or ([texte.strip()] if str(texte or "").strip() else [""])


def _match_norm(index: dict[str, list[int]], reference: str) -> int | None:
    key = normalize_reference(reference)
    if not key:
        return None
    matches = index.get(key) or []
    if len(matches) == 1:
        return matches[0]
    return None


def _procedure_for(procedures: list[sqlite3.Row], reference: str) -> str | None:
    key = normalize_reference(reference)
    if len(key) < 5:
        return None
    for row in procedures:
        blob = normalize_reference(" ".join(str(row[name] or "") for name in row.keys()))
        if key in blob:
            return row["code"]
    return None


def sync_norme_applications(connection: sqlite3.Connection) -> dict:
    """Enregistre les liens connus. Ne change pas les essais ni une conformité déjà validée."""
    connection.row_factory = sqlite3.Row
    norms = connection.execute("SELECT id, canonical_code FROM qualite_normes").fetchall()
    aliases = connection.execute("SELECT norme_id, reference FROM qualite_norme_aliases").fetchall()
    index: dict[str, list[int]] = {}
    for row in norms:
        key = normalize_reference(row["canonical_code"])
        index.setdefault(key, [])
        if int(row["id"]) not in index[key]:
            index[key].append(int(row["id"]))
    for row in aliases:
        key = normalize_reference(row["reference"])
        index.setdefault(key, [])
        if int(row["norme_id"]) not in index[key]:
            index[key].append(int(row["norme_id"]))
    try:
        procedures = connection.execute("SELECT code, title, notes, file_path FROM qualite_procedures").fetchall()
    except DatabaseOperationalError:
        procedures = []
    inserted = 0
    for entry in ESSAI_REFERENCES:
        for reference in _split_references(entry["texte"]):
            norme_id = _match_norm(index, reference)
            procedure_ref = _procedure_for(procedures, reference)
            feuille = entry.get("feuille") or ""
            connection.execute(
                """
                INSERT INTO qualite_norme_applications (
                    norme_id, essai_code, essai_label, domain, source, reference_texte, location,
                    conformity, procedure_state, procedure_ref, feuille_state, feuille_ref,
                    feuille_kind, feuille_location, rapport_location, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'a_verifier', ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(essai_code, source, reference_texte) DO UPDATE SET
                    norme_id = excluded.norme_id,
                    essai_label = excluded.essai_label,
                    domain = excluded.domain,
                    location = excluded.location,
                    procedure_state = excluded.procedure_state,
                    procedure_ref = excluded.procedure_ref,
                    feuille_state = excluded.feuille_state,
                    feuille_ref = excluded.feuille_ref,
                    feuille_kind = excluded.feuille_kind,
                    feuille_location = excluded.feuille_location,
                    rapport_location = excluded.rapport_location,
                    note = excluded.note,
                    conformity = CASE
                        WHEN qualite_norme_applications.conformity = 'valide' THEN 'valide'
                        ELSE 'a_verifier'
                    END
                """,
                (
                    norme_id,
                    entry["code"],
                    entry["label"],
                    entry["domain"],
                    entry["source"],
                    reference,
                    entry["location"],
                    "identifiee" if procedure_ref else "non_identifiee",
                    procedure_ref,
                    "identifiee" if feuille else "non_identifiee",
                    entry["label"] if feuille else None,
                    "react" if feuille else None,
                    feuille or None,
                    entry.get("rapport") or None,
                    entry.get("note"),
                ),
            )
            inserted += 1
    return {"references": inserted, "norms": len(norms)}


def grouped_applications(rows: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for row in rows:
        item = grouped.setdefault(row["essai_code"], {
            "essai_code": row["essai_code"],
            "essai_label": row["essai_label"],
            "domain": row["domain"],
            "methode": [],
            "sources": [],
            "procedure_state": "non_identifiee",
            "procedure_ref": None,
            "feuille_state": "non_identifiee",
            "feuille_ref": None,
            "feuille_kind": None,
            "feuille_location": None,
            "rapport_location": None,
            "conformity": "a_verifier",
            "contradiction": False,
            "technical_states": [],
            "notes": [],
        })
        if row["reference_texte"] and row["reference_texte"] not in item["methode"]:
            item["methode"].append(row["reference_texte"])
        if row["source"] not in item["sources"]:
            item["sources"].append(row["source"])
        if row["procedure_state"] == "identifiee":
            item["procedure_state"] = "identifiee"
            item["procedure_ref"] = row["procedure_ref"]
        if row["feuille_state"] == "identifiee":
            item["feuille_state"] = "identifiee"
            item["feuille_ref"] = row["feuille_ref"]
            item["feuille_kind"] = row["feuille_kind"]
            item["feuille_location"] = row["feuille_location"]
        if row.get("rapport_location"):
            item["rapport_location"] = row["rapport_location"]
        state = row.get("technical_state")
        if state and state not in item["technical_states"]:
            item["technical_states"].append(state)
        if row["conformity"] != "a_verifier":
            item["conformity"] = row["conformity"]
        if row.get("note") and row["note"] not in item["notes"]:
            item["notes"].append(row["note"])
    result = []
    for item in grouped.values():
        item["contradiction"] = len(item["methode"]) > 1
        item["methode"] = " / ".join(item["methode"]) or "Référence non fixée"
        result.append(item)
    return sorted(result, key=lambda item: item["essai_code"])
