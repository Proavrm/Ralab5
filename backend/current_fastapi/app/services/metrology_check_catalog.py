"""Modèles de vérification issus des constats 2025/2026.

Les règles viennent des lectures du moteur. Une information ambiguë reste
une source ou un point À valider. Aucune session historique n'est créée.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from app.models.metrology_check import CheckItemWrite, CheckTemplateWrite
from app.services.metrology_check_calc import (
    apply_equipment_parameters,
    compute_value,
    dose_gaps,
    expand_parameter_definitions,
    judge_conformity,
    loads_spec,
)
from app.services.metrology_check_import import preview_check_workbook
from app.services.metrology_check_service import MetrologyCheckService
from app.services.metrology_frequency import fold_text

_CODE = re.compile(r"\b[A-Z]{2,}[A-Z0-9]*\d{2,}\b")
_TYPES = (
    ("pied a coulisse", "Pied à coulisse"),
    ("balance", "Balance"),
    ("regle", "Règle"),
    ("metre", "Mètre"),
    ("thermometre", "Thermomètre"),
    ("rapporteur", "Rapporteur"),
    ("cale", "Cale"),
)
_SKIP_LAYOUTS = {"ignoree", "sommaire", "vide"}


def sources_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "storage" / "documents" / "metrologie_sources"


def load_sources() -> list[tuple[Path, dict]]:
    root = sources_dir()
    books = []
    for path in sorted(root.glob("*.xlsx")):
        folded = fold_text(path.name)
        if "suivi" in folded or "tableau" in folded or "copie" in folded:
            continue
        books.append((path, preview_check_workbook(path)))
    return books


def _usable(preview: dict) -> list[dict]:
    return [item for item in preview["proposals"] if item.get("layout") not in _SKIP_LAYOUTS]


def _refs(proposals: list[dict]) -> str:
    found = []
    for proposal in proposals:
        for ref in proposal.get("source_references") or []:
            if ref not in found:
                found.append(ref)
    return " | ".join(found)


def _means(proposals: list[dict]) -> list[dict]:
    found = []
    seen = set()
    for proposal in proposals:
        for text in proposal.get("means") or []:
            for part in re.split(r"\s*\+\s*", str(text)):
                folded = fold_text(part)
                labels = []
                for needle, label in _TYPES:
                    if needle == "metre" and "thermometre" in folded and "metre" not in folded.replace("thermometre", ""):
                        continue
                    if needle in folded:
                        labels.append(label)
                if not labels and re.search(r"PIED|PC\d", part):
                    labels.append("Pied à coulisse")
                for label in labels:
                    if label in seen:
                        continue
                    seen.add(label)
                    found.append({
                        "type": label,
                        "source_examples": _CODE.findall(part),
                        "source_text": part.strip(),
                    })
    return found


def _find(books, needle: str) -> tuple[Path, dict]:
    for path, preview in books:
        blob = fold_text(path.name)
        if needle in blob:
            return path, preview
        for proposal in preview.get("proposals") or []:
            inside = fold_text(f"{proposal.get('equipment_type') or ''} {proposal.get('layout') or ''}")
            if needle in inside:
                return path, preview
    raise FileNotFoundError(needle)


def _sheet(preview: dict, needle: str) -> dict:
    folded = fold_text(needle)
    for proposal in _usable(preview):
        if folded in fold_text(proposal.get("sheet") or "") or folded in fold_text(proposal.get("equipment_type") or ""):
            return proposal
    raise KeyError(needle)


def _by_label(proposal: dict, needle: str) -> dict:
    folded = fold_text(needle)
    for item in proposal.get("items") or []:
        if folded in fold_text(item.get("label") or ""):
            return item
    raise KeyError(needle)


def _unit(item: dict) -> str | None:
    parsed = item.get("parsed") or {}
    unit = parsed.get("unit") or item.get("unit") or None
    return unit or None


def _nominal(item: dict):
    value = item.get("nominal_value")
    return None if value in {None, ""} else str(value)


def _bounds(item: dict) -> tuple:
    parsed = item.get("parsed") or {}
    if item.get("tolerance_status") != "parsed":
        return None, None
    return parsed.get("tolerance_min"), parsed.get("tolerance_max")


def _measured(item: dict, *, formula=None, count=None, label=None, key=None, group=None, mode="fixed", auto=None, scope="value") -> CheckItemWrite:
    low, high = _bounds(item)
    status = item.get("tolerance_status")
    return CheckItemWrite(
        item_key=key,
        label=label or item["label"],
        group_key=group,
        unit=_unit(item),
        nominal_value=_nominal(item),
        tolerance_min=low,
        tolerance_max=high,
        tolerance_text=item.get("source_tolerance") or None,
        measurement_count=int(count if count is not None else item.get("measurement_count") or 1),
        measurement_count_mode=mode,
        formula=formula,
        result_kind="calculated" if formula else "numeric",
        auto_conform=bool(status == "parsed") if auto is None else auto,
        conformity_scope=scope,
        required=True,
    )


def _base(key: str, name: str, equipment_type: str, path: Path, proposals: list[dict], items, **extra) -> CheckTemplateWrite:
    pending = extra.pop("pending_points", [])
    warnings = list(extra.pop("source_warnings", []))
    return CheckTemplateWrite(
        name=name,
        equipment_type=equipment_type,
        control_type="Vérification interne",
        normative_reference=_refs(proposals) or None,
        review_status="a_valider" if pending else "brouillon",
        catalog_key=key,
        source_file=path.name,
        source_sheets=[item.get("sheet") for item in proposals if item.get("sheet")],
        analyzed_on=date.today().isoformat(),
        source_warnings=warnings,
        required_means=_means(proposals),
        parameter_definitions=extra.pop("parameter_definitions", []),
        pending_points=pending,
        items=items,
        active=True,
    )


def build_specs(books: list[tuple[Path, dict]] | None = None) -> list[CheckTemplateWrite]:
    books = books if books is not None else load_sources()
    return [
        _dame(books),
        _plateau(books),
        _regle(books),
        _disque(books),
        _moule(books),
        _plaque(books),
        _anneau(books),
        _tamis(books),
        _dewar(books),
        _benkelman(books),
        _casagrande(books),
        _cone(books),
        _bleu(books),
        _bac(books),
    ]


def _dame(books) -> CheckTemplateWrite:
    path, preview = _find(books, "proctor")
    proposals = _usable(preview)
    normale = _sheet(preview, "normale")
    modifiee = _sheet(preview, "modifie")
    height_n = _by_label(normale, "hauteur")
    diameter_n = _by_label(normale, "diametre")
    mass_n = _by_label(normale, "masse")
    height_m = _by_label(modifiee, "hauteur")
    mass_m = _by_label(modifiee, "masse")

    def half(item):
        low, high = _bounds(item)
        return None if low is None or high is None else round((high - low) / 2, 4)

    definitions = [
        {"key": "type_dame", "label": "Type", "kind": "choice", "options": ["Normal", "Modifié"]},
        {"key": "hauteur_chute", "label": "Hauteur de chute", "unit": "mm", "variant_of": "type_dame",
         "values": {"Normal": float(height_n["nominal_value"]), "Modifié": float(height_m["nominal_value"])},
         "source_text": f"{height_n['source_tolerance']} | {height_m['source_tolerance']}"},
        {"key": "diametre", "label": "Diamètre", "unit": _unit(diameter_n) or "mm", "variant_of": "type_dame",
         "values": {"Normal": float(diameter_n["nominal_value"]), "Modifié": float(_by_label(modifiee, "diametre")["nominal_value"])},
         "source_text": diameter_n["source_tolerance"]},
        {"key": "masse", "label": "Masse", "unit": _unit(mass_n) or "g", "variant_of": "type_dame",
         "values": {"Normal": float(mass_n["nominal_value"]), "Modifié": float(mass_m["nominal_value"])},
         "source_text": f"{mass_n['source_tolerance']} | {mass_m['source_tolerance']}"},
        {"key": "tolerance_hauteur", "label": "Tolérance hauteur", "unit": "mm", "default": half(height_n), "source_text": height_n["source_tolerance"]},
        {"key": "tolerance_diametre", "label": "Tolérance diamètre", "unit": "mm", "default": half(diameter_n), "source_text": diameter_n["source_tolerance"]},
        {"key": "tolerance_masse", "label": "Tolérance masse", "unit": "g", "default": half(mass_n), "source_text": mass_n["source_tolerance"]},
    ]
    items = [
        CheckItemWrite(item_key="hauteur_chute", label="Hauteur de chute", unit="mm", measurement_count=3, formula="moyenne", result_kind="calculated", auto_conform=True,
                       parameter_bindings={"nominal_value": "hauteur_chute", "tolerance_half": "tolerance_hauteur"},
                       description="Moyenne de toutes les lectures. La formule Excel partielle n'est pas la règle."),
        CheckItemWrite(item_key="diametre", label="Diamètre de la dame", unit=_unit(diameter_n), measurement_count=3, formula="moyenne", result_kind="calculated", auto_conform=True,
                       parameter_bindings={"nominal_value": "diametre", "tolerance_half": "tolerance_diametre"}),
        CheckItemWrite(item_key="masse", label="Masse de la dame", unit=_unit(mass_n) or "g", measurement_count=3, formula="moyenne", result_kind="calculated", auto_conform=True,
                       parameter_bindings={"nominal_value": "masse", "tolerance_half": "tolerance_masse"}),
    ]
    return _base(
        "dame_proctor", "Dame Proctor", "Dame Proctor", path, proposals, items,
        parameter_definitions=definitions,
        source_warnings=["Les formules Excel de moyenne qui ne couvrent pas toutes les cellules ne sont pas reprises."],
    )


def _plateau(books) -> CheckTemplateWrite:
    path, preview = _find(books, "gonflement")
    sheet = _sheet(preview, "plateau")
    items = [
        _measured(_by_label(sheet, "diametre"), formula="moyenne"),
        _measured(_by_label(sheet, "masse")),
        _measured(_by_label(sheet, "nombre")),
        _measured(_by_label(sheet, "diametre des trous"), formula="moyenne"),
    ]
    return _base("plateau_gonflement", "Plateau de gonflement", "Plateau de gonflement", path, _usable(preview), items)


def _regle(books) -> CheckTemplateWrite:
    path, preview = _find(books, "araser")
    sheet = _usable(preview)[0]
    order = ("largeur", "longueur", "epaisseur de", "biseau", "angle")
    items = [_measured(_by_label(sheet, needle)) for needle in order]
    return _base(
        "regle_araser", "Règle à araser", "Règle à araser", path, _usable(preview), items,
        source_warnings=["Les longueurs et épaisseurs hors tolérance des constats restent dans l'historique. Elles ne modifient pas la règle."],
    )


def _disque(books) -> CheckTemplateWrite:
    path, preview = _find(books, "espacement")
    sheet = _usable(preview)[0]
    items = [
        _measured(_by_label(sheet, "diametre"), formula="moyenne"),
        _measured(_by_label(sheet, "paisseur"), formula="moyenne"),
    ]
    return _base("disque_cbr", "Disque d'espacement CBR", "Disque d'espacement CBR", path, _usable(preview), items)


def _moule(books) -> CheckTemplateWrite:
    path, preview = _find(books, "fendu")
    sheet = _usable(preview)[0]
    composite = next(item for item in sheet["items"] if "nombre" in fold_text(item["label"]) and "diametre" in fold_text(item["label"]))
    diameter = next(item for item in sheet["items"] if fold_text(item["label"]).replace(" ", "").startswith("2"))
    items = [
        _measured(_by_label(sheet, "rehausse"), formula="moyenne"),
        _measured(_by_label(sheet, "diametre interieur"), formula="moyenne"),
        _measured(_by_label(sheet, "hauteur du moule"), formula="moyenne"),
        _measured(
            _by_label(sheet, "embase"),
            formula="lecture_ou_difference",
            mode="session",
            label="Épaisseur de l'embase",
        ),
        _measured(composite, label="Nombre de trous de l'embase", key="nombre_trous"),
        _measured(diameter, label="Diamètre des trous de l'embase", key="diametre_trous", formula="moyenne"),
    ]
    return _base(
        "moule_cbr", "Moule CBR fendu", "Moule CBR fendu", path, _usable(preview), items,
        source_warnings=["La ligne source « Nombre et diamètre des trous de l'embase » est enregistrée en deux critères."],
    )


def _plaque(books) -> CheckTemplateWrite:
    path, preview = _find(books, "plaque")
    sheet = _usable(preview)[0]
    source = sheet["items"][0]
    items = [CheckItemWrite(
        item_key="diametre",
        label="Diamètre",
        unit="mm",
        nominal_value=str(source.get("nominal_value") or 600),
        tolerance_min=0,
        tolerance_max=float((source.get("parsed") or {}).get("tolerance_max") or 2),
        tolerance_text=f"{(source.get('parsed') or {}).get('tolerance_max') or 2} mm",
        measurement_count=4,
        formula="ecart_nominal",
        result_kind="calculated",
        auto_conform=True,
        description="Quatre mesures, moyenne, écart absolu au nominal. Tolérance lue : 2 mm.",
    )]
    return _base(
        "plaque_600", "Plaque de chargement Ø600", "Plaque de chargement de diamètre 600 mm", path, _usable(preview), items,
        source_warnings=["Les feuilles s'appellent ESP et les codes matériels lus sont PLQ. Les moyens Mètre et Thermomètre n'ont pas de code."],
    )


def _anneau(books) -> CheckTemplateWrite:
    path, preview = _find(books, "surcharge")
    sheet = next(item for item in _usable(preview) if "surcharge" in fold_text(item.get("equipment_type") or ""))
    mass = _by_label(sheet, "masse")
    items = [
        _measured(_by_label(sheet, "videment"), formula="moyenne"),
        _measured(mass, formula="somme", mode="session", label="Masse", key="masse"),
    ]
    return _base(
        "anneau_surcharge", "Anneau de surcharge 2,3 kg", "Anneau de surcharge 2,3 kg", path, _usable(preview), items,
        source_warnings=[f"Tolérance de masse conservée telle qu'écrite : {mass.get('source_tolerance')}."],
    )


def _tamis(books) -> CheckTemplateWrite:
    path, preview = _find(books, "maille")
    proposals = _usable(preview)
    definitions = [
        {"key": "ouverture_nominale", "label": "Ouverture nominale", "unit": "mm", "kind": "number"},
        {"key": "tolerance_trou", "label": "Tolérance de trou", "unit": "mm", "kind": "number"},
        {"key": "entraxe_nominal", "label": "Entraxe nominal", "unit": "mm", "kind": "number"},
        {"key": "entraxe_min", "label": "Entraxe minimum", "unit": "mm", "kind": "number"},
        {"key": "entraxe_max", "label": "Entraxe maximum", "unit": "mm", "kind": "number"},
        {"key": "nombre_mesures", "label": "Nombre de mesures attendu", "kind": "number"},
    ]
    items = [
        CheckItemWrite(
            item_key="ouverture", label="Ouverture des trous", unit="mm",
            measurement_count=1, measurement_count_mode="parameter", measurement_count_parameter="nombre_mesures",
            conformity_scope="each_measure", auto_conform=True, result_kind="numeric",
            parameter_bindings={"nominal_value": "ouverture_nominale", "tolerance_half": "tolerance_trou"},
            description="Chaque trou est jugé. Un seul trou hors tolérance rend le contrôle non conforme.",
        ),
        CheckItemWrite(
            item_key="entraxe", label="Entraxe", unit="mm",
            measurement_count=1, measurement_count_mode="parameter", measurement_count_parameter="nombre_mesures",
            conformity_scope="each_measure", auto_conform=True, result_kind="numeric",
            parameter_bindings={"tolerance_min": "entraxe_min", "tolerance_max": "entraxe_max"},
            description="Chaque entraxe doit respecter minimum ≤ valeur ≤ maximum.",
        ),
        CheckItemWrite(
            item_key="visuel", label="Examen visuel", result_kind="choice",
            choice_options=["Bon", "Non conforme", "Observation"], auto_conform=False, required=True,
        ),
    ]
    return _base(
        "tamis_trous", "Tamis à trous ≥ 4 mm", "Tamis à trous ≥ 4 mm", path, proposals, items,
        parameter_definitions=definitions,
        source_warnings=[
            "Un seul modèle. Les nominaux changent par équipement, pas par un second modèle.",
            "Les formules Excel de cumul partiel ne sont pas la règle : toutes les mesures enregistrées comptent.",
            "Sur certains constats, l'entraxe d'une ouverture est recopié depuis une autre. Le paramètre source est conservé tel que lu, il n'est pas corrigé ici.",
        ],
    )


def _dewar(books) -> CheckTemplateWrite:
    path, preview = _find(books, "dewar")
    sheet = next(item for item in _usable(preview) if item.get("layout") == "mesures_empilees")
    items = []
    for label in ("A", "B", "C", "D", "E"):
        source = _by_label(sheet, label) if label != "A" else next(item for item in sheet["items"] if fold_text(item["label"]) == "a")
        copied = _measured(source, formula="moyenne", label=label, key=label.lower())
        copied.unit = copied.unit or "mm"
        items.append(copied)
    items.append(CheckItemWrite(
        item_key="masse",
        label="Masse",
        unit="g",
        nominal_value="290",
        tolerance_text="-",
        measurement_count=1,
        auto_conform=False,
        required=True,
        description="Nominal source 290 g. Tolérance écrite « - ». Aucune conformité automatique.",
    ))
    return _base(
        "vase_dewar", "Vase Dewar", "Vase Dewar", path, [sheet], items,
        pending_points=[{"key": "masse", "label": "Tolérance de masse à valider"}],
        source_warnings=["La masse mesurée 968 g et le nominal 290 g restent des données source. La tolérance « - » n'est pas complétée."],
    )


def _benkelman(books) -> CheckTemplateWrite:
    path, preview = _find(books, "bekcvl")
    sheet = _usable(preview)[0]
    items = []
    for index in range(1, 6):
        source = _by_label(sheet, f"longueur {index}")
        items.append(CheckItemWrite(
            item_key=f"longueur_{index}",
            label=f"Longueur {index}",
            group_key="Longueurs",
            unit="mm",
            nominal_value=_nominal(source),
            tolerance_text=str(source.get("source_tolerance") or source.get("nominal_value") or ""),
            measurement_count=1,
            auto_conform=False,
            required=True,
            description="Le constat place un nominal dans la colonne tolérance, sans bande.",
        ))
    items.extend([
        CheckItemWrite(item_key="lectures", label="Lectures du comparateur", group_key="Rapport", measurement_count=3, formula="moyenne", result_kind="calculated", auto_conform=False, required=True,
                       description="Trois lectures d'une position. Le constat historique laisse ce bloc vide."),
        CheckItemWrite(item_key="cale", label="Cale", group_key="Rapport", measurement_count=1, auto_conform=False, required=True),
        CheckItemWrite(item_key="rapport", label="Rapport comparateur / cale", group_key="Rapport", result_kind="calculated", formula="rapport(lectures, cale)",
                       nominal_value="2", tolerance_min=1.98, tolerance_max=2.02, tolerance_text="0,02", unit=None, auto_conform=True, required=True,
                       description="Nominal 2, tolérance 0,02. L'écart au nominal est la bande 1,98 à 2,02."),
    ])
    return _base(
        "poutre_benkelman", "Poutre Benkelman", "Poutre de Benkelman", path, _usable(preview), items,
        pending_points=[{"key": "longueurs", "label": "Bande de tolérance des longueurs à valider"}],
        source_warnings=["Le constat prévoit plusieurs positions de rapport, toutes vides. Le modèle prépare un bloc de trois lectures. Le nombre de positions n'est pas figé."],
    )


def _casagrande(books) -> CheckTemplateWrite:
    path, preview = _find(books, "casagrande")
    sheet = _usable(preview)[0]
    group = "Coupelle"
    titles = {"socle": "Socle", "support coupelle": "Support coupelle", "cale": "Cale"}
    items = []
    for source in sheet["items"]:
        folded = fold_text(source["label"])
        if folded in titles and fold_text(source.get("source_tolerance") or "") == "tolerance":
            group = titles[folded]
            continue
        if source.get("text_value") == "absente" or (group == "Cale" and folded == "epaisseur"):
            items.append(CheckItemWrite(
                item_key="cale",
                label="Cale",
                group_key="Cale",
                result_kind="choice",
                choice_options=["Présente", "Absente"],
                auto_conform=False,
                required=True,
                description="Valeur source « absente ». Tolérance source « 0 à 0,1 » non appliquée comme bande numérique.",
            ))
            continue
        items.append(_measured(source, group=group))
    return _base(
        "casagrande", "Appareil de Casagrande", "Appareil de Casagrande", path, _usable(preview), items,
        source_warnings=["Socle, Support coupelle et Cale sont des groupes, pas des critères. La cale est un résultat qualitatif."],
    )


def _cone(books) -> CheckTemplateWrite:
    path, preview = _find(books, "cone")
    sheet = _usable(preview)[0]
    items = []
    for source in sheet["items"]:
        label = source["label"]
        group = None
        if fold_text(label).startswith("<") or "geometrie" in fold_text(label):
            group = "Géométrie"
            if fold_text(label).startswith("<"):
                label = "Géométrie de la pointe usagée"
        items.append(_measured(source, label=label, group=group))
    return _base(
        "penetrometre_cone", "Pénétromètre à cône", "Pénétromètre à cône", path, _usable(preview), items,
        source_warnings=[
            "Seuls les critères de ce constat sont créés. Les variantes 60 g et 60° d'un autre document ne sont pas ajoutées.",
            "La seconde ligne de géométrie a pour libellé source le texte « < 0.2mm ».",
        ],
    )


def _bleu(books) -> CheckTemplateWrite:
    path, preview = _find(books, "bleu")
    sheet = next(item for item in _usable(preview) if item.get("layout") == "distributeur")
    items = [
        CheckItemWrite(item_key="volume_cumule", label="Volume cumulé", unit="cm3", measurement_count=5, measurement_count_mode="session", auto_conform=False, required=True, group_key="Série"),
        CheckItemWrite(item_key="masse_mesuree", label="Masse mesurée", unit="g", measurement_count=5, measurement_count_mode="session", auto_conform=False, required=True, group_key="Série"),
        CheckItemWrite(
            item_key="ecart", label="Écart", unit="g", group_key="Série", result_kind="calculated",
            formula="ecart_dose(masse_mesuree, volume_cumule)",
            tolerance_min=-1, tolerance_max=1, tolerance_text="≤ 1 g",
            measurement_count=5, measurement_count_mode="session", conformity_scope="each_measure",
            auto_conform=True, required=True,
            description="Première dose : masse − volume. Dose suivante : (masse − volume) − masse précédente. Seuil ≤ 1 g.",
        ),
    ]
    return _base(
        "distributeur_bleu", "Distributeur de bleu", "Distributeur de bleu", path, [sheet], items,
        parameter_definitions=[{"key": "seuil_ecart", "label": "Seuil d'écart", "unit": "g", "default": 1, "source_text": "≤ 1 g"}],
        source_warnings=["La feuille du constat s'appelle encore DEWLM0001. Le code lu est celui du distributeur. Le calcul est exécuté par le moteur générique."],
    )


def _bac(books) -> CheckTemplateWrite:
    path, preview = _find(books, "bac")
    sheet = next(item for item in _usable(preview) if item.get("layout") == "bac")
    items = []
    for source in sheet["items"]:
        if fold_text(source["label"]).startswith("surface"):
            items.append(CheckItemWrite(
                item_key="surface",
                label="Surface",
                unit="m2",
                nominal_value=_nominal(source) or "0.25",
                measurement_count=1,
                auto_conform=False,
                required=True,
                description="Valeur saisie dans le constat. Aucune formule source. Le calcul n'est pas inventé.",
            ))
            continue
        items.append(CheckItemWrite(
            label=source["label"],
            unit="mm",
            nominal_value=None if source.get("numeric_value") is None else str(source.get("numeric_value")),
            tolerance_text=str(source.get("source_tolerance") or ""),
            measurement_count=1,
            auto_conform=False,
            required=True,
            description="Valeur nominale lue sur le constat. La colonne tolérance contient la lettre du côté, pas une bande.",
        ))
    return _base(
        "bac_epandage", "Bac d'épandage 0,25 m²", "Bac d'épandage 0,25 m²", path, [sheet], items,
        pending_points=[
            {"key": "tolerances_cotes", "label": "Tolérance des côtés à valider"},
            {"key": "surface", "label": "Calcul de surface à valider"},
        ],
        source_warnings=["La feuille s'appelle encore DPNCVL0001. La surface 0,25 m² est saisie, sans formule."],
    )


def install_constat_templates() -> list[dict]:
    service = MetrologyCheckService()
    existing = {
        item["catalog_key"]: item
        for item in service.list_templates(include_inactive=True)
        if item.get("catalog_key")
    }
    stored = []
    for spec in build_specs():
        if spec.catalog_key in existing:
            stored.append(existing[spec.catalog_key])
            continue
        stored.append(service.create_template(spec))
    return stored


def _numbers(item: dict) -> list[float]:
    return [measure["value"] for measure in item.get("measures") or [] if measure.get("value") is not None]


def _status_of(item: dict, numbers: list[float], values: dict, lists: dict) -> str | None:
    spec = loads_spec(item.get("calculation_spec")) if item.get("calculation_spec") else None
    nominal = None
    if item.get("nominal_value") not in {None, ""}:
        try:
            nominal = float(str(item["nominal_value"]).replace(",", "."))
        except ValueError:
            nominal = None
    if spec and spec.get("op") == "dose_series":
        gaps = dose_gaps(lists.get(spec.get("current")) or [], spec, lists)
        flags = [judge_conformity(gap, auto=True, low=item.get("tolerance_min"), high=item.get("tolerance_max")) for gap in gaps]
    elif item.get("conformity_scope") == "each_measure":
        flags = [
            judge_conformity(number, auto=bool(item.get("auto_conform")), low=item.get("tolerance_min"), high=item.get("tolerance_max"),
                             low_inclusive=bool(item.get("low_inclusive", True)), high_inclusive=bool(item.get("high_inclusive", True)))
            for number in numbers
        ]
    else:
        value = compute_value(spec, numbers, values, None, nominal, lists)
        values[item["item_key"]] = value
        return judge_conformity(
            value, auto=bool(item.get("auto_conform")), low=item.get("tolerance_min"), high=item.get("tolerance_max"),
            low_inclusive=bool(item.get("low_inclusive", True)), high_inclusive=bool(item.get("high_inclusive", True)),
        )
    if not flags:
        return None
    if any(flag == "non_conforme" for flag in flags):
        return "non_conforme"
    if any(flag is None for flag in flags):
        return None
    return "conforme"


def _match_source(item: dict, proposal: dict) -> dict | None:
    folded = fold_text(item["label"])
    sources = proposal.get("items") or []
    for source in sources:
        if fold_text(source.get("label") or "") == folded:
            return source
    if "nombre de trous" in folded:
        return next((source for source in sources if "nombre" in fold_text(source["label"]) and "diametre" in fold_text(source["label"])), None)
    if "diametre des trous" in folded:
        return next((source for source in sources if fold_text(source.get("label") or "").startswith("2")), None)
    if folded == "longueur":
        return next((source for source in sources if "lngueur" in fold_text(source.get("label") or "")), None)
    if "usagee" in folded:
        return next((source for source in sources if fold_text(source.get("label") or "").startswith("<")), None)
    for source in sources:
        source_fold = fold_text(source.get("label") or "")
        if source_fold and (folded in source_fold or source_fold in folded) and abs(len(source_fold) - len(folded)) <= 4:
            return source
    return None


def simulate_template(template: dict, proposals: list[dict]) -> dict:
    """Applique le modèle aux valeurs lues. N'écrit aucune session."""
    problems = []
    divergences = []
    for proposal in proposals:
        if proposal.get("layout") in _SKIP_LAYOUTS:
            continue
        if template["catalog_key"] == "distributeur_bleu" and proposal.get("layout") != "distributeur":
            continue
        if template["catalog_key"] == "vase_dewar" and proposal.get("layout") != "mesures_empilees":
            continue
        parameters = list(proposal.get("parameters") or [])
        if template["catalog_key"] == "dame_proctor":
            kind = "Modifié" if "modif" in fold_text(proposal.get("equipment_type") or "") else "Normal"
            parameters = [{"parameter_key": "type_dame", "text_value": kind}]
        resolved = apply_equipment_parameters(
            template["items"],
            expand_parameter_definitions(template.get("parameter_definitions") or [], parameters),
        )
        if template["catalog_key"] == "distributeur_bleu":
            volumes = [source["measures"][0]["value"] for source in proposal["items"]]
            masses = [source["measures"][1]["value"] for source in proposal["items"]]
            lists = {"volume_cumule": volumes, "masse_mesuree": masses}
            ecart = next(item for item in resolved if item["item_key"] == "ecart")
            flags = [
                judge_conformity(gap, auto=True, low=-1, high=1)
                for gap in dose_gaps(masses, {"baseline": "volume_cumule"}, lists)
            ]
            for source, flag in zip(proposal["items"], flags):
                if flag != source.get("computed_conformity"):
                    problems.append(f"{proposal.get('sheet')} dose {source.get('label')}")
                elif source.get("conflict"):
                    divergences.append(source["label"])
            continue
        values = {}
        lists = {}
        for item in resolved:
            if item["result_kind"] == "choice":
                continue
            source = _match_source(item, proposal)
            if source is None:
                if item.get("group_key") == "Rapport" or item["item_key"] in {"lectures", "cale"}:
                    continue
                problems.append(f"{proposal.get('sheet')} : critère sans source « {item['label']} »")
                continue
            numbers = _numbers(source)
            lists[item["item_key"]] = numbers
            computed = _status_of(item, numbers, values, lists)
            expected = source.get("computed_conformity")
            if item.get("tolerance_status") == "a_valider" or item.get("auto_conform") is False and expected is None:
                if computed not in {None, expected}:
                    problems.append(f"{proposal.get('sheet')} {item['label']} calculé {computed}")
                continue
            if computed != expected:
                problems.append(f"{proposal.get('sheet')} {item['label']} : modèle {computed}, lecture {expected}")
            elif source.get("conflict"):
                divergences.append(f"{proposal.get('sheet')} · {item['label']}")
    return {
        "catalog_key": template["catalog_key"],
        "status": "problème" if problems else "OK",
        "problems": problems[:8],
        "divergences": divergences[:12],
    }


def simulate_catalog(templates: list[dict], books: list[tuple[Path, dict]] | None = None) -> list[dict]:
    books = books if books is not None else load_sources()
    by_file = {path.name: preview for path, preview in books}
    results = []
    for template in templates:
        preview = by_file.get(template.get("source_file"))
        proposals = _usable(preview) if preview else []
        results.append(simulate_template(template, proposals))
    return results
