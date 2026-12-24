from app.services.post_authorizations import (
    cell_allowed,
    expand_legacy_actions,
    is_authorization_grantor,
    module_http_allowed,
    resolve_authorizations,
)


def test_adjoint_sees_own_region_and_can_prepare_g3():
    resolved = resolve_authorizations("referent_scientifique_technique_adjoint", "crigo@guintoli.fr", [])
    cells = {(cell["module_code"], cell["action_code"]): cell for cell in resolved["cells"]}

    assert resolved["scope_code"] == "own_region"
    assert cells[("g3_calculs", "validate")]["allowed"] is True
    assert cells[("g3_calculs", "sign")]["allowed"] is False
    assert cells[("admin", "view")]["allowed"] is False


def test_referent_can_open_admin_of_his_scope():
    resolved = resolve_authorizations("referent_scientifique_technique", "quelquun@example.fr", [])
    cells = {(cell["module_code"], cell["action_code"]): cell for cell in resolved["cells"]}

    assert cells[("admin", "view")]["allowed"] is True
    assert cells[("admin", "update")]["allowed"] is True
    assert cells[("admin", "create")]["allowed"] is False


def test_technician_can_modify_quality():
    resolved = resolve_authorizations("technicien_laboratoire", "jdechevre@guintoli.fr", [])
    cells = {(cell["module_code"], cell["action_code"]): cell for cell in resolved["cells"]}

    assert cells[("qualite", "view")]["allowed"] is True
    assert cells[("qualite", "update")]["allowed"] is True
    assert cells[("qualite", "validate")]["allowed"] is False


def test_user_exception_overrides_the_post():
    resolved = resolve_authorizations(
        "aide_operateur_laboratoire",
        "aide@example.fr",
        [{"module_code": "qualite", "action_code": "view", "allowed": True}],
    )
    cells = {(cell["module_code"], cell["action_code"]): cell for cell in resolved["cells"]}

    assert cells[("qualite", "view")]["from_post"] is False
    assert cells[("qualite", "view")]["allowed"] is True
    assert cells[("qualite", "view")]["override"] is True
    assert cells[("qualite", "view")]["origin"] == "accorde_individuel"


def test_etudes_and_exploitation_posts_are_in_the_matrix():
    from app.services.post_authorizations import matrix_payload

    codes = {post["code"] for post in matrix_payload()["posts"]}
    assert "technicien_etudes" in codes
    assert "operateur_etudes" in codes
    assert "technicien_exploitation" in codes
    assert "operateur_exploitation" in codes
    assert "responsable_agence_etudes" in codes
    assert "responsable_grand_travaux" in codes

    etudes = resolve_authorizations("technicien_etudes", "etudes@example.fr", [])
    exploitation = resolve_authorizations("technicien_exploitation", "exploit@example.fr", [])
    etudes_cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in etudes["cells"]}
    exploitation_cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in exploitation["cells"]}

    assert etudes_cells[("referentiels", "update")] is True
    assert exploitation_cells[("referentiels", "update")] is False
    assert exploitation_cells[("g3_calculs", "update")] is True
    assert etudes["scope_code"] == "own_region"
    assert exploitation["scope_code"] == "own_region"


def test_new_posts_have_no_automatic_rights():
    agence = resolve_authorizations("responsable_agence_etudes", "agence@example.fr", [])
    travaux = resolve_authorizations("responsable_grand_travaux", "travaux@example.fr", [])
    assert all(cell["allowed"] is False for cell in agence["cells"])
    assert all(cell["allowed"] is False for cell in travaux["cells"])


def test_saved_post_replaces_the_code_default():
    saved = {
        "operateur_laboratoire": {
            "scope": "own_lab",
            "grants": {"laboratoire": {"view", "create", "update"}},
        }
    }
    resolved = resolve_authorizations("operateur_laboratoire", "operateur@example.fr", [], saved)
    cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in resolved["cells"]}

    assert resolved["scope_code"] == "own_lab"
    assert cells[("laboratoire", "update")] is True
    assert cells[("laboratoire", "sheet_create")] is True
    assert cells[("pilotage", "view")] is False


