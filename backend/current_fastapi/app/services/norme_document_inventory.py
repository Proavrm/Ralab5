"""Prévisualise un inventaire de chemins. N'ouvre aucun fichier et n'écrit rien."""
from __future__ import annotations

import os
import re
from pathlib import Path

from app.repositories.norme_referentiel_repository import normalize_reference
from app.services.norme_referentiel_migration import DOCUMENT_FAMILIES, NON_NORMATIVE_FAMILY_CODES

NORMES_ROOT_ENV = "RALAB_NORMES_ROOT"
_MARKERS = ("COMPIL1", "COMPIL", "IN1", "A1", "A2", "A3", "NA")
_HEAD = re.compile(
    r"(?P<head>NF\s*EN\s*ISO|NF\s*EN|NF\s*ISO|ISO|NF\s*P|NF\s*X|NF\s*G|NF\s*S|"
    r"XP\s*CEN\s*[-/]?\s*TS|XP\s*ISO\s*[-/]?\s*TS|XP\s*ENV|XP\s*P|XP\s*S|"
    r"FD\s*CEN\s*[-/]?\s*TR|FD\s*P|FD\s*T|"
    r"XP|FD|NF|P|T|X)\s*(?P<nums>\d+(?:\s*[-–]\s*\d+)*)",
    re.IGNORECASE,
)
_MARKER = re.compile(r"(COMPIL\s*1|COMPIL|IN\s*1|\bA\s*[123]\b|\bNA\b)", re.IGNORECASE)


def document_root() -> str | None:
    value = str(os.environ.get(NORMES_ROOT_ENV) or "").strip()
    return value or None


def relative_normes_path(raw: str) -> str | None:
    text = str(raw or "").strip().strip('"').strip()
    if not text:
        return None
    marker = "\\normes\\"
    lower = text.lower().replace("/", "\\")
    index = lower.find(marker)
    if index < 0:
        return None
    return text.replace("/", "\\")[index + len(marker):]


def _fold_label(value: str) -> str:
    return "".join(ch for ch in value.casefold() if ch.isalnum())


def _family_for(relative: str) -> tuple[str | None, str | None]:
    parts = [part for part in relative.replace("/", "\\").split("\\") if part]
    if len(parts) < 2:
        return None, None
    folders = parts[:-1]
    by_label = {_fold_label(label): code for code, label, _parent, _order in DOCUMENT_FAMILIES}
    family = by_label.get(_fold_label(folders[0]))
    subfamily = by_label.get(_fold_label(folders[1])) if len(folders) > 1 else None
    if subfamily and family and subfamily == family:
        subfamily = None
    return family, subfamily


def _markers(value: str) -> tuple[str, ...]:
    key = normalize_reference(value)
    found = []
    for marker in _MARKERS:
        if marker in key:
            found.append(marker)
    return tuple(found)


def _read_reference(file_name: str) -> str | None:
    stem = Path(file_name).stem
    match = _HEAD.search(stem.strip())
    if match is None:
        return None
    marker = _MARKER.search(stem[match.end():])
    suffix = ""
    if marker is not None:
        suffix = " " + re.sub(r"\s+", "", marker.group(1).upper())
    return f"{match.group('head')} {match.group('nums')}{suffix}"


def _abbreviated(relative: str) -> bool:
    return "~" in relative


def _document_kind(file_name: str, reference: str | None) -> str:
    folded = file_name.casefold()
    if "extrait" in folded:
        return "extrait"
    markers = set(_markers(reference or ""))
    if markers.intersection({"A1", "A2", "A3"}):
        return "amendement"
    if "NA" in markers:
        return "annexe_nationale"
    if markers.intersection({"IN1", "COMPIL", "COMPIL1"}):
        return "consolidee"
    if not reference:
        return "autre"
    return "principale"


