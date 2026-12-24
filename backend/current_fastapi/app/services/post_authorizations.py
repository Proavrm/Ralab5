"""Autorisations par poste, avec exceptions par utilisateur.

Le poste donne la base. Une exception enregistrée pour un email remplace
la case correspondante. Les privilèges de superadministrateur ouvrent
l'administration des autorisations. Ils n'accordent pas, à eux seuls,
un droit opérationnel.
"""

from __future__ import annotations

AUTHORIZATION_GRANTOR_EMAILS = frozenset({
    "marcovrm@gmail.com",
    "mcostapereira@nge.fr",
})

MODULES = (
    ("pilotage", "Pilotage"),
    ("affaires_rst", "Affaires RST"),
    ("referentiels", "Référentiels"),
    ("referentiel_ftp", "Fiches techniques produits"),
    ("g3_calculs", "G3 et calculs"),
    ("laboratoire", "Laboratoire"),
    ("qualite", "Qualité"),
    ("admin", "Admin"),
)

LEGACY_ACTIONS = (
    ("view", "Voir"),
    ("create", "Créer"),
    ("update", "Modifier"),
    ("validate", "Valider"),
    ("sign", "Signer"),
    ("close", "Clôturer"),
)

ACTIONS = (
    ("view", "Consultation"),
    ("create", "Création"),
    ("campaign_create", "Création de campagnes"),
    ("intervention_create", "Création d'interventions"),
    ("prelevement_create", "Création de prélèvements"),
    ("echantillon_create", "Création d'échantillons"),
    ("sheet_create", "Création de feuilles et essais"),
    ("update", "Modification"),
    ("delete", "Suppression"),
    ("sign", "Signature de réalisation"),
    ("submit", "Rédaction et soumission"),
    ("correction_request", "Demande de correction"),
    ("correction", "Correction"),
    ("revision_create", "Création de révision"),
    ("validate", "Validation technique"),
    ("issue", "Émission"),
    ("reissue", "Réémission"),
    ("close", "Clôturer"),
)

ACTION_FAMILIES = (
    ("consultation", "Consultation", ("view",)),
    ("creation", "Création", (
        "create",
        "campaign_create",
        "intervention_create",
        "prelevement_create",
        "echantillon_create",
        "sheet_create",
    )),
    ("modification", "Modification", ("update", "delete", "close")),
    ("realisation", "Réalisation", ("sign",)),
    ("cycle", "Cycle documentaire", (
        "submit",
        "correction_request",
        "correction",
        "revision_create",
        "validate",
        "issue",
        "reissue",
    )),
)

# Correspondance des six actions historiques vers les actions détaillées.
# Une action nouvelle n'est ouverte que si l'action historique qui la portait
# était déjà accordée. La validation n'ouvre aucune création.
LEGACY_ACTION_MAP = {
    "view": ("view",),
    "create": (
        "create",
        "campaign_create",
        "intervention_create",
        "prelevement_create",
        "echantillon_create",
        "sheet_create",
    ),
    "update": ("update", "submit", "correction"),
    "validate": ("validate", "correction_request", "revision_create", "submit", "issue"),
    "sign": ("sign", "issue", "reissue"),
    "close": ("close", "delete"),
}

NEW_ACTION_CODES = frozenset(
    code for code, _label in ACTIONS if code not in {item[0] for item in LEGACY_ACTIONS}
)

SCOPES = {
    "all_regions": "Toutes les régions",
    "own_region": "Sa région",
    "own_labs": "Son laboratoire ou ses laboratoires",
    "own_lab": "Son laboratoire",
}

LAB_SCOPES = {
    "none": "Aucun",
    "own_lab": "Mon laboratoire",
    "selected_labs": "Laboratoires sélectionnés",
    "all_labs": "Tous les laboratoires",
}

