"""Qualification isolée du gel, édition NF P 98-086:2019.

Ce module n'est pas branché sur le calcul de production. Il compare le
solveur actuel à des entrées explicites et spécifie les équations 13 et 14
sans choisir une configuration à partir d'une classe GTR.
"""

from __future__ import annotations

import math
import unittest
from unittest.mock import patch

from app.services import frost_materials
from app.services.alize_gel import G9_THERMAL
from app.services.frost_materials import library_properties
from app.services.frost_platform import compute_qg
from app.services.frost_initial import initial_temperature
from app.services.frost_thermal_solver import propagate_frost


# Tableau D.16, édition 2019. Unités : kg/m3, %, W/m/K, W/m/K.
D16 = {
    "BB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 2.0, "lambda_g": 2.1},
    "GB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 1.9, "lambda_g": 1.9},
    "GNT": {"rho": 2200.0, "w_pct": 4.0, "lambda_ng": 1.8, "lambda_g": 2.0},
    "GC": {"rho": 2250.0, "w_pct": 3.0, "lambda_ng": 1.8, "lambda_g": 1.9},
    "SOL_A": {"rho": 1300.0, "w_pct": 32.0, "lambda_ng": 1.1, "lambda_g": 1.8},
    "EME": {"rho": 2390.0, "w_pct": 1.0, "lambda_ng": 2.35, "lambda_g": 2.4},
}

# Tableau H.1. Le moteur historique utilise 0,2 kcal avec 1 kcal = 4184 J.
H1_SKELETON = 836.0
H1_WATER = 4180.0
H1_ICE = 2090.0
H1_LATENT = 334_000.0

# Scénarios explicites. Aucune grave 0/80 et aucune donnée de La Fouillouse.
SCENARIOS = {
    "mince": {
        "zpf_m": 0.16,
        "qpf": 5.0,
        "top": [
            {"materiau": "BBSG", "epaisseur_m": 0.06},
            {"materiau": "GB", "epaisseur_m": 0.10},
        ],
    },
    "epaisse": {
        "zpf_m": 0.53,
        "qpf": 5.0,
        "top": [
            {"materiau": "BBSG", "epaisseur_m": 0.06},
            {"materiau": "GB", "epaisseur_m": 0.12},
            {"materiau": "GNT", "epaisseur_m": 0.35},
        ],
    },
}


def normative_initial(z_m: float, zpf_m: float) -> float:
    """§6.2.2 : droite de 1 °C en surface à 14 °C à 10 m sous la plateforme."""
    z = float(z_m)
    horizon = float(zpf_m) + 10.0
    if z <= 0.0:
        return 1.0
    if z >= horizon:
        return 14.0
    return 1.0 + 13.0 * z / horizon


def qg_configuration_b(pente: float) -> float:
    """Équation 13. pente en mm/(°C·h)^0,5. Ne couvre pas p ≤ 0,05."""
    p = float(pente)
    if p <= 0.05:
        raise ValueError("Équation 13 non applicable pour p ≤ 0,05.")
    if p <= 0.25:
        return 4.0
    if p <= 1.0:
        return 1.0 / p
    return 0.0


def qg_configuration_c(*, ap: float, hp_m: float, pp: float, pg: float) -> float:
    """Équation 14 lue sur la page de l'édition 2019.

    Ap en (°C·j)^0,5/m, hp en m, pp et pg en mm/(°C·h)^0,5.
    La fonction ne déduit aucun de ces arguments d'une classe GTR.
    """
    if hp_m < 0 or pp <= 0 or pg <= 0:
        raise ValueError("Équation 14 : hp, pp et pg doivent être physiquement positifs.")
    protection = float(ap) * (float(hp_m) ** 2) / (float(hp_m) + 0.1)
    seuil_p = min(4.0, 1.0 / float(pp))
    if protection >= seuil_p:
        return seuil_p
    if pg > 1.0:
        return protection
    return min(4.0, (1.0 / float(pg)) + ((float(pg) - float(pp)) / float(pg)) * protection)


