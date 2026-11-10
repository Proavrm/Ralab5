"""Indices de gel du fascicule FD P 98-087:2026.

La bibliothèque livrée est vide. Une valeur n'entre que par import officiel
ou par saisie dont la source est écrite. Aucune extrapolation entre périodes.
Le calcul de IA n'est pas fait ici : les marges utilisent un IA déjà obtenu.
"""

from __future__ import annotations

from typing import Any

FASCICULE = "FD P 98-087:2026"
PERIODES = ("1951-2021", "1971-2021", "1991-2021")
HIVERS = ("HE", "HRNE")
HIVER_LIBELLE = {
    "HE": "hiver rigoureux exceptionnel",
    "HRNE": "hiver rigoureux non exceptionnel",
}
CHOIX_MOA = ("historique", "fascicule", "saisie")
_CLEFS_INTERDITES = ("extrapole", "extrapolation", "interpolation", "estime", "estimee", "calcule")

RIOM_DEPARTEMENT = "63"
RIOM_IR_CONTRACTUEL = 115.0
RIOM_IA_NOTE = 116.9
RIOM_STRUCTURE_CM = (5, 15, 52)


def bibliotheque_vide() -> dict[str, Any]:
    return {"fascicule": FASCICULE, "valeurs": []}


def _departement(raw: Any) -> str:
    text = str(raw or "").strip().upper().replace(" ", "")
    if text.startswith("0") and len(text) == 3 and text[1:].isdigit():
        text = text[1:]
    if text in {"2A", "2B"}:
        return text
    if text.isdigit() and len(text) in {2, 3}:
        return text
    raise ValueError("Code département illisible. Aucun indice n'est déduit du nom.")


def _nombre(raw: Any) -> float:
    if isinstance(raw, bool) or raw is None or raw == "":
        raise ValueError("Indice de gel absent.")
    value = float(raw)
    if value != value or value in (float("inf"), float("-inf")) or value <= 0:
        raise ValueError("Indice de gel non utilisable.")
    return value


def importer_valeurs_officielles(lignes: list[dict] | None, bibliotheque: dict | None = None) -> dict[str, Any]:
    """Ajoute des relevés citant le fascicule. Refuse une ligne incomplète ou extrapolée."""
    base = bibliotheque_vide() if bibliotheque is None else {
        "fascicule": FASCICULE,
        "valeurs": [dict(row) for row in bibliotheque.get("valeurs") or []],
    }
    connues = {(row["departement"], row["periode"], row["hiver"]) for row in base["valeurs"]}
    for brut in lignes or []:
        if not isinstance(brut, dict):
            raise ValueError("Chaque valeur officielle est un objet, pas une valeur isolée.")
        interdit = [key for key in _CLEFS_INTERDITES if key in brut]
        if interdit or brut.get("extrapole") is True:
            raise ValueError("Une valeur extrapolée ou estimée n'entre pas dans la bibliothèque.")
        source = str(brut.get("source") or "").strip()
        if FASCICULE not in source and "FD P 98-087" not in source:
            raise ValueError("La source doit citer le fascicule FD P 98-087.")
        periode = str(brut.get("periode") or "").strip()
        hiver = str(brut.get("hiver") or "").strip().upper()
        if periode not in PERIODES:
            raise ValueError("Période inconnue. Les trois périodes du fascicule sont seules admises.")
        if hiver not in HIVERS:
            raise ValueError("L'hiver est HE ou HRNE.")
        code = _departement(brut.get("departement"))
        clef = (code, periode, hiver)
        if clef in connues:
            raise ValueError(f"Doublon {code} {periode} {hiver}. La ligne existante n'est pas écrasée.")
        connues.add(clef)
        base["valeurs"].append({
            "departement": code,
            "periode": periode,
            "hiver": hiver,
            "libelle_hiver": HIVER_LIBELLE[hiver],
            "indice_c_j": round(_nombre(brut.get("indice_c_j")), 2),
            "source": source,
            "origine": "import_officiel",
            "verifie": bool(brut.get("verifie")),
        })
    return base


