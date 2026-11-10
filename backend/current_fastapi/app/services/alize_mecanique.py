"""
Etape 2 — Calcul mécanique multicouche (Burmister / Maina–Matsui).

εt (traction horizontale, µdéf) en base de couche bitumineuse liée
εz (compression verticale, µdéf) au sommet de la plateforme

Charge défaut : jumelage FR NF P98-086 (0.662 MPa, entraxe 0.375 m).

Noyau numérique adapté de PyMastic (Apache-2.0, Mostafa Nakhaei, 2020)
https://github.com/Mostafa-Nakhaei/PyMastic — reformulé en unités SI (mm, MPa).
Ce n'est PAS le moteur propriétaire Alizé.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import special

from app.services.alize_reglementaire import (
    _num,
    is_bituminous_layer,
    is_platform_layer,
    is_unbound_layer,
    normalize_interface_type,
    resolve_platform_young_e,
    virtual_interface_layer,
)
from app.services.alize_validation import thickness_to_cm, validate_alize_inputs

FR_CHARGE = {
    "pression_mpa": 0.662,
    "force_roue_kn": 32.5,
    "entraxe_m": 0.375,
}

# Zéros de Bessel (extrait PyMastic) — utilisés pour l'intégration Hankel
_J1_ZEROS = np.array(
    [
        3.83170597020751, 7.01558666981562, 10.1734681350627, 13.3236919363142,
        16.4706300508776, 19.6158585104682, 22.7600843805928, 25.9036720876184,
        29.0468285349169, 32.1896799109744, 35.3323075500839, 38.4747662347716,
        41.6170942128145, 44.759318997652, 47.9014608871855, 51.0435351835715,
        54.1855536410613, 57.3275254379010, 60.4694578453475, 63.6113566984812,
        66.7532267340985, 69.8950718374958, 73.0368952255738, 76.1786995846415,
        79.3204871754763, 82.4622599143736, 85.6040194363502, 88.7457671449263,
        91.8875042516950, 95.0292318080447, 98.1709507307908, 101.312661823039,
        104.454365791283, 107.596063259509, 110.737754780899, 113.879440847595,
        117.021121898892, 120.162798328149, 123.304470488636, 126.446138698517,
    ]
)
_J0_ZEROS = np.array(
    [
        2.40482555769577, 5.52007811028631, 8.65372791291101, 11.7915344390143,
        14.9309177084878, 18.0710639679109, 21.2116366298793, 24.3524715307493,
        27.4934791320403, 30.6346064684320, 33.7758202135736, 36.9170983536640,
        40.0584257646282, 43.1997917131767, 46.3411883716618, 49.4826098973978,
        52.6240518411150, 55.7655107550200, 58.9069839260809, 62.0484691902272,
        65.1899648002069, 68.3314693298568, 71.4729816035937, 74.6145006437018,
        77.7560256303881, 80.8975558711376, 84.0390907769382, 87.1806298436412,
        90.3221726372105, 93.4637187819448, 96.6052679509963, 99.7468198586806,
        102.888374254195, 106.029930916452, 109.171489649805, 112.313050280495,
        115.454612653667, 118.596176630873, 121.737742087951, 124.879308913233,
    ]
)


def fr_load_radius_m(pression_mpa: float | None = None, force_kn: float | None = None) -> float:
    p = pression_mpa if pression_mpa not in (None, "") else FR_CHARGE["pression_mpa"]
    f = (force_kn if force_kn not in (None, "") else FR_CHARGE["force_roue_kn"]) * 1000.0
    return math.sqrt(f / (math.pi * p * 1e6))


def resolve_charge(params: dict | None) -> dict[str, float]:
    params = params or {}
    charge_type = str(params.get("charge_type") or "jumelage_fr")
    if charge_type == "charge_speciale":
        raise ValueError(
            "Charge spéciale multiroues : le jumelage routier n'est pas un repli. "
            "Lancer le calcul de charge spéciale avec la liste de roues."
        )
    if charge_type == "jumelage_fr":
        pression = FR_CHARGE["pression_mpa"]
        force = FR_CHARGE["force_roue_kn"]
        entraxe = FR_CHARGE["entraxe_m"]
        rayon = fr_load_radius_m(pression, force)
        origin = "NF P98-086 jumelage FR"
    else:
        pression = _num(params.get("charge_pression"))
        force = _num(params.get("charge_poids_roue"))
        entraxe = _num(params.get("charge_entraxe"))
        if pression is None or pression <= 0:
            raise ValueError(
                "Charge hors jumelage FR : pression requise (MPa). Pas de repli 0,662 MPa."
            )
        if force is None or force <= 0:
            raise ValueError(
                "Charge hors jumelage FR : poids par roue requis (kN). Pas de repli 32,5 kN."
            )
        if charge_type != "roue_isolee" and (entraxe is None or entraxe <= 0):
            raise ValueError(
                "Jumelage hors FR : entraxe requis (m). Pas de repli 0,375 m."
            )
        if charge_type == "roue_isolee":
            entraxe = 0.0
        rayon = _num(params.get("charge_rayon")) or fr_load_radius_m(pression, force)
        origin = "saisie"
    n_roues = 1 if charge_type == "roue_isolee" else 2
    return {
        "pression_mpa": float(pression),
        "rayon_m": float(rayon),
        "entraxe_m": float(entraxe or 0.0),
        "force_roue_kn": float(force),
        "n_roues": float(n_roues),
        "charge_type": charge_type,
        "origin": origin,
    }


def build_elastic_stack(
    layers: list[dict],
    platform: dict | None = None,
) -> tuple[list[float], list[float], list[float], list[dict], list[str]]:
    """
    Construit le stack élastique.
    Retourne H, E, nu, meta, warnings.
    Les interfaces non collées (semi / glissant / géotextile) sont représentées
    par une couche virtuelle mince (approx. continuum).
    """
    platform = platform or {}
    finite: list[dict] = []
    halfspace: dict | None = None
    warnings: list[str] = []
    ordered = sorted([dict(l) for l in (layers or [])], key=lambda l: int(l.get("ordre") or 0) or 0)

    structural: list[dict] = []
    for layer in ordered:
        if is_platform_layer(layer):
            halfspace = layer
            continue
        ep_raw = _num(layer.get("epaisseur"))
        if ep_raw is None or ep_raw <= 0:
            continue
        ep_cm, unit_errors = thickness_to_cm(ep_raw, layer.get("unite") or "cm")
        for err in unit_errors:
            warnings.append(err)
        if ep_cm is None or ep_cm <= 0:
            continue
        code = layer.get("materiau") or ""
        e = _num(layer.get("module"))
        if e is None or e <= 0:
            raise ValueError(
                f"Module E manquant ou nul pour {code or 'couche'} (unité : MPa). "
                "Pas de valeur par défaut."
            )
        nu = _num(layer.get("poisson"))
        if nu is None:
            raise ValueError(
                f"ν manquant pour {code or 'couche'}. Mécanique NON CALCULABLE "
                "— pas de repli silencieux 0,35."
            )
        structural.append(
            {
                "h_mm": ep_cm * 10.0,
                "E": float(e),
                "nu": float(nu),
                "materiau": code,
                "bitumineux": is_bituminous_layer(layer),
                "unbound": is_unbound_layer(layer),
                "interface_inf": layer.get("interface_inf") or "",
                "source_layer": layer,
            }
        )

    for i, item in enumerate(structural):
        finite.append(
            {
                "h_mm": item["h_mm"],
                "E": item["E"],
                "nu": item["nu"],
                "materiau": item["materiau"],
                "bitumineux": item["bitumineux"],
                "unbound": item["unbound"],
            }
        )
        # Interface sous cette couche → vers la suivante (ou PF)
        lower_src = (
            structural[i + 1]["source_layer"]
            if i + 1 < len(structural)
            else (halfspace or {"materiau": platform.get("classe") or "PF", "famille": "plateforme"})
        )
        iface = normalize_interface_type(
            item.get("interface_inf"),
            item.get("source_layer"),
            lower_src,
        )
        if iface == "unknown":
            raise ValueError(
                "Interface unknown — calcul mécanique refusé jusqu'à choix explicite "
                "(collé / semi-collé / glissant). Pas de conversion silencieuse vers collé."
            )
        virt = virtual_interface_layer(iface)
        if virt:
            finite.append(dict(virt))
            warnings.append(
                f"Interface « {iface} » sous {item['materiau'] or 'couche'} "
                f"modélisée par intercalaire mince (E={virt['E']} MPa, h={virt['h_mm']} mm)."
            )

    if halfspace is None:
        arase = platform.get("arase") if isinstance(platform.get("arase"), dict) else {}
        halfspace = {
            "materiau": platform.get("support_designation")
            or (platform.get("plateforme") or {}).get("classe_plateforme_visee")
            or platform.get("classe_visee")
            or platform.get("classe")
            or "arase",
            "module": arase.get("E") if arase.get("E") not in (None, "") else (
                arase.get("module") if arase.get("module") not in (None, "") else platform.get("module_pf")
            ),
            "poisson": platform.get("poisson"),
        }
    pf_res = resolve_platform_young_e(platform, halfspace)
    e_pf = float(pf_res["E"])
    nu_pf = _num(halfspace.get("poisson"), _num(platform.get("poisson")))
    if nu_pf is None:
        raise ValueError(
            "ν plateforme manquant. Mécanique NON CALCULABLE — pas de repli silencieux 0,35."
        )
    for w in pf_res.get("warnings") or []:
        if w not in warnings:
            warnings.append(w)
    meta = finite + [
        {
            "h_mm": None,
            "E": e_pf,
            "nu": float(nu_pf),
            "materiau": halfspace.get("materiau") or platform.get("classe") or "PF",
            "bitumineux": False,
            "halfspace": True,
            "E_origin": pf_res.get("origin"),
            "ev2": pf_res.get("ev2"),
        }
    ]
    if not any(not m.get("virtual_interface") for m in finite):
        raise ValueError("Structure vide : au moins une couche d'épaisseur > 0 est requise")
    # H = toutes les couches finies y compris intercalaires virtuels
    real_finite = [m for m in finite if not m.get("virtual_interface")]
    if not real_finite:
        raise ValueError("Structure vide : au moins une couche d'épaisseur > 0 est requise")
    H = [m["h_mm"] for m in finite]
    E = [m["E"] for m in meta]
    nu = [m["nu"] for m in meta]
    return H, E, nu, meta, warnings


def _pymastic_core(
    q: float,
    a: float,
    x: np.ndarray,
    z: np.ndarray,
    H: np.ndarray,
    E: np.ndarray,
    nu: np.ndarray,
    *,
    iteration: int = 30,
) -> dict[str, np.ndarray]:
    """
    Cœur Maina–Matsui (port PyMastic, unités cohérentes : q et E en MPa, a/H/x/z en mm).
    Convention PyMastic : compression positive.
    """
    x = np.asarray(x, dtype=np.float64).copy()
    z = np.asarray(z, dtype=np.float64).copy()
    H = np.asarray(H, dtype=np.float64)
    # E et q en MPa (SI) — ne pas appliquer le *1000 interne de PyMastic (prévu pour ksi)
    E = np.asarray(E, dtype=np.float64)
    nu = np.asarray(nu, dtype=np.float64)
    x[x == 0] = 1e-6
    z[z == 0] = 1e-6

    n_layers = len(nu)
    sum_h = float(np.sum(H))
    lamda = np.hstack((0.0, np.cumsum(H) / sum_h, 1e3))
    L = z / sum_h
    ro = x / sum_h
    alpha = a / sum_h

    ind = np.array([np.where(lamda > Li)[0][0] for Li in L], dtype=int)

    j0z = _J0_ZEROS / ro[:, None]
    j1z = _J1_ZEROS / alpha
    bessel_zeros = np.hstack(([0.0], j0z.flatten(), j1z.flatten()))
    bessel_zeros = np.sort(bessel_zeros)
    d1 = (bessel_zeros[1] - bessel_zeros[0]) / 6 - 1e-5
    d2 = (bessel_zeros[2] - bessel_zeros[1]) / 2 - 1e-5
    aux1 = np.arange(bessel_zeros[0], bessel_zeros[1], max(d1, 1e-6))
    aux2 = np.arange(bessel_zeros[1], bessel_zeros[2], max(d2, 1e-6))
    m_values = np.hstack((aux1, aux2[1:], bessel_zeros[3:iteration])).flatten()
    get_diff = np.diff(m_values)
    m_mat = np.vstack((m_values, m_values, m_values, m_values)).T
    ft_gauss = np.zeros((4, m_mat.shape[0] - 1))
    coefficient = np.zeros((m_mat.shape[0] - 1, 4))
    coefficient[:, 0] = get_diff / 2 - 0.86114 * (get_diff / 2)
    coefficient[:, 1] = get_diff / 2 - 0.33998 * (get_diff / 2)
    coefficient[:, 2] = get_diff / 2 + 0.33998 * (get_diff / 2)
    coefficient[:, 3] = get_diff / 2 + 0.86114 * (get_diff / 2)
    ft_gauss[0, :] = 0.34786 * (get_diff / 2)
    ft_gauss[1, :] = 0.65215 * (get_diff / 2)
    ft_gauss[2, :] = 0.65215 * (get_diff / 2)
    ft_gauss[3, :] = 0.34786 * (get_diff / 2)
    ft = ft_gauss.flatten(order="F")
    m_final = m_mat[0:-1, :] + coefficient
    m = np.sort(m_final.flatten(order="F"))

    A = np.zeros((len(m), n_layers))
    B = np.zeros((len(m), n_layers))
    C = np.zeros((len(m), n_layers))
    D = np.zeros((len(m), n_layers))

    left_matrix = np.zeros((n_layers - 1, 4, 4))
    right_matrix = np.zeros((n_layers - 1, 4, 4))
    solved_matrix = np.zeros((n_layers - 1, 4, 4))
    h_bc = np.hstack((H, max(H) * 1e3))
    lamda_bc = np.cumsum(h_bc) / sum_h
    r_ratio = E[0:-1] / E[1:] * ((1 + nu[1:]) / (1 + nu[0:-1]))

    for j in range(len(m)):
        a_bc = np.zeros((n_layers, 1))
        b_bc = np.zeros((n_layers, 1))
        c_bc = np.zeros((n_layers, 1))
        d_bc = np.zeros((n_layers, 1))
        left1 = np.array(
            [[np.exp(-m[j] * lamda_bc[0]), 1], [np.exp(-m[j] * lamda_bc[0]), -1]],
            dtype=np.float64,
        )
        right1 = np.array(
            [
                [-(1 - 2 * nu[0]) * np.exp(-m[j] * lamda_bc[0]), 1 - 2 * nu[0]],
                [2 * nu[0] * np.exp(-m[j] * lamda_bc[0]), 2 * nu[0]],
            ],
            dtype=np.float64,
        )
        d_lambda = np.diff(np.hstack((0, lamda_bc)))
        f_exp = np.exp(-m[j] * d_lambda)
        for i in range(n_layers - 1):
            left_matrix[i, :, :] = np.array(
                [
                    [1, f_exp[i], -(1 - 2 * nu[i] - m[j] * lamda_bc[i]), (1 - 2 * nu[i] + m[j] * lamda_bc[i]) * f_exp[i]],
                    [1, -f_exp[i], 2 * nu[i] + m[j] * lamda_bc[i], (2 * nu[i] - m[j] * lamda_bc[i]) * f_exp[i]],
                    [1, f_exp[i], 1 + m[j] * lamda_bc[i], -(1 - m[j] * lamda_bc[i]) * f_exp[i]],
                    [1, -f_exp[i], -(2 - 4 * nu[i] - m[j] * lamda_bc[i]), -(2 - 4 * nu[i] + m[j] * lamda_bc[i]) * f_exp[i]],
                ],
                dtype=np.float64,
            )
            right_matrix[i, :, :] = np.array(
                [
                    [f_exp[i + 1], 1, -(1 - 2 * nu[i + 1] - m[j] * lamda_bc[i]) * f_exp[i + 1], 1 - 2 * nu[i + 1] + m[j] * lamda_bc[i]],
                    [f_exp[i + 1], -1, (2 * nu[i + 1] + m[j] * lamda_bc[i]) * f_exp[i + 1], 2 * nu[i + 1] - m[j] * lamda_bc[i]],
                    [r_ratio[i] * f_exp[i + 1], r_ratio[i], (1 + m[j] * lamda_bc[i]) * r_ratio[i] * f_exp[i + 1], -(1 - m[j] * lamda_bc[i]) * r_ratio[i]],
                    [
                        r_ratio[i] * f_exp[i + 1],
                        -r_ratio[i],
                        -(2 - 4 * nu[i + 1] - m[j] * lamda_bc[i]) * r_ratio[i] * f_exp[i + 1],
                        -(2 - 4 * nu[i + 1] + m[j] * lamda_bc[i]) * r_ratio[i],
                    ],
                ],
                dtype=np.float64,
            )
            try:
                solved_matrix[i, :, :] = np.linalg.solve(left_matrix[i], right_matrix[i])
            except np.linalg.LinAlgError:
                solved_matrix[i, :, :] = np.linalg.pinv(left_matrix[i]) @ right_matrix[i]

        bn_dn = solved_matrix[0]
        for i in range(1, n_layers - 1):
            bn_dn = bn_dn @ solved_matrix[i]
        bn_dn = bn_dn[:, [1, 3]]
        nn = np.hstack([left1, right1]) @ bn_dn
        try:
            bd = np.linalg.solve(nn, np.array([[1.0], [0.0]]))
        except np.linalg.LinAlgError:
            bd = np.linalg.pinv(nn) @ np.array([[1.0], [0.0]])
        b_bc[-1] = bd[0]
        d_bc[-1] = bd[1]
        for i in reversed(range(n_layers - 1)):
            bc = solved_matrix[i] @ np.vstack((a_bc[i + 1], b_bc[i + 1], c_bc[i + 1], d_bc[i + 1]))
            a_bc[i], b_bc[i], c_bc[i], d_bc[i] = bc[0], bc[1], bc[2], bc[3]
        A[j, :] = a_bc.flatten()
        B[j, :] = b_bc.flatten()
        C[j, :] = c_bc.flatten()
        D[j, :] = d_bc.flatten()

    sigma_r = np.zeros((len(z), len(x)))
    sigma_t = np.zeros((len(z), len(x)))
    sigma_z = np.zeros((len(z), len(x)))
    eps_r = np.zeros((len(z), len(x)))
    eps_t = np.zeros((len(z), len(x)))
    eps_z = np.zeros((len(z), len(x)))

    for jx in range(len(x)):
        for iz in range(len(z)):
            li = int(ind[iz] - 1)
            nu_l = nu[li]
            e_l = E[li]
            rs = -m * special.jv(0, m * ro[jx]) * (
                (A[:, li] - C[:, li] * (1 - 2 * nu_l - m * L[iz])) * np.exp(-m * (lamda[int(ind[iz])] - L[iz]))
                + (B[:, li] + D[:, li] * (1 - 2 * nu_l + m * L[iz])) * np.exp(-m * (L[iz] - lamda[li]))
            )
            sigma_z[iz, jx] = -q * alpha * np.sum(ft * rs * special.jv(1, m * alpha) / m)

            rs = (m * special.jv(0, m * ro[jx]) - (1 / ro[jx]) * special.jv(1, m * ro[jx])) * (
                (A[:, li] + C[:, li] * (1 + m * L[iz])) * np.exp(-m * (lamda[int(ind[iz])] - L[iz]))
                + (B[:, li] - D[:, li] * (1 - m * L[iz])) * np.exp(-m * (L[iz] - lamda[li]))
            ) + 2 * nu_l * m * special.jv(0, m * ro[jx]) * (
                C[:, li] * np.exp(-m * (lamda[int(ind[iz])] - L[iz])) - D[:, li] * np.exp(-m * (L[iz] - lamda[li]))
            )
            sigma_r[iz, jx] = -q * alpha * np.sum(ft * rs * special.jv(1, m * alpha) / m)

            rs = (1 / ro[jx]) * special.jv(1, m * ro[jx]) * (
                (A[:, li] + C[:, li] * (1 + m * L[iz])) * np.exp(-m * (lamda[int(ind[iz])] - L[iz]))
                + (B[:, li] - D[:, li] * (1 - m * L[iz])) * np.exp(-m * (L[iz] - lamda[li]))
            ) + 2 * nu_l * m * special.jv(0, m * ro[jx]) * (
                C[:, li] * np.exp(-m * (lamda[int(ind[iz])] - L[iz])) - D[:, li] * np.exp(-m * (L[iz] - lamda[li]))
            )
            sigma_t[iz, jx] = -q * alpha * np.sum(ft * rs * special.jv(1, m * alpha) / m)

            eps_z[iz, jx] = (1 / e_l) * (sigma_z[iz, jx] - nu_l * (sigma_t[iz, jx] + sigma_r[iz, jx]))
            eps_r[iz, jx] = (1 / e_l) * (sigma_r[iz, jx] - nu_l * (sigma_z[iz, jx] + sigma_t[iz, jx]))
            eps_t[iz, jx] = (1 / e_l) * (sigma_t[iz, jx] - nu_l * (sigma_z[iz, jx] + sigma_r[iz, jx]))

    return {
        "Stress_Z": sigma_z,
        "Stress_R": sigma_r,
        "Stress_T": sigma_t,
        "Strain_Z": eps_z,
        "Strain_R": eps_r,
        "Strain_T": eps_t,
    }


def _is_gnt_assise(meta_item: dict) -> bool:
    """GNT d'assise uniquement. Pas de couche virtuelle, pas de défaut de module."""
    if meta_item.get("virtual_interface") or meta_item.get("halfspace"):
        return False
    if not meta_item.get("unbound"):
        return False
    code = str(meta_item.get("materiau") or "").upper().replace(" ", "").replace("-", "")
    return "GNT" in code