def surface_index_analytical(t_days: float) -> float:
    """Intégrale de −θs pour l'équation 18, nulle avant t = 0,06 j."""
    t = float(t_days)
    if t <= 0.06:
        return 0.0

    def primitive(tau: float) -> float:
        return 5.0 * tau - 1.8 * math.log(10.0 * tau + 3.0)

    return primitive(t) - primitive(0.06)


def _column(name: str, sol_m: float) -> tuple[list[dict], float, float]:
    scenario = SCENARIOS[name]
    layers = [dict(layer) for layer in scenario["top"]]
    layers.append({"materiau": "SOL_A", "epaisseur_m": float(sol_m)})
    return layers, float(scenario["zpf_m"]), float(scenario["qpf"])


def _solve(name: str, sol_m: float, *, profile: str, dt_days: float = 0.005, dz_fine_m: float = 0.005, audit: bool = False):
    layers, zpf, qpf = _column(name, sol_m)
    initial = None
    if profile == "normatif":
        initial = lambda z, zpf=zpf: normative_initial(z, zpf)
    elif profile != "production":
        raise ValueError(profile)
    return propagate_frost(
        layers,
        zpf_m=zpf,
        qpf=qpf,
        t_end_days=80.0,
        dt_days=dt_days,
        dz_fine_m=dz_fine_m,
        t_initial=initial,
        audit=audit,
    )


def _brief(result: dict) -> str:
    return (
        f"t={result['temps_j']:.4f} j  zgel={result['zgel_m']:.4f} m  "
        f"IS={result['is_c_j']:.4f}  IA={result['ia_c_j']:.4f}"
    )


class ProfileComparaison(unittest.TestCase):
    def test_les_deux_profils_different_a_la_plateforme(self):
        for name, zpf in (("mince", 0.16), ("epaisse", 0.53)):
            production = initial_temperature(zpf, zpf)
            norme = normative_initial(zpf, zpf)
            attendu = 1.0 + 13.0 * zpf / (zpf + 10.0)
            self.assertEqual(production, 1.0)
            self.assertAlmostEqual(norme, attendu, places=12)
            self.assertGreater(norme, production)
            self.assertEqual(initial_temperature(0.0, zpf), 1.0)
            self.assertEqual(normative_initial(0.0, zpf), 1.0)
            self.assertEqual(initial_temperature(zpf + 10.0, zpf), 14.0)
            self.assertEqual(normative_initial(zpf + 10.0, zpf), 14.0)


class EquationsQg(unittest.TestCase):
    def test_equation_13(self):
        self.assertEqual(qg_configuration_b(0.10), 4.0)
        self.assertEqual(qg_configuration_b(0.25), 4.0)
        self.assertAlmostEqual(qg_configuration_b(0.50), 2.0)
        self.assertAlmostEqual(qg_configuration_b(1.0), 1.0)
        self.assertEqual(qg_configuration_b(1.5), 0.0)
        with self.assertRaises(ValueError):
            qg_configuration_b(0.05)

    def test_equation_14_ne_choisit_pas_une_classe(self):
        self.assertAlmostEqual(
            qg_configuration_c(ap=12.0, hp_m=0.50, pp=0.4, pg=1.5),
            2.5,
        )
        self.assertAlmostEqual(
            qg_configuration_c(ap=12.0, hp_m=0.20, pp=0.4, pg=1.5),
            1.6,
        )
        self.assertAlmostEqual(
            qg_configuration_c(ap=12.0, hp_m=0.20, pp=0.4, pg=0.8),
            2.05,
        )

    def test_production_refuse_encore_de_calculer_qg(self):
        with self.assertRaises(ValueError):
            compute_qg(epaisseur_peu_gelive_m=0.2, pente_gonflement=0.4, configuration="b")


