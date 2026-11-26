"""Graphiques des feuilles gel, tracés depuis les séries du solveur."""

from __future__ import annotations

from typing import Any


_COLORS = ("#003170", "#b45309", "#0f766e", "#9f1239")


def _points(series: list[dict], x_key: str, y_key: str) -> list[tuple[float, float]]:
    rows = []
    for item in series or []:
        if not isinstance(item, dict):
            continue
        x = item.get(x_key)
        y = item.get(y_key)
        if x is None or y is None:
            continue
        rows.append((float(x), float(y)))
    return rows


def _bounds(groups: list[list[tuple[float, float]]], extra: list[float] | None = None) -> tuple[float, float, float, float]:
    xs = [x for group in groups for x, _y in group]
    ys = [y for group in groups for _x, y in group]
    ys.extend(extra or [])
    if not xs or not ys:
        return 0.0, 1.0, 0.0, 1.0
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 <= x0:
        x1 = x0 + 1.0
    if y1 <= y0:
        pad = 1.0 if y0 == 0 else abs(y0) * 0.1
        y0 -= pad
        y1 += pad
    return x0, x1, y0, y1


def svg_chart(
    title: str,
    traces: list[dict[str, Any]],
    *,
    xlabel: str,
    ylabel: str,
    hlines: list[tuple[float, str]] | None = None,
    vlines: list[tuple[float, str]] | None = None,
) -> str:
    groups = [trace["points"] for trace in traces if trace.get("points")]
    extra = [value for value, _label in (hlines or [])]
    x0, x1, y0, y1 = _bounds(groups, extra)
    width, height = 520, 176
    left, right, top, bottom = 46, 504, 22, 150

    def px(x: float) -> float:
        return left + (x - x0) / (x1 - x0) * (right - left)

    def py(y: float) -> float:
        return bottom - (y - y0) / (y1 - y0) * (bottom - top)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        f'<text x="8" y="14" font-size="11" font-family="Segoe UI, Arial" fill="#003170" font-weight="700">{_xml(title)}</text>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#94a3b8"/>',
        f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#94a3b8"/>',
    ]
    for value, label in hlines or []:
        y = py(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#b45309" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{right - 2}" y="{y - 3:.1f}" font-size="9" text-anchor="end" fill="#b45309">{_xml(label)}</text>')
    for value, label in vlines or []:
        if not (x0 <= value <= x1):
            continue
        x = px(value)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#0f766e" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{x + 3:.1f}" y="{top + 10}" font-size="9" fill="#0f766e">{_xml(label)}</text>')
    for index, trace in enumerate(traces):
        pts = trace.get("points") or []
        if len(pts) < 2:
            continue
        color = trace.get("color") or _COLORS[index % len(_COLORS)]
        path = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in pts)
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="1.6" points="{path}"/>')
        parts.append(
            f'<text x="{left + 8 + index * 120}" y="{height - 6}" font-size="9" fill="{color}">{_xml(trace.get("label") or "")}</text>'
        )
    parts.append(f'<text x="{left}" y="{height - 18}" font-size="9" fill="#64748b">{_xml(xlabel)}</text>')
    parts.append(f'<text x="4" y="{(top + bottom) / 2:.0f}" font-size="9" fill="#64748b" transform="rotate(-90 4 {(top + bottom) / 2:.0f})">{_xml(ylabel)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_structure(layers: list[dict[str, Any]]) -> str:
    rows = []
    for layer in layers or []:
        name = str(layer.get("name") or layer.get("materiau") or "").strip()
        raw = layer.get("thickness_m", layer.get("epaisseur_m"))
        if raw is None and layer.get("epaisseur") not in (None, ""):
            raw = float(layer["epaisseur"]) / 100.0
        if not name or raw in (None, ""):
            continue
        rows.append((name, float(raw)))
    total = sum(item[1] for item in rows) or 1.0
    width, height = 520, 36 + 22 * max(len(rows), 1)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        '<text x="8" y="14" font-size="11" font-family="Segoe UI, Arial" fill="#003170" font-weight="700">Coupe de la structure</text>',
    ]
    y = 24
    for index, (name, thickness) in enumerate(rows):
        bar = max(12.0, 360.0 * thickness / total)
        color = _COLORS[index % len(_COLORS)]
        parts.append(f'<rect x="150" y="{y}" width="{bar:.1f}" height="16" fill="{color}"/>')
        parts.append(f'<text x="8" y="{y + 12}" font-size="10" fill="#172033">{_xml(name)}</text>')
        parts.append(f'<text x="{156 + bar:.1f}" y="{y + 12}" font-size="10" fill="#172033">{thickness * 100:.1f} cm</text>')
        y += 22
    parts.append("</svg>")
    return "".join(parts)