def preview_inventory(text: str, norms: list[dict]) -> dict:
    """Classe les chemins. Aucun PDF n'est ouvert et aucune édition n'est créée."""
    index: dict[str, list[dict]] = {}
    for norm in norms:
        keys = {normalize_reference(norm["canonical_code"])}
        keys.update(normalize_reference(alias) for alias in norm.get("aliases") or [])
        for key in keys:
            if key:
                index.setdefault(key, []).append(norm)

    groups = {"certaine": [], "a_confirmer": [], "non_identifie": []}
    seen_paths = set()
    for raw_line in text.splitlines():
        relative = relative_normes_path(raw_line)
        if not relative or relative in seen_paths:
            continue
        seen_paths.add(relative)
        file_name = Path(relative).name
        family, subfamily = _family_for(relative)
        item = {
            "relative_path": relative,
            "file_name": file_name,
            "famille_code": family,
            "sous_famille_code": subfamily,
            "reference_lue": None,
            "norme_id": None,
            "canonical_code": None,
            "edition_id": None,
            "verification_status": "reference_non_verifie",
            "document_kind": "autre",
            "reason": "",
        }
        if _abbreviated(relative):
            item["reason"] = "chemin_abrege"
            groups["non_identifie"].append(item)
            continue
        reference = _read_reference(file_name)
        item["reference_lue"] = reference
        item["document_kind"] = _document_kind(file_name, reference)
        if not reference:
            item["reason"] = "reference_absente"
            groups["non_identifie"].append(item)
            continue
        wanted = _markers(reference)
        key = normalize_reference(reference)
        candidates = []
        for norm in index.get(key, []):
            if _markers(norm["canonical_code"]) == wanted:
                if norm["uid"] not in {item["uid"] for item in candidates}:
                    candidates.append(norm)
        if len(candidates) == 1:
            item["norme_id"] = candidates[0]["uid"]
            item["canonical_code"] = candidates[0]["canonical_code"]
            item["reason"] = "code_univoque"
            groups["certaine"].append(item)
            continue
        base_key = key
        for marker in _MARKERS:
            base_key = base_key.replace(marker, "")
        base_matches = []
        if wanted and base_key != key:
            for norm in index.get(base_key, []):
                if not _markers(norm["canonical_code"]):
                    base_matches.append(norm)
        if wanted and base_matches:
            item["norme_id"] = base_matches[0]["uid"]
            item["canonical_code"] = base_matches[0]["canonical_code"]
            item["reason"] = "amendement_non_separe"
            groups["a_confirmer"].append(item)
            continue
        if len(candidates) > 1:
            item["reason"] = "plusieurs_normes"
            groups["a_confirmer"].append(item)
            continue
        item["reason"] = "norme_introuvable"
        groups["non_identifie"].append(item)

    kept = []
    for item in groups["certaine"]:
        if item["document_kind"] == "extrait":
            item["reason"] = "extrait"
            groups["a_confirmer"].append(item)
        else:
            kept.append(item)
    groups["certaine"] = kept

    proposals: dict[int, dict] = {}
    for item in groups["certaine"]:
        if not item["norme_id"]:
            continue
        proposal = proposals.setdefault(int(item["norme_id"]), {
            "norme_id": int(item["norme_id"]),
            "canonical_code": item["canonical_code"],
            "familles": set(),
        })
        hidden = set(NON_NORMATIVE_FAMILY_CODES)
        if item["famille_code"] and item["famille_code"] not in hidden:
            proposal["familles"].add(item["famille_code"])
        if item["sous_famille_code"] and item["sous_famille_code"] not in hidden:
            proposal["familles"].add(item["sous_famille_code"])
    familles_proposees = [
        {
            "norme_id": item["norme_id"],
            "canonical_code": item["canonical_code"],
            "codes": sorted(item["familles"]),
        }
        for item in proposals.values()
        if item["familles"]
    ]

    certain_norms = {item["norme_id"] for item in groups["certaine"]}
    return {
        "writes": False,
        "root_configured": document_root() is not None,
        "counts": {
            "paths": sum(len(items) for items in groups.values()),
            "certaine": len(groups["certaine"]),
            "a_confirmer": len(groups["a_confirmer"]),
            "non_identifie": len(groups["non_identifie"]),
            "norms_cited": len(certain_norms),
            "familles_proposees": len(familles_proposees),
        },
        "groups": groups,
        "familles_proposees": familles_proposees,
        "familles_enregistrees": False,
    }