class ProprietesThermiques(unittest.TestCase):
    def test_d16_present_dans_la_bibliotheque_de_production(self):
        for code in ("BB", "GB", "GNT", "GC", "SOL_A"):
            got = library_properties(code)
            for key, value in D16[code].items():
                self.assertEqual(got[key], value)

    def test_eme_manque_au_solveur_et_existe_dans_le_catalogue_g9(self):
        with self.assertRaises(ValueError):
            library_properties("EME")
        self.assertEqual(G9_THERMAL["EME"]["rho_d"], 2390.0)
        self.assertEqual(G9_THERMAL["EME"]["w_pct"], 1.0)

    def test_constantes_h1(self):
        self.assertAlmostEqual(frost_materials.C_SKELETON_J_PER_KG_K, 836.8)
        self.assertEqual(frost_materials.C_WATER_J_PER_KG_K, 4184.0)
        self.assertAlmostEqual(frost_materials.C_ICE_J_PER_KG_K, 2092.0)
        self.assertEqual(frost_materials.LATENT_HEAT_J_PER_KG, H1_LATENT)
        self.assertNotEqual(frost_materials.C_SKELETON_J_PER_KG_K, H1_SKELETON)


class PropagationExplicite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for name in ("mince", "epaisse"):
            for profile in ("production", "normatif"):
                for sol in (5.0, 40.0):
                    cls.runs[(name, profile, sol, 0.005, 0.005)] = _solve(name, sol, profile=profile)
        for sol in (10.0, 20.0):
            cls.runs[("epaisse", "normatif", sol, 0.005, 0.005)] = _solve("epaisse", sol, profile="normatif")
        cls.runs[("epaisse", "normatif", 40.0, 0.005, 0.01)] = _solve(
            "epaisse", 40.0, profile="normatif", dz_fine_m=0.01,
        )
        cls.runs[("epaisse", "normatif", 40.0, 0.005, 0.0025)] = _solve(
            "epaisse", 40.0, profile="normatif", dz_fine_m=0.0025,
        )
        cls.runs[("epaisse", "normatif", 40.0, 0.02, 0.005)] = _solve(
            "epaisse", 40.0, profile="normatif", dt_days=0.02,
        )
        cls.runs[("epaisse", "normatif", 40.0, 0.001, 0.005)] = _solve(
            "epaisse", 40.0, profile="normatif", dt_days=0.001,
        )
        cls.audit = _solve("epaisse", 40.0, profile="normatif", audit=True)
        with patch.object(frost_materials, "C_SKELETON_J_PER_KG_K", H1_SKELETON), \
             patch.object(frost_materials, "C_WATER_J_PER_KG_K", H1_WATER), \
             patch.object(frost_materials, "C_ICE_J_PER_KG_K", H1_ICE):
            cls.h1 = _solve("epaisse", 40.0, profile="normatif")

    def test_profil_normatif_change_is(self):
        for name in ("mince", "epaisse"):
            production = self.runs[(name, "production", 40.0, 0.005, 0.005)]
            norme = self.runs[(name, "normatif", 40.0, 0.005, 0.005)]
            self.assertEqual(production["status"], "calculated")
            self.assertEqual(norme["status"], "calculated")
            self.assertGreater(abs(norme["is_c_j"] - production["is_c_j"]), 0.05)

    def test_domaine_court_pour_qpf_5(self):
        """Pour QPF = 5, le passage à 40 m change IS de bien moins de 0,5 %."""
        court = self.runs[("epaisse", "normatif", 5.0, 0.005, 0.005)]
        long = self.runs[("epaisse", "normatif", 40.0, 0.005, 0.005)]
        self.assertLess(abs(court["is_c_j"] - long["is_c_j"]) / long["is_c_j"], 0.001)

    def test_domaine_long_separe_cinq_et_quarante_metres(self):
        """À 200 j, la quantité à la plateforme dépend de la profondeur du domaine."""
        top = [dict(layer) for layer in SCENARIOS["epaisse"]["top"]]
        zpf = SCENARIOS["epaisse"]["zpf_m"]
        quantities = []
        for sol in (5.0, 40.0):
            result = propagate_frost(
                top + [{"materiau": "SOL_A", "epaisseur_m": sol}],
                zpf_m=zpf,
                qpf=None,
                t_end_days=200.0,
                dt_days=0.05,
                dz_fine_m=0.02,
                t_initial=lambda z, zpf=zpf: normative_initial(z, zpf),
            )
            quantities.append(result["q_zpf"])
        self.assertGreater(abs(quantities[0] - quantities[1]) / quantities[1], 0.005)

    def test_integrale_de_surface_proche_de_lequation_18(self):
        result = self.runs[("epaisse", "normatif", 40.0, 0.005, 0.005)]
        analytical = surface_index_analytical(result["temps_j"])
        self.assertLess(abs(result["is_c_j"] - analytical) / analytical, 0.005)

    def test_audit_energetique_disponible(self):
        points = self.audit["audit"]["energy"]
        self.assertTrue(points)
        for point in points:
            self.assertIsNotNone(point["rel"])