def _is_couche_de_forme(meta_item: dict) -> bool:
    """Couche de forme finie. Son sommet est la plate-forme au sens du § 3.1.6, pas l'arase."""
    if meta_item.get("virtual_interface") or meta_item.get("halfspace"):
        return False
    blob = str(meta_item.get("materiau") or "").lower().replace("â", "a")
    return "machefer" in blob or "couche de forme" in blob


def _abscissa_name(x_mm: float, entraxe_mm: float, n_roues: float) -> str:
    if n_roues >= 2:
        if abs(x_mm) <= 1e-6:
            return "centre_jumelage"
        if abs(x_mm - entraxe_mm / 2.0) <= 1e-3:
            return "axe_roue"
        return "exterieur_demi_rayon"
    if abs(x_mm) <= 1e-6:
        return "axe_roue"
    return "exterieur_demi_rayon"


def interface_strain_queries(meta: list[dict], H_mm: list[float]) -> list[dict[str, Any]]:
    """
    Points consultables, en plus du couple réglementaire historique.

    εt en base de chaque couche bitumineuse réelle.
    εz au sommet de chaque GNT d'assise.
    εz à la surface d'une couche de forme finie (plate-forme, § 3.1.6).
    εz au sommet du demi-espace (arase si une couche de forme existe).
    Le couple réglementaire historique reste l'arase. Le décalage est 0,01 mm.
    """
    if not H_mm:
        return []
    interfaces = np.cumsum(H_mm)
    queries: list[dict[str, Any]] = []
    for i, item in enumerate(meta[:-1]):
        if item.get("virtual_interface"):
            continue
        if item.get("bitumineux"):
            queries.append(
                {
                    "indice_couche": i,
                    "materiau": item.get("materiau") or "",
                    "z_mm": float(interfaces[i]) - 0.01,
                    "composante": "eps_t",
                    "role": "base_bitumineuse",
                }
            )
        elif _is_gnt_assise(item):
            z_top = 0.0 if i == 0 else float(interfaces[i - 1])
            queries.append(
                {
                    "indice_couche": i,
                    "materiau": item.get("materiau") or "",
                    "z_mm": z_top + 0.01,
                    "composante": "eps_z",
                    "role": "sommet_gnt",
                }
            )
        elif _is_couche_de_forme(item):
            z_top = 0.0 if i == 0 else float(interfaces[i - 1])
            queries.append(
                {
                    "indice_couche": i,
                    "materiau": item.get("materiau") or "",
                    "z_mm": z_top + 0.01,
                    "composante": "eps_z",
                    "role": "surface_plateforme",
                }
            )
    queries.append(
        {
            "indice_couche": len(meta) - 1,
            "materiau": meta[-1].get("materiau") or "",
            "z_mm": float(interfaces[-1]) + 0.01,
            "composante": "eps_z",
            "role": "sommet_plateforme",
        }
    )
    return queries


