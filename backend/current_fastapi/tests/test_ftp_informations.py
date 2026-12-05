"""Extraction documentaire intégrale, sans analyse technique."""
from app.services.ftp_catalogue_import import control_catalogue_json
from app.services.ftp_dossier import documentary_situation
from app.services.ftp_informations import expand_informations


def test_une_cellule_vide_n_est_pas_nulle_et_une_croix_reste_une_croix():
    items = expand_informations("Compactage", "x", "essai")
    assert items == [{
        "intitule": "Compactage",
        "valeur": "x",
        "unite": "",
        "groupe": "essai",
        "etat": "renseigne",
    }]
    assert expand_informations("Filler", "")[0]["etat"] == "vide"
    assert expand_informations("Filler", None) == []
    assert expand_informations("Dosage", 0)[0]["valeur"] == "0"


def test_les_divergences_et_les_colonnes_libres_sont_conservees():
    class Connection:
        def execute(self, *_args, **_kwargs):
            return self

        def fetchall(self):
            return []

        def fetchone(self):
            return None

    controlled = control_catalogue_json(Connection(), {
        "identification_proposee": "P2R",
        "references": [{
            "code": "160",
            "designation": "Grave bitume",
            "designation_francaise": "GB 0/14 CL 4 - 30% AE",
            "designation_europeenne": "EB 14 ASSISE 50/70 30% AE",
            "date_formulation": "2019-04-02",
            "code_provenance": "A",
            "legende": "A = carrière autorisée",
            "fraisat": "30 %",
            "filler": "",
            "dosage_liant": "4,2 %",
            "compactage": "x",
            "observation": "voir note 2",
            "absent": None,
        }],
    })
    reference = controlled["references"][0]
    assert reference["appellation_francaise"] == "GB 0/14 CL 4 - 30% AE"
    assert reference["appellation_europeenne"] == "EB 14 ASSISE 50/70 30% AE"
    stored = {item["intitule"]: item for item in reference["informations"]}
    assert stored["date_formulation"]["valeur"] == "2019-04-02"
    assert stored["code_provenance"]["groupe"] == "provenance"
    assert stored["legende"]["valeur"] == "A = carrière autorisée"
    assert stored["fraisat"]["valeur"] == "30 %"
    assert stored["filler"]["etat"] == "vide"
    assert stored["dosage_liant"]["groupe"] == "liant"
    assert stored["compactage"]["valeur"] == "x"
    assert stored["observation"]["groupe"] == "observation"
    assert "absent" not in stored
    assert any("à confirmer" in item for item in controlled["avertissements"])
    assert not any(item.startswith("Champ ignoré") for item in controlled["avertissements"])


def test_les_actions_suivent_l_etat_reel_des_quatre_documents_de_recette():
    catalogue = documentary_situation(nature_depot="catalogue", liens=[], catalogue_references=0)
    assert catalogue["libelle"] == "À importer / En cours de vérification"
    assert catalogue["actions"] == ["original", "reprendre_catalogue"]

    imported = documentary_situation(
        liens=[{"nature": "catalogue_production", "catalogue_id": 2}],
        catalogue_references=30,
    )
    assert imported["libelle"] == "Importé"
    assert imported["actions"] == ["original", "ouvrir_catalogue", "ajouter_revision"]
    assert imported["catalogue_id"] == 2

    published = documentary_situation(
        liens=[{"nature": "technique", "catalogue_id": None}],
        publication={"statut": "publiee", "produit_id": 2, "disponibilite": "disponible"},
    )
    assert published["libelle"] == "Publiée"
    assert published["actions"] == ["original", "ouvrir_ftp", "ajouter_revision"]
    assert "reprendre_catalogue" not in published["actions"]

    withdrawn = documentary_situation(
        publication={"statut": "archivee", "produit_id": 1, "disponibilite": "disponible"},
    )
    assert withdrawn["libelle"] == "Retirée"
    assert withdrawn["actions"] == ["original", "historique"]