def _relative(new: float, ref: float) -> float:
    return (new - ref) / ref


if __name__ == "__main__":
    print("Profil à la plateforme")
    for name, zpf in (("mince", 0.16), ("epaisse", 0.53)):
        print(
            name,
            "production", initial_temperature(zpf, zpf),
            "norme", round(normative_initial(zpf, zpf), 4),
        )
    print("\nPropagation")
    keys = [
        ("mince", "production", 40.0, 0.005, 0.005),
        ("mince", "normatif", 40.0, 0.005, 0.005),
        ("mince", "production", 5.0, 0.005, 0.005),
        ("mince", "normatif", 5.0, 0.005, 0.005),
        ("epaisse", "production", 40.0, 0.005, 0.005),
        ("epaisse", "normatif", 40.0, 0.005, 0.005),
        ("epaisse", "normatif", 5.0, 0.005, 0.005),
        ("epaisse", "normatif", 10.0, 0.005, 0.005),
        ("epaisse", "normatif", 20.0, 0.005, 0.005),
        ("epaisse", "production", 5.0, 0.005, 0.005),
        ("epaisse", "normatif", 40.0, 0.005, 0.01),
        ("epaisse", "normatif", 40.0, 0.005, 0.0025),
        ("epaisse", "normatif", 40.0, 0.02, 0.005),
        ("epaisse", "normatif", 40.0, 0.001, 0.005),
    ]
    store = {}
    for key in keys:
        name, profile, sol, dt, dz = key
        store[key] = _solve(name, sol, profile=profile, dt_days=dt, dz_fine_m=dz)
        print(f"{name:8} {profile:11} sol={sol:4.0f} dt={dt:6} dz={dz:6} {_brief(store[key])}")
    ref = store[("epaisse", "normatif", 40.0, 0.005, 0.005)]
    print("\nEcarts relatifs d'IS par rapport au cas epaisse / normatif / 40 m / dt 0,005 / dz 0,005")
    for key, result in store.items():
        if key[0] != "epaisse":
            continue
        print(key[1:], f"{_relative(result['is_c_j'], ref['is_c_j']) * 100:+.3f} %")
    analytical = surface_index_analytical(ref["temps_j"])
    print("IS analytique eq. 18", round(analytical, 4), "rel", f"{_relative(ref['is_c_j'], analytical) * 100:+.4f} %")
    with patch.object(frost_materials, "C_SKELETON_J_PER_KG_K", H1_SKELETON), \
         patch.object(frost_materials, "C_WATER_J_PER_KG_K", H1_WATER), \
         patch.object(frost_materials, "C_ICE_J_PER_KG_K", H1_ICE):
        h1 = _solve("epaisse", 40.0, profile="normatif")
    print("H.1", _brief(h1), "rel IS", f"{_relative(h1['is_c_j'], ref['is_c_j']) * 100:+.4f} %")
    audited = _solve("epaisse", 40.0, profile="normatif", audit=True)
    for point in audited["audit"]["energy"]:
        print("energie", point["label"], "rel", point["rel"])
