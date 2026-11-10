"""Modules des GNT — NF P 98-086:2019, annexe D.1 et tableau D.2.

Le tableau F.1 de la norme concerne des classes de sols, pas ces modules.
Les constantes historiques F1_* conservent les nombres de la fondation
bitumineuse (k = 3, Emax = 360 MPa). Elles ne s'appliquent pas au mâchefer
sans assimilation explicite, ni à la couche de base d'une chaussée souple.
"""

from __future__ import annotations

from typing import Any

from app.services.alize_reglementaire import _num
from app.services.traced_value import traced


H_MAX_CM_F1 = 25.0

# Chaussées souples — tableau D.1. En couche de base, D.2 impose E = Emax, sans progression.
D1_SOUPLE = {
    "CG1": {"k": 3.0, "emax": 600.0},
    "CG2": {"k": 2.5, "emax": 400.0},
    "CG3": {"k": 2.0, "emax": 200.0},
    "source": "NF P98-086:2019 tableau D.1 — chaussées souples",
    "h_max_fondation_cm": H_MAX_CM_F1,
}

# Fondation GNT d'une chaussée bitumineuse — même tableau, autre ligne.
D1_BITUMINEUSE_FONDATION = {
    "k": 3.0,
    "emax": 360.0,
    "h_max_cm": H_MAX_CM_F1,
    "source": "NF P98-086:2019 tableau D.1 — chaussée bitumineuse, GNT de fondation, Emax = 360 MPa",
}

F1_FONDATION_T2_T1 = D1_BITUMINEUSE_FONDATION

# Alias historique. Les trois valeurs sont les Emax du tableau D.1 pour une chaussée souple.
F1_BASE_T3 = {
    "categorie_1": D1_SOUPLE["CG1"]["emax"],
    "categorie_2": D1_SOUPLE["CG2"]["emax"],
    "categorie_3": D1_SOUPLE["CG3"]["emax"],
    "source": "NF P98-086:2019 tableau D.1 — Emax des chaussées souples, pas le tableau F.1",
}


def layer_blob(layer: dict | None) -> str:
    layer = layer or {}
    return " ".join(
        str(layer.get(k) or "")
        for k in ("materiau", "fonction", "famille", "justification")
    ).lower()


def is_machefer_layer(layer: dict | None) -> bool:
    blob = layer_blob(layer).replace("â", "a")
    return "machefer" in blob


def is_gnt_family(layer: dict | None) -> bool:
    """GNT au sens NF EN 13285 — le mâchefer n'en fait pas partie."""
    if is_machefer_layer(layer):
        return False
    layer = layer or {}
    code = str(layer.get("materiau") or "").upper().replace(" ", "")
    fam = str(layer.get("famille") or "").lower()
    if code.startswith("GNT"):
        return True
    return "gnt" in fam


ASSIMILATION_STATUSES = frozenset({"engineering_assumption", "justified_assimilation"})


def machefer_assimilation(layer: dict | None) -> dict[str, Any] | None:
    """Assimilation de calcul mâchefer → GNT F.1 : action explicite, tracée, justifiée."""
    layer = layer or {}
    raw = (
        layer.get("calcul_assimilation")
        or layer.get("gnt_assimilation")
        or (layer.get("meta") or {}).get("calcul_assimilation")
        or (layer.get("meta") or {}).get("gnt_assimilation")
    )
    if not isinstance(raw, dict):
        return None
    if not raw.get("accepted"):
        return None
    model = str(raw.get("normative_model") or "").strip().upper().replace(" ", "_")
    if model not in {"GNT_F1", "GNT"}:
        return None
    justification = str(raw.get("justification") or "").strip()
    source = str(raw.get("source") or raw.get("source_reference") or "").strip()
    status = str(raw.get("status") or "").strip().lower()
    if not justification or not source:
        return None
    if status not in ASSIMILATION_STATUSES:
        return None
    return raw