def critical_depths_mm(meta: list[dict], H_mm: list[float]) -> dict[str, Any]:
    interfaces = np.cumsum(H_mm)
    # εt en base de la dernière couche bitumineuse « réelle » (hors intercalaire virtuel)
    bit_indices = [
        i for i, m in enumerate(meta[:-1])
        if m.get("bitumineux") and not m.get("virtual_interface")
    ]
    if not bit_indices:
        # dernière couche structurale avant PF
        real_idx = [
            i for i, m in enumerate(meta[:-1])
            if not m.get("virtual_interface") and m.get("h_mm") is not None
        ]
        i_last = real_idx[-1] if real_idx else len(H_mm) - 1
        z_t = float(interfaces[i_last]) - 0.01
        mat_t = meta[i_last]["materiau"]
    else:
        i_last = bit_indices[-1]
        z_t = float(interfaces[i_last]) - 0.01
        mat_t = meta[i_last]["materiau"]
    z_z = float(interfaces[-1]) + 0.01
    return {
        "z_eps_t_mm": z_t,
        "z_eps_z_mm": z_z,
        "materiau_eps_t": mat_t,
        "materiau_eps_z": meta[-1]["materiau"],
    }


def compute_mecanical_strains(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
) -> dict[str, Any]:
    H_mm, E, nu, meta, iface_warnings = build_elastic_stack(layers, platform)
    charge = resolve_charge(params)
    depths = critical_depths_mm(meta, H_mm)

    a_mm = charge["rayon_m"] * 1000.0
    d_mm = charge["entraxe_m"] * 1000.0
    q = charge["pression_mpa"]

    # offsets absolus (origine = milieu du jumelage)
    if charge.get("n_roues", 2) >= 2:
        wheel_offsets = [-d_mm / 2.0, d_mm / 2.0]
        x_eval = np.array([0.0, d_mm / 2.0, d_mm / 2.0 + a_mm * 0.5], dtype=float)
    else:
        wheel_offsets = [0.0]
        x_eval = np.array([0.0, a_mm * 0.5], dtype=float)

    # Indices 0 et 1 restent le couple historique (εt d'assise, εz plateforme).
    # Les z supplémentaires ne changent pas la grille de Hankel, qui dépend des abscisses.
    queries = interface_strain_queries(meta, H_mm)
    z_known = [float(depths["z_eps_t_mm"]), float(depths["z_eps_z_mm"])]
    extra_z: list[float] = []
    for query in queries:
        z_mm = float(query["z_mm"])
        if any(abs(z_mm - known) < 1e-6 for known in z_known):
            continue
        if any(abs(z_mm - previous) < 1e-6 for previous in extra_z):
            continue
        extra_z.append(z_mm)
    z_eval = np.array(z_known + extra_z, dtype=float)

    # superposition des roues
    acc_r = np.zeros((len(z_eval), len(x_eval)))
    acc_t = np.zeros((len(z_eval), len(x_eval)))
    acc_z = np.zeros((len(z_eval), len(x_eval)))
    for wx in wheel_offsets:
        # distance radiale de chaque point d'évaluation à la roue
        r_rel = np.abs(x_eval - wx)
        resp = _pymastic_core(q, a_mm, r_rel, z_eval, np.array(H_mm), np.array(E), np.array(nu))
        acc_r += resp["Strain_R"]
        acc_t += resp["Strain_T"]
        acc_z += resp["Strain_Z"]

    samples_t = []
    samples_z = []
    for ix, x in enumerate(x_eval):
        # traction = -strain (compression positive)
        eps_t_udef = max(-acc_r[0, ix], -acc_t[0, ix], 0.0) * 1e6
        eps_z_udef = max(acc_z[1, ix], 0.0) * 1e6
        samples_t.append({"x_mm": float(x), "eps_t_udef": eps_t_udef})
        samples_z.append({"x_mm": float(x), "eps_z_udef": eps_z_udef})

    best_t = max(samples_t, key=lambda s: s["eps_t_udef"])
    best_z = max(samples_z, key=lambda s: s["eps_z_udef"])
    best_t_ix = samples_t.index(best_t)
    best_z_ix = samples_z.index(best_z)

    def _iz(z_mm: float) -> int:
        for iz, depth in enumerate(z_eval):
            if abs(float(depth) - z_mm) < 1e-6:
                return iz
        raise ValueError(f"Profondeur {z_mm} mm absente de l'évaluation mécanique.")

    points_calcul: list[dict[str, Any]] = []
    for query in queries:
        iz = _iz(float(query["z_mm"]))
        for ix, x in enumerate(x_eval):
            if query["composante"] == "eps_t":
                valeur = max(-float(acc_r[iz, ix]), -float(acc_t[iz, ix]), 0.0) * 1e6
            else:
                valeur = max(float(acc_z[iz, ix]), 0.0) * 1e6
            critique = "non"
            if (
                query["composante"] == "eps_t"
                and abs(float(query["z_mm"]) - float(depths["z_eps_t_mm"])) < 1e-6
                and ix == best_t_ix
            ):
                critique = "reglementaire_eps_t"
            elif (
                query["composante"] == "eps_z"
                and abs(float(query["z_mm"]) - float(depths["z_eps_z_mm"])) < 1e-6
                and ix == best_z_ix
            ):
                critique = "reglementaire_eps_z"
            points_calcul.append(
                {
                    "indice_couche": int(query["indice_couche"]),
                    "materiau": query["materiau"],
                    "z_mm": float(query["z_mm"]),
                    "x_mm": float(x),
                    "position": _abscissa_name(float(x), d_mm, float(charge.get("n_roues") or 2)),
                    "composante": query["composante"],
                    "role": query["role"],
                    "valeur_udef": valeur,
                    "point_critique": critique,
                }
            )
    grouped: dict[tuple, list[int]] = {}
    for index, row in enumerate(points_calcul):
        key = (row["indice_couche"], row["composante"], row["role"])
        grouped.setdefault(key, []).append(index)
    for indexes in grouped.values():
        winner = max(indexes, key=lambda index: points_calcul[index]["valeur_udef"])
        if points_calcul[winner]["point_critique"] == "non":
            points_calcul[winner]["point_critique"] = "max_interface"
    for row in points_calcul:
        row["valeur_udef"] = round(float(row["valeur_udef"]), 2)

    warnings = list(iface_warnings)
    if any("intercalaire mince" in str(w) for w in iface_warnings):
        warnings.append(
            "Modèle d’interface approximatif (intercalaire mince) — "
            "pas un contact glissant Maina–Matsui complet type Alizé propriétaire."
        )

    pf_meta = next((m for m in meta if m.get("halfspace")), {}) or {}
    return {
        "ok": True,
        "epsT_calc": round(float(best_t["eps_t_udef"]), 2),
        "epsZ_calc": round(float(best_z["eps_z_udef"]), 2),
        "charge": charge,
        "stack": {
            "H_mm": H_mm,
            "E_mpa": E,
            "nu": nu,
            "materiaux": [m["materiau"] for m in meta],
            "platform_E": pf_meta.get("E"),
            "platform_E_origin": pf_meta.get("E_origin"),
            "platform_ev2": pf_meta.get("ev2"),
        },
        "depths": depths,
        "samples_t": [{"x_mm": s["x_mm"], "eps_t_udef": round(s["eps_t_udef"], 2)} for s in samples_t],
        "samples_z": [{"x_mm": s["x_mm"], "eps_z_udef": round(s["eps_z_udef"], 2)} for s in samples_z],
        "points_calcul": points_calcul,
        "engine": "ralab_mecanique_v1",
        "warnings": warnings,
    }


