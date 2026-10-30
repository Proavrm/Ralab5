"""La sélection d'annexe ne reprend pas une série nommée ni tous les calculs d'une demande."""

from app.services.avis_technique_docx_export import select_annexe_calcul_ids


def test_named_series_is_not_an_automatic_annex():
    calculations = [
        {"id": 1, "nom_calcul": "D2/C1 CAM1", "type_calcul": "alize"},
        {"id": 2, "nom_calcul": "Variante retenue", "type_calcul": "alize", "a_retenir": True},
        {"id": 3, "nom_calcul": "Autre", "type_calcul": "alize", "pour_impression": False},
    ]
    assert select_annexe_calcul_ids({}, calculations) == [2]


def test_explicit_ids_ignore_retention_and_status():
    calculations = [
        {"id": 9, "nom_calcul": "CAM1", "statut": "Brouillon", "a_retenir": False},
    ]
    assert select_annexe_calcul_ids({"calcul_ids": [9, "10"]}, calculations) == [9, 10]


def test_empty_binding_does_not_dump_the_demande():
    calculations = [
        {"id": 4, "nom_calcul": "CAM1", "type_calcul": "alize", "a_retenir": True},
    ]
    assert select_annexe_calcul_ids(
        {"calcul_ids": [], "auto_from_binding": True},
        calculations,
    ) == []