def saisie_manuelle(*, indice_c_j: Any, source: str, verifie: bool = False) -> dict[str, Any]:
    texte = str(source or "").strip()
    if not texte:
        raise ValueError("Une saisie manuelle exige la source de l'indice.")
    return {
        "indice_c_j": round(_nombre(indice_c_j), 2),
        "source": texte,
        "origine": "saisie_manuelle",
        "verifie": bool(verifie),
    }


def choix_maitre_ouvrage(*, reference: str, justification: str) -> dict[str, str]:
    ref = str(reference or "").strip().lower()
    motif = str(justification or "").strip()
    if ref not in CHOIX_MOA:
        raise ValueError("La référence choisie est historique, fascicule ou saisie.")
    if not motif:
        raise ValueError("Le maître d'ouvrage indique pourquoi cette référence est retenue.")
    return {"reference": ref, "justification": motif, "acteur": "maitre_ouvrage"}


def _marge(*, ia_c_j: float | None, indice_c_j: float | None, verifie: bool) -> dict[str, Any]:
    if ia_c_j is None or indice_c_j is None:
        return {
            "ia_c_j": ia_c_j,
            "indice_c_j": indice_c_j,
            "marge_c_j": None,
            "avis": "non_verifie",
            "favorable": False,
        }
    marge = round(float(ia_c_j) - float(indice_c_j), 2)
    if not verifie:
        return {
            "ia_c_j": float(ia_c_j),
            "indice_c_j": float(indice_c_j),
            "marge_c_j": marge,
            "avis": "non_verifie",
            "favorable": False,
        }
    return {
        "ia_c_j": float(ia_c_j),
        "indice_c_j": float(indice_c_j),
        "marge_c_j": marge,
        "avis": "FAVORABLE" if marge >= 0 else "DEFAVORABLE",
        "favorable": marge >= 0,
    }


def _trouver(valeurs: list[dict], departement: str, periode: str, hiver: str) -> dict | None:
    code = _departement(departement) if departement else ""
    for row in valeurs:
        if row["departement"] == code and row["periode"] == periode and row["hiver"] == hiver:
            return row
    return None


def comparaison_climatique(
    *,
    ir_contractuel: float | None,
    indices_ia: dict[str, float | None],
    climat: dict | None = None,
) -> dict[str, Any]:
    """Marges sur des IA déjà calculés. IR contractuel et IA ne sont pas réécrits."""
    climat = climat or {}
    valeurs = []
    erreurs: list[str] = []
    if climat.get("valeurs_importees"):
        try:
            valeurs = importer_valeurs_officielles(list(climat.get("valeurs_importees") or []))["valeurs"]
        except ValueError as exc:
            erreurs.append(str(exc))
    saisie = None
    if climat.get("saisie_valeur") not in (None, ""):
        try:
            saisie = saisie_manuelle(
                indice_c_j=climat.get("saisie_valeur"),
                source=str(climat.get("saisie_source") or ""),
                verifie=bool(climat.get("saisie_verifiee")),
            )
        except ValueError as exc:
            erreurs.append(str(exc))
    choix = None
    if climat.get("choix_moa"):
        try:
            choix = choix_maitre_ouvrage(
                reference=str(climat.get("choix_moa")),
                justification=str(climat.get("justification_moa") or ""),
            )
        except ValueError as exc:
            erreurs.append(str(exc))
    periode = str(climat.get("periode") or "")
    hiver = str(climat.get("hiver") or "").upper()
    officiel = None
    if valeurs and climat.get("departement") and periode in PERIODES and hiver in HIVERS and not erreurs:
        officiel = _trouver(valeurs, str(climat.get("departement")), periode, hiver)

    def marges(indice: float | None, verifie: bool) -> list[dict[str, Any]]:
        return [
            {"serie": nom, **_marge(ia_c_j=valeur, indice_c_j=indice, verifie=verifie)}
            for nom, valeur in indices_ia.items()
        ]

    def simulation_de(retenu: dict, motif: str | None = None) -> dict[str, Any]:
        bloc = {
            "role": "simulation_climatique",
            "fascicule": FASCICULE,
            "portee": "comparaison d'indice, pas un verdict de structure",
            "origine": retenu.get("origine"),
            "departement": retenu.get("departement"),
            "periode": retenu.get("periode"),
            "hiver": retenu.get("hiver"),
            "indice_c_j": retenu.get("indice_c_j"),
            "source": retenu.get("source"),
            "verifie": bool(retenu.get("verifie")),
            "marges": marges(retenu.get("indice_c_j"), bool(retenu.get("verifie"))),
            "avis": "non_verifie",
            "favorable": False,
            "motif": motif,
        }
        if retenu.get("indice_c_j") is not None and retenu.get("verifie"):
            favorables = [row["favorable"] for row in bloc["marges"] if row["ia_c_j"] is not None]
            bloc["favorable"] = bool(favorables) and all(favorables)
            bloc["avis"] = "FAVORABLE" if bloc["favorable"] else "DEFAVORABLE"
        return bloc

    simulations: list[dict[str, Any]] = []
    if erreurs:
        simulations.append({
            "role": "simulation_climatique",
            "fascicule": FASCICULE,
            "indice_c_j": None,
            "avis": "non_verifie",
            "favorable": False,
            "marges": [],
            "motif": " ".join(erreurs),
        })
    else:
        if officiel is not None:
            simulations.append(simulation_de(officiel))
        if saisie is not None:
            simulations.append(simulation_de(saisie))
        if not simulations:
            simulations.append({
                "role": "simulation_climatique",
                "fascicule": FASCICULE,
                "departement": str(climat.get("departement") or "") or None,
                "indice_c_j": None,
                "avis": "non_verifie",
                "favorable": False,
                "marges": [],
                "motif": "Aucune valeur officielle importée pour cette sélection.",
            })
    return {
        "ia_modifie": False,
        "ir_contractuel_modifie": False,
        "dimensionnement": {
            "role": "dimensionnement_contractuel",
            "indice_c_j": None if ir_contractuel is None else float(ir_contractuel),
            "marges": marges(None if ir_contractuel is None else float(ir_contractuel), False),
            "avis": "marge_du_dimensionnement",
            "favorable": False,
        },
        "simulation": simulations[0],
        "simulations": simulations,
        "choix_maitre_ouvrage": choix,
        "choix_applique_a_ir": False,
    }