def _conclusion_from_values(adm_t, calc_t, adm_z, calc_z) -> str:
    parts = []
    for label, adm, calc in (("εt", adm_t, calc_t), ("εz", adm_z, calc_z)):
        if adm is None or calc is None or float(adm) == 0:
            continue
        conso = float(calc) / float(adm)
        if conso <= 0.9:
            parts.append(f"{label} conforme ({conso * 100:.0f}%)")
        elif conso <= 1.0:
            parts.append(f"{label} limite ({conso * 100:.0f}%)")
        else:
            parts.append(f"{label} non conforme ({conso * 100:.0f}%)")
    return " · ".join(parts) if parts else "Sollicitations calculées"


def _apply_calc_to_criteria(
    criteria: list[dict],
    *,
    eps_t: float,
    eps_z: float,
    mat_t: str,
    mat_z: str,
    points: list[dict] | None = None,
) -> list[dict]:
    out = []
    found_t = found_z = False
    for crit in criteria:
        c = dict(crit)
        key = str(c.get("critere") or "")
        if key == "fatigue_epsilonT":
            c["valeur_calculee"] = eps_t
            if not c.get("materiau"):
                c["materiau"] = mat_t
            found_t = True
        elif key == "plateforme_epsilonZ":
            c["valeur_calculee"] = eps_z
            c["commentaire"] = (
                (c.get("commentaire") or "")
                + " Valeur calculée = εz du demi-espace (arase), pas la surface de plate-forme."
            ).strip()
            if not c.get("materiau"):
                c["materiau"] = mat_z
            found_z = True
        elif key in {"gnt_epsilonZ", "surface_plateforme_epsilonZ"} and c.get("requis") is not False:
            role = "sommet_gnt" if key == "gnt_epsilonZ" else "surface_plateforme"
            rows = [
                p for p in (points or [])
                if p.get("role") == role and p.get("composante") == "eps_z"
            ]
            if not rows and key == "surface_plateforme_epsilonZ":
                rows = [
                    p for p in (points or [])
                    if p.get("role") == "sommet_plateforme" and p.get("composante") == "eps_z"
                ]
                c["commentaire"] = (
                    (c.get("commentaire") or "")
                    + " Sans couche de forme, la plate-forme se confond avec l'arase."
                ).strip()
            if rows and c.get("valeur_admissible"):
                peak = max(rows, key=lambda p: float(p["valeur_udef"]))
                c["valeur_calculee"] = peak["valeur_udef"]
                c["position"] = peak.get("position")
                c["z_mm"] = peak.get("z_mm")
                conso = float(peak["valeur_udef"]) / float(c["valeur_admissible"])
                c["consommation"] = round(conso, 4)
                c["statut"] = "Non conforme" if conso > 1.0005 else "Conforme"
        out.append(c)
    # Ne pas inventer un critère εt si l'étape réglementaire ne l'a pas retenu
    # (ex. roulement mince sans assise liée → contrôle principal εz).
    if not found_z:
        out.append(
            {
                "critere": "plateforme_epsilonZ",
                "materiau": mat_z,
                "couche": mat_z,
                "profondeur": "sommet PF",
                "valeur_admissible": None,
                "valeur_calculee": eps_z,
                "unite": "µdéf",
                "sens_verification": "inferieur_ou_egal",
                "statut": "Non renseigné",
                "commentaire": "εz calc RaLab mécanique v1",
            }
        )
    return out