def detect_legacy_granular_machefer(layers: list[dict] | None) -> dict[str, Any] | None:
    """Repère 90/270/360 sur mâchefer sans convertir."""
    found = []
    for layer in layers or []:
        if not is_machefer_layer(layer):
            continue
        e = _num(layer.get("module"))
        if e in (90.0, 270.0, 360.0):
            found.append({"epaisseur": layer.get("epaisseur"), "module": e, "materiau": layer.get("materiau")})
    if not found:
        return None
    return {
        "model_status": "legacy",
        "layers": found,
        "message": (
            "Modélisation historique par sous-couches. "
            "Applicabilité de la règle granulaire NF P98-086 F.1 au mâchefer à justifier."
        ),
    }


def build_granular_sublayers(
    *,
    epaisseur_cm: float,
    e_support: float,
    k: float = 3.0,
    emax: float = 360.0,
    h_max_cm: float = H_MAX_CM_F1,
    material_family: str = "GNT",
    fonction: str = "fondation",
    categorie: str | None = None,
    source: str | None = None,
    assimilation: dict | None = None,
    materiau: str = "GNT",
) -> dict[str, Any]:
    """
    E1 = min(k × Esupport, Emax) ; Ei = min(k × E(i-1), Emax).
    Sous-couches ≤ h_max_cm, de bas en haut.
    """
    fam = str(material_family or "GNT").strip().upper().replace("Â", "A")
    layer_like = {
        "materiau": materiau,
        "famille": material_family,
        "calcul_assimilation": assimilation,
        "gnt_assimilation": assimilation,
    }
    if fam in {"MACHEFER"} or is_machefer_layer(layer_like):
        assim = machefer_assimilation(layer_like)
        if not assim:
            return {
                "ok": False,
                "applied": False,
                "material_family": "MACHEFER",
                "normative_model": None,
                "warnings": [
                    "material_family=MACHEFER : normative_model=None. "
                    "Le modèle GNT F.1 n'est pas déclenché. Assimilation de calcul explicite requise "
                    "(normative_model=GNT_F1, justification, source, "
                    "status=engineering_assumption|justified_assimilation)."
                ],
                "sublayers": [],
            }
        fam = "GNT"
    if fam not in {"GNT", "GNT/SOLS"} and not (assimilation and assimilation.get("accepted")):
        return {
            "ok": False,
            "applied": False,
            "warnings": [f"build_granular_sublayers : famille « {material_family} » hors GNT."],
            "sublayers": [],
        }

    ep = float(epaisseur_cm)
    if ep <= 0:
        return {"ok": False, "applied": False, "warnings": ["Épaisseur GNT nulle."], "sublayers": []}
    e0 = float(e_support)
    if e0 <= 0:
        return {"ok": False, "applied": False, "warnings": ["E support inférieur manquant (MPa)."], "sublayers": []}

    src = source or F1_FONDATION_T2_T1["source"]
    remaining = ep
    e_prev = e0
    sublayers: list[dict] = []
    index = 1
    while remaining > 1e-9:
        h = min(float(h_max_cm), remaining)
        e_i = min(float(k) * e_prev, float(emax))
        sublayers.append(
            {
                "index": index,
                "from_bottom": True,
                "epaisseur_cm": round(h, 3),
                "module": traced(
                    round(e_i, 3),
                    "MPa",
                    source_type="normative",
                    source_reference=src,
                    status="calculated",
                    formule="Ei = min(k × E(i-1), Emax)",
                    details={
                        "k": k,
                        "emax": emax,
                        "e_support_or_prev": e_prev,
                        "categorie": categorie,
                        "fonction": fonction,
                    },
                ),
                "materiau": materiau,
            }
        )
        e_prev = e_i
        remaining -= h
        index += 1

    display = list(reversed(sublayers))
    out = {
        "ok": True,
        "applied": True,
        "rule": {
            "k": k,
            "emax": emax,
            "h_max_cm": h_max_cm,
            "source": src,
            "categorie": categorie,
            "fonction": fonction,
            "material_family": fam,
        },
        "sublayers": display,
        "warnings": [],
    }
    if is_machefer_layer(layer_like):
        out["material_family"] = "MACHEFER"
        out["normative_model"] = "GNT_F1"
        out["assimilation"] = machefer_assimilation(layer_like)
    return out