ORG_SCOPE_TO_LAB_SCOPE = {
    "all_regions": "all_labs",
    "own_region": "selected_labs",
    "own_labs": "selected_labs",
    "own_lab": "own_lab",
    "": "none",
}

MODULE_CODES = frozenset(code for code, _label in MODULES)
ACTION_CODES = frozenset(code for code, _label in ACTIONS)
LEGACY_ACTION_CODES = frozenset(code for code, _label in LEGACY_ACTIONS)
WRITE_ACTIONS = tuple(
    code for code, _label in ACTIONS if code != "view"
)
_SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def expand_legacy_actions(actions) -> frozenset[str]:
    """Ouvre uniquement les actions détaillées déjà portées par une action historique."""
    expanded: set[str] = set()
    raw = {str(action or "").strip() for action in (actions or []) if str(action or "").strip()}
    already_detailed = bool(raw & NEW_ACTION_CODES)
    for action in raw:
        if action in ACTION_CODES:
            expanded.add(action)
        if not already_detailed:
            expanded.update(LEGACY_ACTION_MAP.get(action, ()))
    return frozenset(code for code in expanded if code in ACTION_CODES)


def _grants(**modules: tuple[str, ...]) -> dict[str, frozenset[str]]:
    unknown = [code for code in modules if code not in MODULE_CODES]
    if unknown:
        raise ValueError(f"Modules inconnus: {', '.join(unknown)}")
    cleaned: dict[str, frozenset[str]] = {}
    for module_code, actions in modules.items():
        bad = [action for action in actions if action not in LEGACY_ACTION_CODES]
        if bad:
            raise ValueError(f"Actions inconnues pour {module_code}: {', '.join(bad)}")
        cleaned[module_code] = expand_legacy_actions(actions)
    return cleaned


POST_LABELS = (
    ("directeur_ingenierie", "Directeur de l'ingénierie"),
    ("directeur_scientifique_technique", "Directeur scientifique et technique"),
    ("directeur_etudes_techniques", "Directeur études techniques"),
    ("responsable_scientifique_technique", "Responsable scientifique et technique"),
    ("referent_scientifique_technique", "Référent scientifique et technique"),
    ("referent_scientifique_technique_adjoint", "Référent scientifique et technique adjoint"),
    ("chef_section_laboratoire_principal", "Chef de section laboratoire principal"),
    ("chef_section_laboratoire", "Chef de section laboratoire"),
    ("technicien_laboratoire_principal", "Technicien laboratoire principal"),
    ("technicien_laboratoire_confirme", "Technicien laboratoire confirmé"),
    ("technicien_laboratoire", "Technicien laboratoire"),
    ("operateur_laboratoire", "Opérateur laboratoire"),
    ("aide_operateur_laboratoire", "Aide opérateur laboratoire"),
    ("chef_section_etudes_principal", "Chef de section études principal"),
    ("responsable_agence_etudes", "Responsable Agence Etudes"),
    ("chef_section_etudes", "Chef de section études"),
    ("technicien_etudes_principal", "Technicien études principal"),
    ("technicien_etudes_confirme", "Technicien études confirmé"),
    ("technicien_etudes", "Technicien études"),
    ("operateur_etudes", "Opérateur études"),
    ("aide_operateur_etudes", "Aide opérateur études"),
    ("chef_section_exploitation_principal", "Chef de section exploitation principal"),
    ("responsable_grand_travaux", "Responsable Grand travaux"),
    ("chef_section_exploitation", "Chef de section exploitation"),
    ("technicien_exploitation_principal", "Technicien exploitation principal"),
    ("technicien_exploitation_confirme", "Technicien exploitation confirmé"),
    ("technicien_exploitation", "Technicien exploitation"),
    ("operateur_exploitation", "Opérateur exploitation"),
    ("aide_operateur_exploitation", "Aide opérateur exploitation"),
)