def scenario_climatique_riom(bibliotheque: dict | None = None) -> dict[str, Any]:
    """RIOM : IR = 115 et IA = 116,9 restent la référence. Le 63 n'est pas inventé."""
    valeurs = list((bibliotheque or bibliotheque_vide()).get("valeurs") or [])
    puy = [row for row in valeurs if row.get("departement") == RIOM_DEPARTEMENT]
    simulations = []
    if not puy:
        simulations.append({
            "role": "simulation_climatique",
            "fascicule": FASCICULE,
            "departement": RIOM_DEPARTEMENT,
            "indice_c_j": None,
            "marge_c_j": None,
            "avis": "non_verifie",
            "favorable": False,
            "motif": "Aucune valeur officielle du Puy-de-Dôme n'est importée.",
        })
    for row in puy:
        marge = _marge(
            ia_c_j=RIOM_IA_NOTE,
            indice_c_j=row.get("indice_c_j"),
            verifie=bool(row.get("verifie")),
        )
        simulations.append({
            "role": "simulation_climatique",
            "portee": "comparaison d'indice, pas un verdict de structure",
            "fascicule": FASCICULE,
            "departement": RIOM_DEPARTEMENT,
            "periode": row.get("periode"),
            "hiver": row.get("hiver"),
            "source": row.get("source"),
            **marge,
        })
    return {
        "cas_historique_modifie": False,
        "structure_cm": list(RIOM_STRUCTURE_CM),
        "ia_c_j": RIOM_IA_NOTE,
        "ia_origine": "note indice B",
        "ia_modifie": False,
        "dimensionnement": {
            "role": "dimensionnement_contractuel",
            "indice_c_j": RIOM_IR_CONTRACTUEL,
            "source": "référence de dimensionnement du projet",
            **_marge(ia_c_j=RIOM_IA_NOTE, indice_c_j=RIOM_IR_CONTRACTUEL, verifie=True),
            "favorable": False,
            "avis": "marge_documentaire",
        },
        "simulations": simulations,
    }
