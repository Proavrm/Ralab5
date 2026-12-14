"""Éditions natives de la structure retenue pour le courrier de 2026-RA-078.

N'écrit pas le moteur. Ne crée pas d'avis ni de note technique.
Ne modifie pas les calculs 138 à 144.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import fitz

BACKEND = Path(sys.executable).resolve().parents[2]
if BACKEND.name != "current_fastapi":
    raise SystemExit(f"Interpréteur inattendu : {BACKEND}")
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)
for raw in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
os.environ["RALAB_DB_ENGINE"] = "postgres"
os.environ["RALAB_DB_PURPOSE"] = "development"
os.environ["RALAB_ALLOW_DEV_DATABASE"] = "1"

from app.models.calculs import (
    AlizeLayerSchema,
    AlizePayloadUpdateSchema,
    CalculationCreateSchema,
    CalculationUpdateSchema,
)
from app.repositories.affaires_rst_repository import AffairesRstRepository
from app.repositories.calculs_repository import CalculsRepository
from app.repositories.demande_documents_repository import DemandeDocumentsRepository
from app.repositories.demandes_rst_repository import DemandesRstRepository
from app.services.alize_fiche_export import _thermal_pdf_bytes, build_annexe_pdf_bytes
from app.services.demande_document_storage_service import save_affaire_document
from app.services.frost_materials import normative_properties
from app.services.traced_value import traced

NOM = "Structure retenue BBDr 4 / GNT perméable 34 / réservoir 30 / sol 10"
IR_SOURCE = (
    "NF P 98-086:2019 tableau B.9, station Vichy, département 03, "
    "hiver rigoureux non exceptionnel, période 1951-1997."
)
AN_SOURCE = (
    "NF P 98-086:2019 tableau C.9, An = 12 pour un granulat non traité. "
    "hn = 0 : aucune couche non gélive, donc Qng = 0."
)
QG_SOURCE = (
    "Classe indicative SGp du tableau C.5 pour un (C1)A3 sans essai de gonflement, "
    "p = 0,4. Équation 13 : Qg = 2,5. Ce n'est pas une mesure. "
    "Le scénario conservateur Qg = 0 n'est pas la lecture retenue de cette édition."
)
QM_SOURCE = "NF P 98-086:2019 §6.2.1.5 : 4 cm de couches liées, QM = 0."
BB_SOURCE = "saisie d'hypothèse : ligne BB des tableaux D.16 et H.2 appliquée au BBDr, qui n'a pas de ligne propre"
GNT_SOURCE = "saisie d'hypothèse : ligne GNT du tableau D.16. Le 0/20 perméable n'a pas de mesure thermique."
RES_SOURCE = "saisie d'hypothèse : ligne GNT appliquée au matériau réservoir, absent du tableau D.16."


def thermal_layer(name: str, thickness_m: float, props: dict, source: str, a: float, b: float) -> dict:
    def field(value: float, unit: str) -> dict:
        return traced(value, unit, source_type="assumed", status="to_confirm", source_reference=source)

    return {
        "materiau": name,
        "epaisseur_m": thickness_m,
        "rho_d": field(props["rho"], "kg/m³"),
        "w_pct": field(props["w_pct"], "%"),
        "lambda_u": field(props["lambda_ng"], "W/(m·K)"),
        "lambda_f": field(props["lambda_g"], "W/(m·K)"),
        "a": a,
        "b": b,
        "source_reference": source,
    }


def snapshot(calculs: CalculsRepository, calc_id: int) -> tuple:
    detail = calculs.get(calc_id)
    results = (detail.alize or {}).get("results") or {}
    return (
        detail.reference,
        detail.statut,
        results.get("mechanical_input_signature"),
        results.get("result_status"),
    )


def main() -> None:
    calculs = CalculsRepository()
    affaires = AffairesRstRepository()
    demandes = DemandesRstRepository()
    affaire = affaires.get_by_uid(188)
    demande = demandes.get_by_uid(439)
    if affaire.reference != "2026-RA-078" or affaire.statut != "En cours":
        raise SystemExit(f"Affaire inattendue : {affaire.reference} {affaire.statut}")
    if demande.reference != "2026-RST-D0069" or demande.statut != "En Cours":
        raise SystemExit(f"Demande inattendue : {demande.reference} {demande.statut}")
    before = {calc_id: snapshot(calculs, calc_id) for calc_id in range(138, 145)}
    if any(item.nom_calcul == NOM for item in calculs.list_calculations(demande_id=439)):
        raise SystemExit("La fiche de cette structure existe déjà")

    created = calculs.create(
        CalculationCreateSchema(
            type_calcul="alize",
            nom_calcul=NOM,
            demande_id=439,
            ouvrage="Lotissement OAP Croix Saint-Georges à Gannat",
            zone_label="Voiries du lotissement",
            auteur="Marco Pereira",
            general={
                "a_retenir": True,
                "pour_impression": False,
                "reserves": [
                    "Le taux mécanique est celui du CAM 0,5. Le CAM 1,0 est une sensibilité du même εz.",
                    "Le point lu est le sommet du sol. Ce n'est pas une classe de plate-forme ni un EV2.",
                    "La classe de gel SGp et Qg = 2,5 sont indicatifs, sans essai de gonflement.",
                    "Le BBDr et le réservoir n'ont pas de ligne thermique propre.",
                    "La réduction du réservoir reste soumise à la validation hydraulique.",
                    "Le gel n'est pas une conformité réglementaire.",
                ],
            },
        ),
        user_name="Marco Pereira",
    )
    layers = [
        AlizeLayerSchema(
            ordre=1,
            fonction="Roulement",
            fonction_structurale="roulement",
            materiau="BBDr",
            famille="bitumineux",
            formulation="Hydrovia 50/70, BBDr 0/6 classe 1",
            epaisseur=4,
            module=3000,
            poisson=0.35,
            temperature_calcul=15,
            frequence=10,
            interface_inf="semi-collé",
            from_library=False,
            modified_manually=True,
            justification="Module de bibliothèque 3 000 MPa. Hypothèse, non mesuré sur la formulation Hydrovia.",
            meta={"hypothesis_status": "a_confirmer"},
        ),
        AlizeLayerSchema(
            ordre=2,
            fonction="Base",
            materiau="GNT sableuse perméable 0/20",
            famille="gnt",
            epaisseur=34,
            module=150,
            poisson=0.35,
            interface_inf="collé",
            from_library=False,
            modified_manually=True,
            justification="Module de 150 MPa retenu par hypothèse. La progression D.1 depuis le sol de 10 MPa ne produit pas cette valeur.",
            meta={"hypothesis_status": "a_confirmer"},
        ),
        AlizeLayerSchema(
            ordre=3,
            fonction="Fondation",
            materiau="Materiau reservoir",
            famille="drainant",
            epaisseur=30,
            module=100,
            poisson=0.35,
            interface_inf="collé",
            from_library=False,
            modified_manually=True,
            justification="Module de 100 MPa retenu par hypothèse. Épaisseur soumise à la validation hydraulique.",
            meta={"hypothesis_status": "a_confirmer"},
        ),
    ]
    calculs.update_alize(
        created.id,
        AlizePayloadUpdateSchema(
            layers=layers,
            platform={
                "poisson": 0.35,
                "module_source": "explicit",
                "commentaire": "Module de Young du sol support, 10 MPa. Ce n'est ni un EV2 ni une classe de plate-forme.",
                "arase": {"E": 10, "module": 10, "module_source": "explicit"},
            },
            traffic={
                "mja_pl": 5,
                "croissance_pct": 0,
                "duree_ans": 20,
                "cam": 0.5,
                "risque": 12,
                "progression": "geometrique",
                "commentaire": "Trafic de calcul CAM 0,5. La sensibilité CAM 1,0 du même εz est 93,01 %.",
            },
            params={"charge_type": "jumelage_fr", "temperature": 15, "norme": "NF P98-086", "cam": 0.5, "risque": 12},
        ),
        user_name="Marco Pereira",
    )
    executed = calculs.run_complet(created.id, user_name="Marco Pereira")
    results = (executed.alize or {}).get("results") or {}
    taux = float(results.get("taux_ez_pct"))
    if abs(taux - 79.74) > 0.05 or abs(float(results.get("epsZ_calc")) - 1444.84) > 0.05:
        raise SystemExit(f"Résultat mécanique inattendu : {results.get('epsZ_calc')} {taux}")

    bb = normative_properties("BB")
    gnt = normative_properties("GNT")
    gel = {
        "ir": traced(115.0, "°C.j", source_type="document", status="document", source_reference=IR_SOURCE),
        "an": traced(12.0, "(°C.j)^0.5 / m", source_type="normative", status="normative", source_reference=AN_SOURCE),
        "hn_m": traced(0.0, "m", source_type="project_reference", status="project_reference", source_reference="Aucune couche non gélive. hn = 0."),
        "qg": traced(2.5, "(°C.j)^0.5", source_type="assumed", status="to_confirm", source_reference=QG_SOURCE),
        "qm": traced(0.0, "(°C.j)^0.5", source_type="normative", status="normative", source_reference=QM_SOURCE),
        "mode_gel": "simplifie_h9",
        "thermal_layers_mode": "user_input",
        "sol_a_assumed": False,
        "thermal_layers": [
            thermal_layer("BBDr", 0.04, bb, BB_SOURCE, 0.8, 6.0),
            thermal_layer("GNT sableuse perméable 0/20", 0.34, gnt, GNT_SOURCE, 0.8, 10.0),
            thermal_layer("Materiau reservoir", 0.30, gnt, RES_SOURCE, 0.8, 10.0),
        ],
    }
    calculs.update_alize(created.id, AlizePayloadUpdateSchema(gel=gel), user_name="Marco Pereira")
    gel_done = calculs.run_gel(created.id, user_name="Marco Pereira")
    gel_results = ((gel_done.alize or {}).get("results") or {}).get("gel") or {}
    ia = float((gel_results.get("IA_simplifiee") or {}).get("value"))
    ir = float((gel_results.get("IR") or gel_results.get("ir") or {}).get("value"))
    if abs(ia - 167.5) > 0.05 or abs(ir - 115.0) > 0.01:
        raise SystemExit(f"Résultat de gel inattendu : IA {ia} IR {ir}")
    if gel_done.statut != "À vérifier":
        gel_done = calculs.update(
            created.id,
            CalculationUpdateSchema(statut="À vérifier"),
            user_name="Marco Pereira",
        )

    if affaires.get_by_uid(188).statut != "En cours" or demandes.get_by_uid(439).statut != "En Cours":
        raise SystemExit("Le statut de l'affaire ou de la demande a changé")
    for calc_id, previous in before.items():
        if snapshot(calculs, calc_id) != previous:
            raise SystemExit(f"Le calcul {calc_id} a été modifié")

    combined = build_annexe_pdf_bytes(gel_done)
    thermal = _thermal_pdf_bytes(gel_done)
    full = fitz.open(stream=combined, filetype="pdf")
    thermal_doc = fitz.open(stream=thermal, filetype="pdf")
    mechanical_count = full.page_count - thermal_doc.page_count
    if mechanical_count < 1:
        raise SystemExit("La partie mécanique de l'édition native est introuvable")
    mechanical = fitz.open()
    mechanical.insert_pdf(full, from_page=0, to_page=mechanical_count - 1)
    mechanical_bytes = mechanical.tobytes()
    thermal_bytes = thermal
    mechanical_text = "".join(page.get_text() for page in mechanical)
    thermal_text = "".join(page.get_text() for page in thermal_doc)
    mechanical.close()
    thermal_doc.close()
    full.close()
    if "79,7" not in mechanical_text or "34" not in mechanical_text:
        raise SystemExit("Le PDF mécanique ne contient pas le taux ou l'épaisseur attendus")
    if "167,5" not in thermal_text and "167,50" not in thermal_text:
        raise SystemExit("Le PDF de gel ne contient pas l'indice admissible 167,5")
    if "115" not in thermal_text:
        raise SystemExit("Le PDF de gel ne contient pas l'indice de référence")

    documents = DemandeDocumentsRepository()
    archived = []
    for filename, payload in (
        ("2026-RA-078_rapport_dimensionnement_mecanique.pdf", mechanical_bytes),
        ("2026-RA-078_rapport_verification_gel_HRNE.pdf", thermal_bytes),
    ):
        saved = save_affaire_document("2026-RA-078", payload, filename)
        registered = documents.append_for_demande(
            439,
            {
                "document_type": "Autre",
                "stored_path": saved["stored_path"],
                "version": saved["version"],
                "comment": "Édition native RaLab5 de la structure retenue. Pas une note technique.",
            },
        )
        archived.append({"fichier": saved["version"], "chemin": saved["stored_path"], "uid": registered["uid"]})

    print(json.dumps({
        "id": gel_done.id,
        "reference": gel_done.reference,
        "statut": gel_done.statut,
        "epsZ": results.get("epsZ_calc"),
        "taux_cam_0_5": taux,
        "ia": ia,
        "ir": ir,
        "signature": results.get("mechanical_input_signature"),
        "pdf": archived,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