POST_AUTHORIZATIONS = {
    "directeur_ingenierie": {
        "scope": "all_regions",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "validate", "sign"),
            referentiels=("view", "validate"),
            g3_calculs=("view", "validate"),
            laboratoire=("view",),
            qualite=("view", "validate"),
            admin=("view",),
        ),
    },
    "directeur_scientifique_technique": {
        "scope": "all_regions",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "validate", "sign"),
            referentiels=("view", "validate", "sign"),
            g3_calculs=("view", "validate", "sign"),
            laboratoire=("view",),
            qualite=("view", "validate"),
            admin=("view",),
        ),
    },
    "directeur_etudes_techniques": {
        "scope": "all_regions",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "validate"),
            referentiels=("view", "create", "update", "validate", "sign"),
            g3_calculs=("view", "validate"),
            laboratoire=("view",),
            qualite=("view",),
        ),
    },
    "responsable_scientifique_technique": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "create", "update", "validate", "sign"),
            referentiels=("view", "validate"),
            g3_calculs=("view", "validate", "sign"),
            laboratoire=("view", "validate"),
            qualite=("view", "validate"),
        ),
    },
    "referent_scientifique_technique": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "create", "update", "validate"),
            referentiels=("view", "create", "update", "validate"),
            referentiel_ftp=("view", "create", "update", "validate"),
            g3_calculs=("view", "create", "update", "validate", "sign"),
            laboratoire=("view", "validate"),
            qualite=("view", "create", "update"),
            admin=("view", "update"),
        ),
    },
    "referent_scientifique_technique_adjoint": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view", "create", "update"),
            referentiels=("view", "create", "update"),
            g3_calculs=("view", "create", "update", "validate"),
            laboratoire=("view",),
            qualite=("view", "create"),
        ),
    },
    "chef_section_laboratoire_principal": {
        "scope": "own_labs",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "create", "update"),
            referentiels=("view",),
            g3_calculs=("view",),
            laboratoire=("view", "create", "update", "validate", "close"),
            qualite=("view", "create", "update", "validate"),
        ),
    },
    "chef_section_laboratoire": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view", "create", "update"),
            referentiels=("view",),
            g3_calculs=("view",),
            laboratoire=("view", "create", "update", "validate", "close"),
            qualite=("view", "create", "update"),
        ),
    },
    "technicien_laboratoire_principal": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view",),
            g3_calculs=("view",),
            laboratoire=("view", "create", "update", "close"),
            qualite=("view", "update"),
        ),
    },
    "technicien_laboratoire_confirme": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            laboratoire=("view", "create", "update", "close"),
            qualite=("view", "update"),
        ),
    },
    "technicien_laboratoire": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view",),
            laboratoire=("view", "create", "update"),
            qualite=("view", "update"),
        ),
    },
    "operateur_laboratoire": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            laboratoire=("view", "create"),
        ),
    },
    "aide_operateur_laboratoire": {
        "scope": "own_lab",
        "grants": _grants(
            pilotage=("view",),
            laboratoire=("view",),
        ),
    },
    "chef_section_etudes_principal": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "create", "update"),
            referentiels=("view", "create", "update", "validate"),
            g3_calculs=("view", "create", "update", "validate"),
            laboratoire=("view",),
            qualite=("view", "create", "update", "validate"),
        ),
    },
    "responsable_agence_etudes": {
        "scope": "own_region",
        "grants": {},
    },
    "chef_section_etudes": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view", "create", "update"),
            referentiels=("view", "create", "update", "validate"),
            g3_calculs=("view", "create", "update"),
            laboratoire=("view",),
            qualite=("view", "create", "update"),
        ),
    },
    "technicien_etudes_principal": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view",),
            referentiels=("view", "create", "update"),
            g3_calculs=("view", "create", "update"),
            laboratoire=("view",),
            qualite=("view", "update"),
        ),
    },
    "technicien_etudes_confirme": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            referentiels=("view", "create", "update"),
            g3_calculs=("view", "create", "update"),
            qualite=("view", "update"),
        ),
    },
    "technicien_etudes": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            referentiels=("view", "create", "update"),
            g3_calculs=("view", "create",),
            qualite=("view", "update"),
        ),
    },
    "operateur_etudes": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            referentiels=("view", "create"),
            g3_calculs=("view",),
        ),
    },
    "aide_operateur_etudes": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            referentiels=("view",),
        ),
    },
    "chef_section_exploitation_principal": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view", "validate"),
            affaires_rst=("view", "create", "update"),
            referentiels=("view",),
            g3_calculs=("view", "create", "update", "validate"),
            laboratoire=("view",),
            qualite=("view", "create", "update", "validate"),
        ),
    },
    "responsable_grand_travaux": {
        "scope": "own_region",
        "grants": {},
    },
    "chef_section_exploitation": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view", "create", "update"),
            referentiels=("view",),
            g3_calculs=("view", "create", "update", "validate"),
            laboratoire=("view",),
            qualite=("view", "create", "update"),
        ),
    },
    "technicien_exploitation_principal": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            affaires_rst=("view",),
            g3_calculs=("view", "create", "update", "close"),
            laboratoire=("view",),
            qualite=("view", "update"),
        ),
    },
    "technicien_exploitation_confirme": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            g3_calculs=("view", "create", "update", "close"),
            qualite=("view", "update"),
        ),
    },
    "technicien_exploitation": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            g3_calculs=("view", "create", "update"),
            qualite=("view", "update"),
        ),
    },
    "operateur_exploitation": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            g3_calculs=("view", "create"),
        ),
    },
    "aide_operateur_exploitation": {
        "scope": "own_region",
        "grants": _grants(
            pilotage=("view",),
            g3_calculs=("view",),
        ),
    },
}