def run_mecanique_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
    criteria: list[dict] | None = None,
    results: dict | None = None,
) -> dict[str, Any]:
    try:
        mech = compute_mecanical_strains(layers=layers, platform=platform, params=params)
    except Exception as exc:
        return {
            "ok": False,
            "warnings": [str(exc)],
            "results": results or {},
            "criteria": criteria or [],
            "report": {},
            "params": params or {},
        }

    results_out = dict(results or {})
    results_out["epsT_calc"] = mech["epsT_calc"]
    results_out["epsZ_calc"] = mech["epsZ_calc"]
    results_out["mecanique_report"] = {
        "engine": mech["engine"],
        "charge": mech["charge"],
        "depths": mech["depths"],
        "samples_t": mech["samples_t"],
        "samples_z": mech["samples_z"],
        "points_calcul": mech["points_calcul"],
        "stack": mech["stack"],
    }
    results_out["origin"] = "ralab_mecanique_v1"
    if results_out.get("epsT_adm") is not None or results_out.get("epsZ_adm") is not None:
        results_out["conclusion"] = _conclusion_from_values(
            results_out.get("epsT_adm"),
            results_out.get("epsT_calc"),
            results_out.get("epsZ_adm"),
            results_out.get("epsZ_calc"),
        )
    else:
        results_out["conclusion"] = "Sollicitations mécaniques calculées (Etape 2). Lancer Etape 1 pour VA."
    results_out["observations"] = (
        "Calcul mécanique RaLab v1 (multicouche élastique + jumelage FR). "
        "Approximation Burmister — à confronter aux références Excel / Alizé."
    )

    criteria_out = _apply_calc_to_criteria(
        list(criteria or []),
        eps_t=mech["epsT_calc"],
        eps_z=mech["epsZ_calc"],
        mat_t=mech["depths"]["materiau_eps_t"],
        mat_z=mech["depths"]["materiau_eps_z"],
        points=mech.get("points_calcul"),
    )
    params_out = dict(params or {})
    params_out["engine_mecanique"] = "ralab_mecanique_v1"
    params_out["charge_rayon"] = mech["charge"]["rayon_m"]
    params_out["charge_pression"] = mech["charge"]["pression_mpa"]
    params_out["charge_entraxe"] = mech["charge"]["entraxe_m"]
    params_out["charge_poids_roue"] = mech["charge"]["force_roue_kn"]

    return {
        "ok": True,
        "warnings": mech.get("warnings") or [],
        "results": results_out,
        "criteria": criteria_out,
        "params": params_out,
        "report": results_out["mecanique_report"],
    }