def frost_sheet_svgs(
    series: list[dict],
    layers: list[dict],
    *,
    qpf: float | None,
    temps_j: float | None,
    is_c_j: float | None,
    ia_c_j: float | None,
    profil: list[dict] | None = None,
) -> dict[str, str]:
    q_line = [] if qpf is None else [(qpf, f"QPF {qpf:.3f}")]
    t_line = [] if temps_j is None else [(temps_j, "t*")]
    return {
        "structure": svg_structure(layers),
        "transmission": svg_chart(
            "Transmission du gel à la plateforme — principe de la figure H.3",
            [{"label": "Q plateforme", "points": _points(series, "t_j", "q_platform"), "color": "#003170"}],
            xlabel="t (j)",
            ylabel="Q",
            hlines=q_line,
            vlines=t_line,
        ),
        "determination": svg_chart(
            "Détermination graphique"
            + (f" — IS {is_c_j:.2f} °C.j" if is_c_j is not None else "")
            + (f" — IA {ia_c_j:.2f} °C.j" if ia_c_j is not None else ""),
            [{"label": "Q plateforme", "points": _points(series, "t_j", "q_platform"), "color": "#003170"}],
            xlabel="t (j)",
            ylabel="Q plateforme",
            hlines=q_line,
            vlines=t_line,
        ),
        "temperatures": svg_chart(
            "Températures de surface et de plateforme",
            [
                {"label": "Surface", "points": _points(series, "t_j", "t_surface"), "color": "#003170"},
                {"label": "Plateforme", "points": _points(series, "t_j", "t_platform"), "color": "#b45309"},
            ],
            xlabel="t (j)",
            ylabel="T (°C)",
        ),
        "indices": svg_chart(
            "Indices de gel cumulés",
            [
                {"label": "IS surface", "points": _points(series, "t_j", "is"), "color": "#003170"},
                {"label": "I plateforme", "points": _points(series, "t_j", "i_platform"), "color": "#0f766e"},
            ],
            xlabel="t (j)",
            ylabel="°C.j",
        ),
        "front": svg_chart(
            "Propagation du front de gel",
            [{"label": "Zgel", "points": _points(series, "t_j", "zgel_m"), "color": "#9f1239"}],
            xlabel="t (j)",
            ylabel="z (m)",
            vlines=t_line,
        ),
        "profil": svg_chart(
            "Température dans le domaine thermique au passage",
            [{"label": "T(z)", "points": _points(profil or [], "z_m", "t_c"), "color": "#003170"}],
            xlabel="z (m)",
            ylabel="T (°C)",
        ) if profil else "",
    }


def draw_chart(page, rect, title: str, traces: list[dict[str, Any]], *, hlines=None, vlines=None) -> None:
    import fitz

    blue = (0 / 255, 49 / 255, 112 / 255)
    ink = (0.10, 0.13, 0.18)
    page.draw_rect(rect, color=(0.82, 0.85, 0.89), width=0.4)
    page.insert_text((rect.x0 + 6, rect.y0 + 11), title[:90], fontsize=8, fontname="FB", color=blue)
    plot = fitz.Rect(rect.x0 + 28, rect.y0 + 18, rect.x1 - 8, rect.y1 - 16)
    groups = [trace["points"] for trace in traces if trace.get("points")]
    extra = [value for value, _label in (hlines or [])]
    x0, x1, y0, y1 = _bounds(groups, extra)
    page.draw_line(fitz.Point(plot.x0, plot.y0), fitz.Point(plot.x0, plot.y1), color=(0.58, 0.64, 0.72), width=0.6)
    page.draw_line(fitz.Point(plot.x0, plot.y1), fitz.Point(plot.x1, plot.y1), color=(0.58, 0.64, 0.72), width=0.6)

    def px(x: float) -> float:
        return plot.x0 + (x - x0) / (x1 - x0) * plot.width

    def py(y: float) -> float:
        return plot.y1 - (y - y0) / (y1 - y0) * plot.height

    for value, _label in hlines or []:
        page.draw_line(fitz.Point(plot.x0, py(value)), fitz.Point(plot.x1, py(value)), color=(0.71, 0.33, 0.04), width=0.6)
    for value, _label in vlines or []:
        if x0 <= value <= x1:
            page.draw_line(fitz.Point(px(value), plot.y0), fitz.Point(px(value), plot.y1), color=(0.06, 0.46, 0.43), width=0.6)
    palette = ((0.0, 0.19, 0.44), (0.71, 0.33, 0.04), (0.06, 0.46, 0.43), (0.62, 0.07, 0.22))
    for index, trace in enumerate(traces):
        pts = trace.get("points") or []
        if len(pts) < 2:
            continue
        shape = page.new_shape()
        shape.draw_polyline([fitz.Point(px(x), py(y)) for x, y in pts])
        shape.finish(color=palette[index % len(palette)], width=1.1)
        shape.commit()


def draw_structure(page, rect, layers: list[dict[str, Any]]) -> None:
    import fitz

    blue = (0 / 255, 49 / 255, 112 / 255)
    page.draw_rect(rect, color=(0.82, 0.85, 0.89), width=0.4)
    page.insert_text((rect.x0 + 6, rect.y0 + 11), "Coupe de la structure", fontsize=8, fontname="FB", color=blue)
    rows = []
    for layer in layers or []:
        name = str(layer.get("name") or "").strip()
        text = str(layer.get("thickness") or "")
        if name:
            rows.append((name, text))
    y = rect.y0 + 22
    palette = ((0.0, 0.19, 0.44), (0.71, 0.33, 0.04), (0.06, 0.46, 0.43), (0.62, 0.07, 0.22))
    for index, (name, thickness) in enumerate(rows[:8]):
        page.draw_rect(fitz.Rect(rect.x0 + 150, y, rect.x0 + 150 + 80 + index * 12, y + 10), color=palette[index % 4], fill=palette[index % 4])
        page.insert_text((rect.x0 + 6, y + 9), name[:32], fontsize=7.5, fontname="FR", color=(0.1, 0.13, 0.18))
        page.insert_text((rect.x0 + 280, y + 9), thickness, fontsize=7.5, fontname="FR", color=(0.1, 0.13, 0.18))
        y += 14


def _xml(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