def _legacy_superadmin_emails() -> frozenset[str]:
    return AUTHORIZATION_GRANTOR_EMAILS


def is_authorization_grantor(email: str | None) -> bool:
    """Superadministrateur : table de reprise, sinon les deux comptes déjà désignés."""
    normalized = str(email or "").strip().lower()
    if not normalized:
        return False
    try:
        from app.repositories.security_repository import SecurityRepository

        stored = SecurityRepository().list_superadministrator_emails()
        if stored is not None:
            return normalized in stored
    except Exception:
        pass
    return normalized in _legacy_superadmin_emails()


def _grants_with_ftp_default(level_code: str, grants: dict) -> dict:
    """Complète uniquement le module FTP s'il est absent d'un enregistrement déjà sauvé.

    Les actions des autres modules restent celles de l'enregistrement.
    """
    if "referentiel_ftp" in grants:
        return grants
    code_post = POST_AUTHORIZATIONS.get(level_code)
    if not code_post:
        return grants
    actions = code_post["grants"].get("referentiel_ftp")
    if not actions:
        return grants
    return {**grants, "referentiel_ftp": actions}


def _normalize_grants(raw_grants: dict | None) -> dict[str, frozenset[str]]:
    grants: dict[str, frozenset[str]] = {}
    for module_code, actions in (raw_grants or {}).items():
        if module_code not in MODULE_CODES:
            continue
        grants[module_code] = expand_legacy_actions(actions)
    return grants


def _effective_post(level_code: str, saved: dict | None) -> dict | None:
    if saved and level_code in saved:
        stored = saved[level_code]
        grants = _normalize_grants(stored.get("grants", {}))
        return {
            "scope": stored["scope"],
            "grants": _grants_with_ftp_default(level_code, grants),
            "lab_scope": stored.get("lab_scope") or "",
            "lab_codes": list(stored.get("lab_codes") or []),
            "action_scopes": dict(stored.get("action_scopes") or {}),
        }
    post = POST_AUTHORIZATIONS.get(level_code)
    if post is None:
        return None
    return {
        "scope": post["scope"],
        "grants": post["grants"],
        "lab_scope": "",
        "lab_codes": [],
        "action_scopes": {},
    }