def run_complet_payload(
    *,
    traffic: dict,
    platform: dict,
    params: dict,
    layers: list[dict],
    criteria: list[dict] | None = None,
    gel: dict | None = None,
) -> dict[str, Any]:
    from app.services.alize_alerts import build_alize_alerts
    from app.services.alize_coherence import (
        ENGINE_VERSION,
        calculation_input_signature,
        domain_blocks_mechanical,
        fatigue_input_signature,
        guard_no_layer_fusion,
        resolve_dimensioning_domain,
        stamp_current_results,
    )
    from app.services.alize_gel import run_gel_payload
    from app.services.alize_reglementaire import resolve_layer_interfaces, run_reglementaire_payload
    from app.services.alize_sensibilite import _with_eeq, find_machefer_index, run_sensibilite_payload
    from app.services.traced_value import traced

    layers_work = guard_no_layer_fusion(layers)
    domain_info = resolve_dimensioning_domain(
        traffic=traffic,
        params=params,
        layers=layers_work,
    )
    domain_block = domain_blocks_mechanical(domain_info)
    if domain_block:
        params_blocked = dict(params or {})
        params_blocked.update({
            "dimensioning_domain": domain_info["dimensioning_domain"],
            "dimensioning_domain_source": domain_info.get("dimensioning_domain_source"),
        })
        return {
            "ok": False,
            "warnings": list(domain_info.get("warnings") or []) + [domain_block],
            "traffic": traffic,
            "params": params_blocked,
            "results": {
                "dimensioning_domain": domain_info["dimensioning_domain"],
                "result_status": "invalid",
                "engine_version": ENGINE_VERSION,
            },
            "criteria": criteria or [],
            "gel": gel or {},
            "report": {"dimensioning_domain": domain_info},
        }

    iface_info = resolve_layer_interfaces(layers_work)
    if iface_info.get("unknown_blocks_calculation"):
        params_blocked = dict(params or {})
        params_blocked["dimensioning_domain"] = domain_info["dimensioning_domain"]
        params_blocked["interfaces"] = iface_info.get("interfaces")
        params_blocked["scenario_interface"] = iface_info.get("scenario_interface")
        return {
            "ok": False,
            "warnings": [
                "Interface unknown — calcul mécanique refusé jusqu'à choix explicite "
                "(collé / semi-collé / glissant). Pas de conversion silencieuse vers collé."
            ],
            "traffic": traffic,
            "params": params_blocked,
            "results": {
                "dimensioning_domain": domain_info["dimensioning_domain"],
                "result_status": "invalid",
                "engine_version": ENGINE_VERSION,
                "interfaces": iface_info.get("interfaces"),
            },
            "criteria": criteria or [],
            "gel": gel or {},
            "report": {"interfaces": iface_info, "dimensioning_domain": domain_info},
        }

    sens_cfg = (params or {}).get("sensibilite") or {}
    eeq_ret = _num(sens_cfg.get("eeq_retenu_mpa"))
    idx_eeq = find_machefer_index(layers_work, sens_cfg.get("layer_match"))
    if idx_eeq is not None and eeq_ret is not None:
        layers_work = _with_eeq(layers_work, idx_eeq, eeq_ret)

    input_errors = validate_alize_inputs(layers=layers_work, traffic=traffic, platform=platform)
    if input_errors:
        return {
            "ok": False,
            "warnings": input_errors,
            "traffic": traffic,
            "params": params,
            "results": {},
            "criteria": criteria or [],
            "gel": gel or {},
            "report": {},
        }

    reg = run_reglementaire_payload(
        traffic=traffic,
        platform=platform,
        params=params,
        layers=layers_work,
        criteria=criteria,
    )
    if not reg.get("ok"):
        return reg

    mec = run_mecanique_payload(
        layers=layers_work,
        platform=platform,
        params=reg.get("params") or params,
        criteria=reg.get("criteria") or [],
        results=reg.get("results") or {},
    )
    if not mec.get("ok"):
        out = dict(reg)
        out["ok"] = False
        out["warnings"] = list(reg.get("warnings") or []) + list(mec.get("warnings") or [])
        return out

    results = dict(mec["results"])
    results["reglementaire_report"] = reg.get("report") or {}
    results["ks"] = (reg.get("results") or {}).get("ks") or (reg.get("params") or {}).get("ks")
    results["platform_E"] = (reg.get("params") or {}).get("platform_E")
    results["platform_E_origin"] = (reg.get("params") or {}).get("platform_E_origin")
    results["platform_classe_visee"] = (reg.get("params") or {}).get("platform_classe_visee")
    results["classe_plateforme"] = (reg.get("params") or {}).get("classe_plateforme")
    results["ks_layer"] = (reg.get("params") or {}).get("ks_layer")
    npl = reg.get("traffic", {}).get("npl_calcule")
    ne = reg.get("traffic", {}).get("ne_calcule") or results.get("ne")
    results["npl"] = traced(
        npl,
        "PL",
        source_type="calculated",
        formule="NPL = MJA_PL × 365 × durée   (croissance 0 % : pas de facteur (1+τ))",
        details={
            "mja_pl": traffic.get("mja_pl"),
            "duree_ans": traffic.get("duree_ans"),
            "croissance_pct": traffic.get("croissance_pct") or 0,
        },
    )
    results["ne"] = traced(
        ne,
        "essieux équivalents",
        source_type="calculated",
        formule="NE = NPL × CAM",
        details={"npl": npl, "cam": traffic.get("cam") or params.get("cam")},
    )
    ez = results.get("epsZ_calc")
    ez_adm = results.get("epsZ_adm")
    if ez is not None and ez_adm:
        taux = 100.0 * float(ez) / float(ez_adm)
        results["taux_ez_pct"] = round(taux, 2)
        results["marge_ez_pct"] = round(100.0 - taux, 2)
        results["marge_ez_udef"] = round(float(ez_adm) - float(ez), 2)
        from app.services.alize_sensibilite import avis_taux
        results["avis_ez"] = avis_taux(taux)

    warnings = list(reg.get("warnings") or []) + list(mec.get("warnings") or [])
    gel_run = run_gel_payload(gel or {}, layers_work)
    warnings.extend(gel_run.get("warnings") or [])
    gel_inputs = gel_run.get("gel") if gel_run.get("gel") is not None else dict(gel or {})
    gel_results = dict(gel_run.get("results") or {})
    gel_snapshot = gel_run.get("input_snapshot") or {}
    gel_view = {**gel_inputs, **gel_results}

    sens = run_sensibilite_payload(
        layers=layers_work,
        platform=platform,
        params=reg.get("params") or params,
        ez_adm=_num(ez_adm),
    )
    if sens.get("ok"):
        results["sensibilite"] = sens["sensibilite"]
        warnings.extend(sens.get("warnings") or [])
    elif (params or {}).get("sensibilite", {}).get("enabled"):
        warnings.extend(sens.get("warnings") or [])

    alerts = build_alize_alerts(
        layers=layers_work,
        platform=platform,
        traffic=reg.get("traffic") or traffic,
        results=results,
        gel=gel_view,
        sensibilite=results.get("sensibilite"),
        warnings=[],
    )
    results["alerts"] = alerts
    results["reglementaire_report"] = reg.get("report") or {}
    results["origin"] = "ralab_complet_v1"
    from app.services.alize_familles import evaluate_vertical_criteria, trace_modele_souple

    if ne:
        report = results.get("mecanique_report") or {}
        vertical = evaluate_vertical_criteria(
            layers=layers_work,
            points=report.get("points_calcul") or [],
            ne=float(ne),
        )
        results["criteres_verticaux"] = vertical
        results["modele_normatif"] = trace_modele_souple(layers_work, ne=float(ne))
    results["conclusion"] = _conclusion_from_values(
        results.get("epsT_adm"),
        results.get("epsT_calc"),
        results.get("epsZ_adm"),
        results.get("epsZ_calc"),
    )
    vertical = results.get("criteres_verticaux") or {}
    extras = []
    for label, block in (("GNT", vertical.get("gnt") or {}), ("plateforme", vertical.get("plateforme") or {})):
        if block.get("requis") and block.get("taux_pct") is not None:
            extras.append(f"εz {label} {block.get('avis')} ({block.get('taux_pct')} %)")
    if extras:
        results["conclusion"] = (results.get("conclusion") or "") + " · " + " · ".join(extras)
    if results.get("avis_ez"):
        results["conclusion"] = (
            f"εz arase {results['avis_ez']} ({results.get('taux_ez_pct')} %) · "
            + (results.get("conclusion") or "")
        )
    results["observations"] = (
        "Calcul complet RaLab : NE + VA (NF P98-086) + multicouche élastique + sensibilité Eeq + gel simplifié. "
        "Les hypothèses restent visibles ; aucun calage artificiel des valeurs de référence."
    )
    params_out = dict(mec.get("params") or {})
    params_out["engine"] = "ralab_complet_v1"
    params_out["dimensioning_domain"] = domain_info["dimensioning_domain"]
    params_out["dimensioning_domain_source"] = domain_info.get("dimensioning_domain_source")
    params_out["interfaces"] = iface_info.get("interfaces")
    params_out["scenario_interface"] = iface_info.get("scenario_interface")
    snap = dict(params_out.get("input_snapshot") or {})
    snap["gel"] = gel_snapshot
    params_out["input_snapshot"] = snap
    results["gel"] = gel_results
    results["dimensioning_domain"] = domain_info["dimensioning_domain"]
    signature = calculation_input_signature(
        traffic=reg.get("traffic") or traffic,
        platform=platform,
        params=params_out,
        layers=layers_work,
    )
    fat_sig = fatigue_input_signature(
        traffic=reg.get("traffic") or traffic,
        platform=platform,
        params=params_out,
        layers=layers_work,
    )
    fat_missing = list((reg.get("results") or {}).get("fatigue_missing_inputs") or [])
    fat_ok = bool((reg.get("results") or {}).get("fatigue_calculable")) and results.get("epsT_adm") not in (None, "")
    results["fatigue_calculable"] = fat_ok
    results["fatigue_missing_inputs"] = fat_missing
    results = stamp_current_results(
        results,
        signature=signature,
        engine_version=ENGINE_VERSION,
        fatigue_signature=fat_sig,
        fatigue_calculable=fat_ok,
        fatigue_missing_inputs=fat_missing,
    )
    return {
        "ok": True,
        "warnings": warnings,
        "traffic": reg["traffic"],
        "params": params_out,
        "results": results,
        "criteria": mec["criteria"],
        "gel": gel_inputs,
        "report": {
            "reglementaire": reg.get("report"),
            "mecanique": mec.get("report"),
            "sensibilite": results.get("sensibilite"),
            "gel": gel_results,
            "alerts": alerts,
        },
    }