def test_ftp_module_keeps_other_grants_unchanged():
    referent = resolve_authorizations("referent_scientifique_technique", "quelquun@example.fr", [])
    technician = resolve_authorizations("technicien_laboratoire", "jdechevre@guintoli.fr", [])
    referent_cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in referent["cells"]}
    technician_cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in technician["cells"]}

    assert referent_cells[("referentiel_ftp", "view")] is True
    assert referent_cells[("referentiel_ftp", "create")] is True
    assert referent_cells[("referentiel_ftp", "update")] is True
    assert referent_cells[("referentiel_ftp", "validate")] is True
    assert referent_cells[("admin", "update")] is True
    assert referent_cells[("referentiels", "validate")] is True
    assert technician_cells[("referentiel_ftp", "view")] is False
    assert technician_cells[("qualite", "update")] is True

    saved = {
        "referent_scientifique_technique": {
            "scope": "own_region",
            "grants": {
                "admin": {"view", "update"},
                "referentiels": {"view"},
            },
        }
    }
    resolved = resolve_authorizations(
        "referent_scientifique_technique",
        "quelquun@example.fr",
        [],
        saved,
    )
    cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in resolved["cells"]}
    assert cells[("admin", "update")] is True
    assert cells[("referentiels", "create")] is False
    assert cells[("pilotage", "view")] is False
    assert cells[("referentiel_ftp", "validate")] is True


def test_designated_administrators_keep_admin_privilege_without_operational_bypass():
    assert is_authorization_grantor("marcovrm@gmail.com") is True
    assert is_authorization_grantor("mcostapereira@nge.fr") is True
    assert is_authorization_grantor("marco@nge.fr") is False

    resolved = resolve_authorizations("referent_scientifique_technique", "marcovrm@gmail.com", [])
    cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in resolved["cells"]}
    assert resolved["full_control"] is True
    assert resolved["superadmin"] is True
    assert cells[("laboratoire", "sheet_create")] is False
    assert cells[("laboratoire", "validate")] is True
    assert module_http_allowed(resolved, "admin", "GET") is True


def test_validate_does_not_grant_sheet_create():
    resolved = resolve_authorizations("referent_scientifique_technique", "rst@example.fr", [])
    cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in resolved["cells"]}
    assert cells[("laboratoire", "validate")] is True
    assert cells[("laboratoire", "create")] is False
    assert cells[("laboratoire", "sheet_create")] is False
    assert cells[("laboratoire", "issue")] is True


def test_legacy_create_maps_to_detailed_create_actions():
    mapped = expand_legacy_actions({"create"})
    assert "sheet_create" in mapped
    assert "campaign_create" in mapped
    assert "validate" not in mapped


def test_legacy_override_is_preserved_without_extending_validate_to_create():
    resolved = resolve_authorizations(
        "aide_operateur_laboratoire",
        "aide@example.fr",
        [{"module_code": "laboratoire", "action_code": "validate", "allowed": True}],
    )
    cells = {(cell["module_code"], cell["action_code"]): cell["allowed"] for cell in resolved["cells"]}
    assert cells[("laboratoire", "validate")] is True
    assert cells[("laboratoire", "sheet_create")] is False
    assert cells[("laboratoire", "create")] is False


def test_http_access_follows_the_post_table():
    aide = resolve_authorizations("aide_operateur_laboratoire", "aide@example.fr", [])
    operateur = resolve_authorizations("operateur_laboratoire", "operateur@example.fr", [])
    technicien = resolve_authorizations("technicien_laboratoire", "tech@example.fr", [])

    assert module_http_allowed(aide, "laboratoire", "GET") is True
    assert module_http_allowed(aide, "laboratoire", "POST") is False
    assert module_http_allowed(operateur, "laboratoire", "POST") is True
    assert module_http_allowed(technicien, "laboratoire", "PATCH") is True
    assert module_http_allowed(technicien, "qualite", "GET") is True
    assert module_http_allowed(technicien, "admin", "GET") is False
    assert cell_allowed(aide, "qualite", "view") is False


def test_deny_override_is_individual_withdrawal():
    resolved = resolve_authorizations(
        "technicien_laboratoire",
        "tech@example.fr",
        [{"module_code": "laboratoire", "action_code": "create", "allowed": False}],
    )
    cells = {(cell["module_code"], cell["action_code"]): cell for cell in resolved["cells"]}
    assert cells[("laboratoire", "create")]["allowed"] is False
    assert cells[("laboratoire", "create")]["origin"] == "retire_individuel"
    assert cells[("laboratoire", "sheet_create")]["allowed"] is False