def default_lab_scope_for_org(scope_code: str) -> str:
    return ORG_SCOPE_TO_LAB_SCOPE.get(str(scope_code or "").strip(), "none")


def catalog_payload() -> dict:
    return {
        "modules": [{"code": code, "label": label} for code, label in MODULES],
        "actions": [{"code": code, "label": label} for code, label in ACTIONS],
        "legacy_actions": [{"code": code, "label": label} for code, label in LEGACY_ACTIONS],
        "action_families": [
            {"code": code, "label": label, "actions": list(actions)}
            for code, label, actions in ACTION_FAMILIES
        ],
        "scopes": [{"code": code, "label": label} for code, label in SCOPES.items()],
        "lab_scopes": [{"code": code, "label": label} for code, label in LAB_SCOPES.items()],
        "legacy_action_map": {
            legacy: list(mapped) for legacy, mapped in LEGACY_ACTION_MAP.items()
        },
    }


def matrix_payload(saved: dict | None = None, laboratoires: list[dict] | None = None) -> dict:
    posts = []
    for code, label in POST_LABELS:
        post = _effective_post(code, saved) or {
            "scope": "own_region",
            "grants": {},
            "lab_scope": "none",
            "lab_codes": [],
            "action_scopes": {},
        }
        lab_scope = post.get("lab_scope") or default_lab_scope_for_org(post["scope"])
        posts.append({
            "code": code,
            "label": label,
            "scope_code": post["scope"],
            "scope_label": SCOPES.get(post["scope"], "Non renseigné"),
            "lab_scope_code": lab_scope,
            "lab_scope_label": LAB_SCOPES.get(lab_scope, LAB_SCOPES["none"]),
            "lab_codes": list(post.get("lab_codes") or []),
            "action_scopes": dict(post.get("action_scopes") or {}),
            "grants": {
                module_code: sorted(actions)
                for module_code, actions in post["grants"].items()
            },
        })
    return {
        **catalog_payload(),
        "customized": saved is not None,
        "laboratoires": laboratoires or [],
        "posts": posts,
    }


def _override_lookup(overrides: list[dict] | None) -> dict[tuple[str, str], bool]:
    lookup: dict[tuple[str, str], bool] = {}
    detailed_keys: set[tuple[str, str]] = set()
    legacy_rows: list[tuple[str, str, bool]] = []
    for row in overrides or []:
        module_code = str(row.get("module_code") or "")
        action_code = str(row.get("action_code") or "")
        allowed = bool(row.get("allowed"))
        if action_code in NEW_ACTION_CODES:
            detailed_keys.add((module_code, action_code))
            lookup[(module_code, action_code)] = allowed
        elif action_code in LEGACY_ACTION_CODES:
            legacy_rows.append((module_code, action_code, allowed))
            lookup[(module_code, action_code)] = allowed
        elif action_code in ACTION_CODES:
            lookup[(module_code, action_code)] = allowed
    for module_code, action_code, allowed in legacy_rows:
        for mapped in LEGACY_ACTION_MAP.get(action_code, ()):
            key = (module_code, mapped)
            if key not in detailed_keys and key not in lookup:
                lookup[key] = allowed
    return lookup


