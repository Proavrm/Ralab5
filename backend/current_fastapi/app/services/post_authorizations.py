"""Autorisations par poste, avec exceptions par utilisateur.

Le poste donne la base. Une exception enregistrée pour un email remplace
la case correspondante. Les deux comptes administrateur désignés ont le
contrôle total et sont les seuls à pouvoir enregistrer une exception.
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

ACTIONS = (
    ("view", "Voir"),
    ("create", "Créer"),
    ("update", "Modifier"),
    ("validate", "Valider"),
    ("sign", "Signer"),
    ("close", "Clôturer"),
)

SCOPES = {
    "all_regions": "Toutes les régions",
    "own_region": "Sa région",
    "own_labs": "Son laboratoire ou ses laboratoires",
    "own_lab": "Son laboratoire",
}

MODULE_CODES = frozenset(code for code, _label in MODULES)
ACTION_CODES = frozenset(code for code, _label in ACTIONS)
WRITE_ACTIONS = ("create", "update", "validate", "sign", "close")
_SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _grants(**modules: tuple[str, ...]) -> dict[str, frozenset[str]]:
    unknown = [code for code in modules if code not in MODULE_CODES]
    if unknown:
        raise ValueError(f"Modules inconnus: {', '.join(unknown)}")
    cleaned: dict[str, frozenset[str]] = {}
    for module_code, actions in modules.items():
        bad = [action for action in actions if action not in ACTION_CODES]
        if bad:
            raise ValueError(f"Actions inconnues pour {module_code}: {', '.join(bad)}")
        cleaned[module_code] = frozenset(actions)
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
    ("chef_section_etudes", "Chef de section études"),
    ("technicien_etudes_principal", "Technicien études principal"),
    ("technicien_etudes_confirme", "Technicien études confirmé"),
    ("technicien_etudes", "Technicien études"),
    ("operateur_etudes", "Opérateur études"),
    ("aide_operateur_etudes", "Aide opérateur études"),
    ("chef_section_exploitation_principal", "Chef de section exploitation principal"),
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


def is_authorization_grantor(email: str | None) -> bool:
    return str(email or "").strip().lower() in AUTHORIZATION_GRANTOR_EMAILS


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


def _effective_post(level_code: str, saved: dict | None) -> dict | None:
    if saved and level_code in saved:
        stored = saved[level_code]
        grants = {
            module_code: frozenset(actions)
            for module_code, actions in stored.get("grants", {}).items()
        }
        return {
            "scope": stored["scope"],
            "grants": _grants_with_ftp_default(level_code, grants),
        }
    return POST_AUTHORIZATIONS.get(level_code)


def matrix_payload(saved: dict | None = None) -> dict:
    posts = []
    for code, label in POST_LABELS:
        post = _effective_post(code, saved)
        posts.append({
            "code": code,
            "label": label,
            "scope_code": post["scope"],
            "scope_label": SCOPES[post["scope"]],
            "grants": {
                module_code: sorted(actions)
                for module_code, actions in post["grants"].items()
            },
        })
    return {
        **catalog_payload(),
        "customized": saved is not None,
        "posts": posts,
    }


def catalog_payload() -> dict:
    return {
        "modules": [{"code": code, "label": label} for code, label in MODULES],
        "actions": [{"code": code, "label": label} for code, label in ACTIONS],
        "scopes": [{"code": code, "label": label} for code, label in SCOPES.items()],
    }


def resolve_authorizations(
    employment_level_code: str | None,
    email: str | None,
    overrides: list[dict] | None = None,
    saved: dict | None = None,
) -> dict:
    level_code = str(employment_level_code or "").strip().lower()
    post = _effective_post(level_code, saved)
    full_control = is_authorization_grantor(email)
    scope_code = "all_regions" if full_control else (post["scope"] if post else "")
    post_grants = {} if post is None else post["grants"]

    cells = []
    override_map = {
        (str(row.get("module_code") or ""), str(row.get("action_code") or "")): bool(row.get("allowed"))
        for row in (overrides or [])
    }
    for module_code, _module_label in MODULES:
        for action_code, _action_label in ACTIONS:
            from_post = full_control or action_code in post_grants.get(module_code, ())
            key = (module_code, action_code)
            if full_control:
                allowed = True
                override = None
            elif key in override_map:
                allowed = override_map[key]
                override = allowed
            else:
                allowed = from_post
                override = None
            cells.append({
                "module_code": module_code,
                "action_code": action_code,
                "from_post": from_post,
                "override": override,
                "allowed": allowed,
            })

    return {
        "scope_code": scope_code,
        "scope_label": SCOPES.get(scope_code, "Non renseigné"),
        "full_control": full_control,
        "cells": cells,
    }


def cell_allowed(resolved: dict | None, module_code: str, action_code: str) -> bool:
    if not resolved:
        return False
    if resolved.get("full_control"):
        return True
    return any(
        cell.get("module_code") == module_code
        and cell.get("action_code") == action_code
        and cell.get("allowed")
        for cell in resolved.get("cells") or []
    )


def module_http_allowed(resolved: dict | None, module_code: str, method: str) -> bool:
    """Lecture : voir. Écriture : une action d'écriture du même module, sans découper chaque bouton."""
    if str(method or "").upper() in _SAFE_HTTP_METHODS:
        return cell_allowed(resolved, module_code, "view")
    return any(cell_allowed(resolved, module_code, action) for action in WRITE_ACTIONS)