def resolve_authorizations(
    employment_level_code: str | None,
    email: str | None,
    overrides: list[dict] | None = None,
    saved: dict | None = None,
    *,
    user_lab_scope: str | None = None,
    user_lab_codes: list[str] | None = None,
    user_action_scopes: dict | None = None,
) -> dict:
    level_code = str(employment_level_code or "").strip().lower()
    post = _effective_post(level_code, saved)
    superadmin = is_authorization_grantor(email)
    scope_code = post["scope"] if post else ""
    post_grants = {} if post is None else post["grants"]
    post_lab_scope = (post or {}).get("lab_scope") or default_lab_scope_for_org(scope_code)
    post_lab_codes = list((post or {}).get("lab_codes") or [])
    post_action_scopes = dict((post or {}).get("action_scopes") or {})
    lab_scope_code = str(user_lab_scope or "").strip() or post_lab_scope or "none"
    lab_codes = list(user_lab_codes) if user_lab_codes is not None else post_lab_codes
    action_scopes = {**post_action_scopes, **(user_action_scopes or {})}

    cells = []
    override_map = _override_lookup(overrides)
    exact_overrides = {
        (str(row.get("module_code") or ""), str(row.get("action_code") or "")): bool(row.get("allowed"))
        for row in (overrides or [])
    }
    for module_code, _module_label in MODULES:
        for action_code, _action_label in ACTIONS:
            from_post = action_code in post_grants.get(module_code, ())
            key = (module_code, action_code)
            if key in exact_overrides:
                allowed = exact_overrides[key]
                override = allowed
                origin = "accorde_individuel" if allowed else "retire_individuel"
                state = "autorise" if allowed else "interdit"
            elif key in override_map:
                allowed = override_map[key]
                override = allowed
                origin = "correspondance_historique"
                state = "autorise" if allowed else "interdit"
            else:
                allowed = from_post
                override = None
                origin = "heritage_poste"
                state = "herite"
            cell_scope = action_scopes.get(f"{module_code}.{action_code}") or lab_scope_code
            cells.append({
                "module_code": module_code,
                "action_code": action_code,
                "from_post": from_post,
                "override": override,
                "allowed": allowed,
                "origin": origin,
                "state": state,
                "lab_scope_code": cell_scope if cell_scope in LAB_SCOPES else "none",
            })

    return {
        "scope_code": scope_code,
        "scope_label": SCOPES.get(scope_code, "Non renseigné"),
        "lab_scope_code": lab_scope_code if lab_scope_code in LAB_SCOPES else "none",
        "lab_scope_label": LAB_SCOPES.get(lab_scope_code, LAB_SCOPES["none"]),
        "lab_codes": lab_codes,
        "full_control": superadmin,
        "superadmin": superadmin,
        "cells": cells,
    }


def cell_allowed(resolved: dict | None, module_code: str, action_code: str) -> bool:
    if not resolved:
        return False
    wanted = str(action_code or "")
    if any(
        cell.get("module_code") == module_code
        and cell.get("action_code") == wanted
        and cell.get("allowed")
        for cell in resolved.get("cells") or []
    ):
        return True
    # Un appel historique « create » reste vrai si la création détaillée
    # correspondante est ouverte. L'inverse n'est pas automatique ici :
    # la résolution a déjà reporté les actions historiques.
    if wanted in LEGACY_ACTION_MAP:
        return any(
            cell.get("module_code") == module_code
            and cell.get("action_code") in LEGACY_ACTION_MAP[wanted]
            and cell.get("allowed")
            for cell in resolved.get("cells") or []
        )
    return False


def cell_record(resolved: dict | None, module_code: str, action_code: str) -> dict | None:
    if not resolved:
        return None
    for cell in resolved.get("cells") or []:
        if cell.get("module_code") == module_code and cell.get("action_code") == action_code:
            return cell
    return None


def module_http_allowed(resolved: dict | None, module_code: str, method: str) -> bool:
    """Lecture : voir. Écriture : une action d'écriture du même module.

    La création d'un objet reste contrôlée ensuite par l'action détaillée.
    La validation seule n'accorde pas la création.
    """
    if str(method or "").upper() in _SAFE_HTTP_METHODS:
        if module_code == "admin" and resolved and resolved.get("superadmin"):
            return True
        return cell_allowed(resolved, module_code, "view")
    if module_code == "admin" and resolved and resolved.get("superadmin"):
        return True
    return any(cell_allowed(resolved, module_code, action) for action in WRITE_ACTIONS)
