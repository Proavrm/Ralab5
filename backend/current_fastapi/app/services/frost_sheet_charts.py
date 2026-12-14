"""Graphiques des feuilles gel. Les polylignes PDF restent ouvertes."""

from __future__ import annotations

import math
from typing import Any


def _num(value: Any) -> str:
    text = f"{float(value):.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def transmission_points(series: list[dict]) -> list[tuple[float, float]]:
    """Couples (QPF(t), √IS(t)) enregistrés. L'abscisse n'est pas le temps."""
    rows = []
    for item in series or []:
        if not isinstance(item, dict):
            continue
        quantity = item.get("q_platform", item.get("q_pf"))
        index = item.get("is")
        if quantity is None or index is None:
            continue
        rows.append((float(quantity), math.sqrt(max(0.0, float(index)))))
    return rows


def reference_sqrt(ir: float | None) -> float | None:
    """Ordonnée du seuil IR : √[0,7 × (IR − 10)]."""
    if ir is None:
        return None
    inside = 0.7 * (float(ir) - 10.0)
    if inside <= 0:
        return None
    return math.sqrt(inside)


def _ticks(start: float, end: float, count: int = 5) -> list[float]:
    if end <= start:
        end = start + 1.0
    span = end - start
    raw = span / max(count, 1)
    magnitude = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    step = magnitude
    for mult in (1, 2, 2.5, 5, 10):
        step = mult * magnitude
        if span / step <= count + 0.2:
            break
    first = math.ceil((start - 1e-9) / step) * step
    values = []
    cursor = first
    while cursor <= end + step * 0.01:
        if cursor >= start - step * 0.01:
            values.append(round(cursor, 6))
        cursor += step
    return values or [start, end]


def _bounds(points: list[tuple[float, float]], extra_x: list[float], extra_y: list[float]) -> tuple[float, float, float, float]:
    xs = [x for x, _y in points] + extra_x
    ys = [y for _x, y in points] + extra_y
    if not xs or not ys:
        return 0.0, 1.0, 0.0, 1.0
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x0 > 0:
        x0 = 0.0
    if y0 > 0:
        y0 = 0.0
    if x1 <= x0:
        x1 = x0 + 1.0
    if y1 <= y0:
        y1 = y0 + 1.0
    x1 += (x1 - x0) * 0.04
    y1 += (y1 - y0) * 0.08
    return x0, x1, y0, y1


def stroke_open(page, points: list[tuple[float, float]], color: tuple[float, float, float], width: float = 1.3) -> None:
    """Trace une polyligne ouverte. Aucun segment ne relie la fin au début."""
    import fitz

    if len(points) < 2:
        return
    shape = page.new_shape()
    shape.draw_polyline([fitz.Point(x, y) for x, y in points])
    shape.finish(color=color, width=width, closePath=False)
    shape.commit()


def _metres(layer: dict) -> float | None:
    raw = layer.get("thickness_m", layer.get("epaisseur_m"))
    if isinstance(raw, dict):
        raw = raw.get("value")
    if raw in (None, ""):
        raw = None
    if raw is None and layer.get("epaisseur") not in (None, ""):
        raw = float(str(layer["epaisseur"]).replace(",", ".")) / 100.0
    if raw is None:
        text = str(layer.get("thickness") or "").replace(",", ".").strip()
        if text.endswith("cm"):
            raw = float(text.split()[0]) / 100.0
        elif text.endswith("m") and "demi" not in text:
            raw = float(text.split()[0])
    if raw in (None, ""):
        return None
    return float(raw)


def _layer_kind(name: str, role: str) -> str:
    blob = f"{name} {role}".lower()
    if "forme" in blob or "hn" in role.lower():
        return "forme"
    if "reservoir" in blob or "réservoir" in blob:
        return "reservoir"
    if "gnt" in blob or "sableuse" in blob:
        return "gnt"
    token = name.upper().replace(" ", "")
    if token.startswith("BB"):
        return "bitume"
    return "chaussee"


def _layer_rows(layers: list[dict]) -> list[tuple[str, float, str]]:
    rows = []
    for layer in layers or []:
        name = str(layer.get("name") or layer.get("materiau") or "").strip()
        raw = _metres(layer)
        if not name or raw is None or raw <= 0:
            continue
        rows.append((name, raw, _layer_kind(name, str(layer.get("role") or ""))))
    return rows


def thermal_interfaces(layers: list[dict] | None) -> list[tuple[float, str]]:
    """Interfaces des couches thermiques finies. La couche de forme n'y entre pas."""
    finite: list[tuple[str, float]] = []
    for layer in layers or []:
        if not isinstance(layer, dict) or layer.get("halfspace"):
            continue
        name = str(layer.get("name") or layer.get("materiau") or layer.get("material") or "").strip()
        if "forme" in name.lower():
            continue
        thickness = _metres(layer)
        if thickness is None or thickness <= 0:
            continue
        finite.append((name, thickness))
    depth = 0.0
    rows: list[tuple[float, str]] = []
    for index, (_name, thickness) in enumerate(finite):
        depth += thickness
        label = "Plateforme" if index == len(finite) - 1 else f"Interface {depth * 100:.0f} cm"
        rows.append((round(depth, 4), label))
    return rows


def _xml(value: str) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_structure(layers: list[dict[str, Any]]) -> str:
    rows = _layer_rows(layers)
    total = sum(item[1] for item in rows) or 1.0
    plot_h = 220.0
    top = 28.0
    width, height = 520, int(top + plot_h + 36)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        '<text x="8" y="16" font-size="12" font-family="Segoe UI, Arial" fill="#003170" font-weight="700">Coupe de la structure</text>',
    ]
    cursor = top
    pavement = sum(item[1] for item in rows if item[2] != "forme")
    colors = {
        "bitume": "#2a3140",
        "gnt": "#c4a15a",
        "reservoir": "#7fa8bc",
        "chaussee": "#4b5563",
        "forme": "#d6c4a1",
    }
    labels: list[tuple[float, str]] = []
    for name, thickness, kind in rows:
        height_px = plot_h * thickness / total
        fill = colors[kind]
        parts.append(f'<rect x="150" y="{cursor:.1f}" width="70" height="{height_px:.1f}" fill="{fill}" stroke="#172033"/>')
        labels.append((cursor + height_px / 2 + 4, f"{name} — {thickness * 100:.1f} cm"))
        cursor += height_px
    placed = top
    for preferred, label in labels:
        y = preferred if preferred >= placed + 13 else placed + 13
        placed = y
        parts.append(f'<text x="228" y="{y:.1f}" font-size="11" fill="#172033">{_xml(label)}</text>')
    base = top + plot_h
    pf = top + plot_h * pavement / total
    if base - pf > 2:
        parts.append(f'<line x1="130" y1="{pf:.1f}" x2="220" y2="{pf:.1f}" stroke="#003170" stroke-width="1.2"/>')
        parts.append(f'<text x="8" y="{pf + 4:.1f}" font-size="10" fill="#003170">Plateforme</text>')
    parts.append(f'<line x1="130" y1="{base:.1f}" x2="220" y2="{base:.1f}" stroke="#9f1239" stroke-width="1.2"/>')
    parts.append(f'<text x="8" y="{base + 4:.1f}" font-size="10" fill="#9f1239">Arase</text>')
    parts.append(f'<text x="8" y="{height - 8}" font-size="10" fill="#172033">Épaisseur totale {total * 100:.1f} cm. La couche de forme entre dans Qng et n’est pas une couche de la colonne thermique.</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_h3(series, *, qpf, is_value, ia, ir) -> str:
    points = transmission_points(series)
    sqrt_is = math.sqrt(is_value) if is_value not in (None, "") and float(is_value) >= 0 else None
    threshold = reference_sqrt(ir)
    extra_x = [float(qpf)] if qpf is not None else []
    extra_y = [value for value in (sqrt_is, threshold) if value is not None]
    x0, x1, y0, y1 = _bounds(points, extra_x, extra_y)
    width, height = 680, 300
    left, right, top, bottom = 58, 650, 28, 230

    def px(x: float) -> float:
        return left + (x - x0) / (x1 - x0) * (right - left)

    def py(y: float) -> float:
        return bottom - (y - y0) / (y1 - y0) * (bottom - top)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        '<text x="8" y="16" font-size="12" font-family="Segoe UI, Arial" fill="#003170" font-weight="700">Transmission du gel — figure H.3</text>',
    ]
    for tick in _ticks(x0, x1):
        x = px(tick)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{x:.1f}" y="{bottom + 14}" font-size="10" text-anchor="middle" fill="#172033">{_num(tick)}</text>')
    for tick in _ticks(y0, y1):
        y = py(tick)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{left - 6}" y="{y + 3:.1f}" font-size="10" text-anchor="end" fill="#172033">{_num(tick)}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#172033"/>')
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#172033"/>')
    if len(points) >= 2:
        path = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in points)
        parts.append(f'<polyline fill="none" stroke="#003170" stroke-width="1.8" points="{path}"/>')
    if qpf is not None and sqrt_is is not None:
        parts.append(f'<line x1="{px(float(qpf)):.1f}" y1="{bottom}" x2="{px(float(qpf)):.1f}" y2="{py(sqrt_is):.1f}" stroke="#b45309" stroke-dasharray="4 3"/>')
        parts.append(f'<line x1="{px(float(qpf)):.1f}" y1="{py(sqrt_is):.1f}" x2="{left}" y2="{py(sqrt_is):.1f}" stroke="#b45309" stroke-dasharray="4 3"/>')
        parts.append(f'<circle cx="{px(float(qpf)):.1f}" cy="{py(sqrt_is):.1f}" r="3.2" fill="#b45309"/>')
    if threshold is not None:
        parts.append(f'<line x1="{left}" y1="{py(threshold):.1f}" x2="{right}" y2="{py(threshold):.1f}" stroke="#9f1239" stroke-dasharray="2 2"/>')
    caption = []
    if is_value is not None:
        caption.append(f"IS = {_num(is_value)} °C.j")
    if sqrt_is is not None:
        caption.append(f"√IS = {_num(sqrt_is)}")
    if ia is not None:
        caption.append(f"IA = {_num(ia)} °C.j")
    if ir is not None:
        caption.append(f"IR = {_num(ir)} °C.j")
    if ia is not None and ir is not None:
        caption.append(f"IA − IR = {_num(float(ia) - float(ir))} °C.j")
    parts.append(f'<text x="{left}" y="268" font-size="11" fill="#172033">{_xml("   ".join(caption))}</text>')
    parts.append(f'<text x="{(left + right) / 2:.0f}" y="292" font-size="11" text-anchor="middle" fill="#172033">QPF(t) = √It(t)  (°C.j)½</text>')
    parts.append(f'<text x="16" y="{(top + bottom) / 2:.0f}" font-size="11" fill="#172033" transform="rotate(-90 16 {(top + bottom) / 2:.0f})">√IS(t)  (°C.j)½</text>')
    parts.append("</svg>")
    return "".join(parts)


def _svg_time_chart(title, traces, *, xlabel, ylabel, hlines=None, y_down=False) -> str:
    groups = [trace["points"] for trace in traces if trace.get("points")]
    xs = [x for group in groups for x, _y in group]
    ys = [y for group in groups for _x, y in group]
    ys.extend(value for value, _label in (hlines or []))
    if not xs or not ys:
        return ""
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 <= x0:
        x1 = x0 + 1
    if y1 <= y0:
        y1 = y0 + 1
    width, height = 680, 220
    left, right, top, bottom = 52, 650, 24, 176

    def px(x: float) -> float:
        return left + (x - x0) / (x1 - x0) * (right - left)

    def py(y: float) -> float:
        if y_down:
            return top + (y - y0) / (y1 - y0) * (bottom - top)
        return bottom - (y - y0) / (y1 - y0) * (bottom - top)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        f'<text x="8" y="14" font-size="12" font-family="Segoe UI, Arial" fill="#003170" font-weight="700">{_xml(title)}</text>',
    ]
    for tick in _ticks(x0, x1):
        x = px(tick)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{x:.1f}" y="{bottom + 12}" font-size="10" text-anchor="middle">{_num(tick)}</text>')
    for tick in _ticks(y0, y1):
        y = py(tick)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{left - 4}" y="{y + 3:.1f}" font-size="10" text-anchor="end">{_num(tick)}</text>')
    for value, label in hlines or []:
        y = py(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#64748b" stroke-dasharray="3 2"/>')
        parts.append(f'<text x="{right - 4}" y="{max(top + 10, y - 3):.1f}" font-size="10" text-anchor="end">{_xml(label)}</text>')
    colors = ("#003170", "#b45309", "#0f766e")
    for index, trace in enumerate(traces):
        pts = trace.get("points") or []
        if len(pts) < 2:
            continue
        color = colors[index % len(colors)]
        path = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in pts)
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="1.6" points="{path}"/>')
        parts.append(f'<text x="{left + index * 160}" y="{height - 8}" font-size="11" fill="{color}">{_xml(trace.get("label") or "")}</text>')
    parts.append(f'<text x="{(left + right) / 2:.0f}" y="{bottom + 26}" font-size="11" text-anchor="middle">{_xml(xlabel)}</text>')
    parts.append(f'<text x="8" y="{top + 12}" font-size="10" fill="#172033">{_xml(ylabel)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def frost_sheet_svgs(series, layers, *, qpf, temps_j, is_c_j, ia_c_j, ir=None, profil=None, interfaces=None) -> dict[str, str]:
    del temps_j, profil
    from_series = lambda key: [
        (float(item["t_j"]), float(item[key]))
        for item in series or []
        if isinstance(item, dict) and item.get("t_j") is not None and item.get(key) is not None
    ]
    return {
        "structure": svg_structure(layers),
        "transmission": svg_h3(series, qpf=qpf, is_value=is_c_j, ia=ia_c_j, ir=ir),
        "temperatures": _svg_time_chart(
            "Températures",
            [
                {"label": "Surface", "points": from_series("t_surface")},
                {"label": "Plateforme", "points": from_series("t_platform")},
            ],
            xlabel="Temps (j)",
            ylabel="T (°C)",
            hlines=[(0.0, "0 °C")],
        ),
        "indices": _svg_time_chart(
            "Indices de gel cumulés",
            [
                {"label": "IS(t) surface", "points": from_series("is")},
                {"label": "It(t) plateforme", "points": from_series("i_platform")},
            ],
            xlabel="Temps (j)",
            ylabel="Indice (°C.j)",
        ),
        "front": _svg_time_chart(
            "Front de gel",
            [{"label": "Front de gel", "points": from_series("zgel_m")}],
            xlabel="Temps (j)",
            ylabel="Profondeur (m)",
            hlines=[(depth, label) for depth, label in (interfaces or [])],
            y_down=True,
        ),
    }


def _map(plot, x0, x1, y0, y1, x, y, *, y_down=False):
    px = plot.x0 + (x - x0) / (x1 - x0) * plot.width
    if y_down:
        py = plot.y0 + (y - y0) / (y1 - y0) * plot.height
    else:
        py = plot.y1 - (y - y0) / (y1 - y0) * plot.height
    return px, py


def _draw_frame(page, plot, x0, x1, y0, y1, *, y_down=False):
    import fitz

    ink = (0.09, 0.11, 0.16)
    grid = (0.90, 0.91, 0.93)
    for tick in _ticks(x0, x1):
        x, _y = _map(plot, x0, x1, y0, y1, tick, y0, y_down=y_down)
        page.draw_line(fitz.Point(x, plot.y0), fitz.Point(x, plot.y1), color=grid, width=0.4)
        page.insert_text((x - 8, plot.y1 + 11), _num(tick), fontsize=7, fontname="FR", color=ink)
    for tick in _ticks(y0, y1):
        _x, y = _map(plot, x0, x1, y0, y1, x0, tick, y_down=y_down)
        page.draw_line(fitz.Point(plot.x0, y), fitz.Point(plot.x1, y), color=grid, width=0.4)
        page.insert_text((plot.x0 - 28, y + 2), _num(tick), fontsize=7, fontname="FR", color=ink)
    page.draw_line(fitz.Point(plot.x0, plot.y0), fitz.Point(plot.x0, plot.y1), color=ink, width=0.7)
    page.draw_line(fitz.Point(plot.x0, plot.y1), fitz.Point(plot.x1, plot.y1), color=ink, width=0.7)


def draw_h3(page, rect, series, *, qpf, is_value, ia, ir) -> None:
    import fitz

    blue = (0 / 255, 49 / 255, 112 / 255)
    ink = (0.09, 0.11, 0.16)
    amber = (0.71, 0.33, 0.04)
    page.insert_text((rect.x0, rect.y0 + 11), "Transmission du gel — figure H.3", fontsize=10, fontname="FB", color=blue)
    page.insert_text((rect.x1 - 118, rect.y0 + 11), "√IS(t)  (°C.j)½", fontsize=8, fontname="FR", color=ink)
    plot = fitz.Rect(rect.x0 + 36, rect.y0 + 36, rect.x1 - 8, rect.y1 - 42)
    points = transmission_points(series)
    sqrt_is = math.sqrt(float(is_value)) if is_value not in (None, "") and float(is_value) >= 0 else None
    threshold = reference_sqrt(ir)
    extra_x = [float(qpf)] if qpf is not None else []
    extra_y = [value for value in (sqrt_is, threshold) if value is not None]
    x0, x1, y0, y1 = _bounds(points, extra_x, extra_y)
    _draw_frame(page, plot, x0, x1, y0, y1)
    if len(points) >= 2:
        stroke_open(page, [_map(plot, x0, x1, y0, y1, x, y) for x, y in points], blue, 1.4)
    if qpf is not None and sqrt_is is not None:
        x, y = _map(plot, x0, x1, y0, y1, float(qpf), sqrt_is)
        _xb, yb = _map(plot, x0, x1, y0, y1, float(qpf), y0)
        page.draw_line(fitz.Point(x, yb), fitz.Point(x, y), color=amber, width=0.8, dashes="[3 2] 0")
        page.draw_line(fitz.Point(plot.x0, y), fitz.Point(x, y), color=amber, width=0.8, dashes="[3 2] 0")
        page.draw_circle(fitz.Point(x, y), 2.2, color=amber, fill=amber)
        page.insert_text((max(plot.x0 + 4, x - 58), plot.y1 - 12), f"QPF = {_num(qpf)}", fontsize=7, fontname="FR", color=amber)
    if threshold is not None:
        _x, y = _map(plot, x0, x1, y0, y1, x0, threshold)
        page.draw_line(fitz.Point(plot.x0, y), fitz.Point(plot.x1, y), color=(0.62, 0.07, 0.22), width=0.7, dashes="[1 2] 0")
    legend = [(blue, "Courbe numérique"), (amber, "QPF admissible et √IS")]
    if threshold is not None:
        legend.append(((0.62, 0.07, 0.22), f"Seuil IR  {_num(threshold)}"))
    cursor = rect.x0
    for color, label in legend:
        page.draw_line(fitz.Point(cursor, rect.y0 + 22), fitz.Point(cursor + 16, rect.y0 + 22), color=color, width=1.2)
        page.insert_text((cursor + 20, rect.y0 + 25), label, fontsize=7, fontname="FR", color=ink)
        cursor += 20 + 7 * len(label) * 0.55
    page.insert_text((plot.x0, rect.y1 - 22), "QPF(t) = √It(t)   (°C.j)½", fontsize=8, fontname="FR", color=ink)
    caption = []
    if is_value is not None:
        caption.append(f"IS = {_num(is_value)} °C.j")
    if sqrt_is is not None:
        caption.append(f"√IS = {_num(sqrt_is)}")
    if ia is not None:
        caption.append(f"IA = {_num(ia)} °C.j")
    if ir is not None:
        caption.append(f"IR = {_num(ir)} °C.j")
    if ia is not None and ir is not None:
        caption.append(f"IA − IR = {_num(float(ia) - float(ir))} °C.j")
    page.insert_text((plot.x0, rect.y1 - 8), "    ".join(caption), fontsize=8, fontname="FB", color=ink)


def draw_structure(page, rect, layers: list[dict[str, Any]]) -> None:
    import fitz

    blue = (0 / 255, 49 / 255, 112 / 255)
    ink = (0.09, 0.11, 0.16)
    rows = _layer_rows(layers)
    page.insert_text((rect.x0, rect.y0 + 11), "Coupe de la structure", fontsize=10, fontname="FB", color=blue)
    if not rows:
        return
    total = sum(item[1] for item in rows)
    plot = fitz.Rect(rect.x0 + 70, rect.y0 + 20, rect.x0 + 130, rect.y1 - 28)
    cursor = plot.y0
    pavement = sum(item[1] for item in rows if item[2] != "forme")
    fills = {
        "bitume": (0.16, 0.20, 0.28),
        "gnt": (0.77, 0.63, 0.35),
        "reservoir": (0.50, 0.66, 0.74),
        "chaussee": (0.29, 0.33, 0.39),
        "forme": (0.84, 0.77, 0.63),
    }
    pending: list[tuple[float, str]] = []
    for name, thickness, kind in rows:
        height = plot.height * thickness / total
        page.draw_rect(fitz.Rect(plot.x0, cursor, plot.x1, cursor + height), color=ink, fill=fills[kind], width=0.6)
        pending.append((cursor + height / 2 + 3, f"{name}  —  {thickness * 100:.1f} cm"))
        cursor += height
    last_label = plot.y0
    for preferred, label in pending:
        label_y = preferred if preferred >= last_label + 11 else last_label + 11
        page.insert_text((plot.x1 + 8, label_y), label, fontsize=8, fontname="FR", color=ink)
        last_label = label_y
    pf = plot.y0 + plot.height * pavement / total
    rose = (0.62, 0.07, 0.22)
    if plot.y1 - pf > 2:
        page.draw_line(fitz.Point(plot.x0 - 16, pf), fitz.Point(plot.x1, pf), color=blue, width=0.9)
        page.insert_text((rect.x0, pf + 3), "Plateforme", fontsize=8, fontname="FB", color=blue)
    page.draw_line(fitz.Point(plot.x0 - 16, plot.y1), fitz.Point(plot.x1, plot.y1), color=rose, width=0.9)
    page.insert_text((rect.x0, plot.y1 + 3), "Arase", fontsize=8, fontname="FB", color=rose)
    page.insert_text(
        (rect.x0, rect.y1 - 8),
        f"Épaisseur totale {total * 100:.1f} cm. Colonne thermique : chaussée puis Sol A. La couche de forme n'entre que dans Qng.",
        fontsize=7.5, fontname="FR", color=ink,
    )


def draw_time_chart(page, rect, title, traces, *, xlabel, ylabel, hlines=None, y_down=False, note="") -> None:
    import fitz

    blue = (0 / 255, 49 / 255, 112 / 255)
    ink = (0.09, 0.11, 0.16)
    palette = ((0.0, 0.19, 0.44), (0.71, 0.33, 0.04), (0.06, 0.46, 0.43))
    page.insert_text((rect.x0, rect.y0 + 11), title, fontsize=10, fontname="FB", color=blue)
    plot = fitz.Rect(rect.x0 + 36, rect.y0 + 18, rect.x1 - 8, rect.y1 - 36)
    groups = [trace["points"] for trace in traces if trace.get("points")]
    xs = [x for group in groups for x, _y in group]
    ys = [y for group in groups for _x, y in group]
    ys.extend(value for value, _label in (hlines or []))
    if not xs or not ys:
        return
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 <= x0:
        x1 = x0 + 1
    if y1 <= y0:
        y1 = y0 + 1
    pad = (y1 - y0) * 0.06
    if y_down:
        y0 = 0.0
        y1 += pad
    else:
        y0 -= pad
        y1 += pad
    _draw_frame(page, plot, x0, x1, y0, y1, y_down=y_down)
    for value, label in hlines or []:
        _x, y = _map(plot, x0, x1, y0, y1, x0, value, y_down=y_down)
        page.draw_line(fitz.Point(plot.x0, y), fitz.Point(plot.x1, y), color=(0.39, 0.45, 0.55), width=0.7, dashes="[2 2] 0")
        page.insert_text((plot.x1 - 72, y - 3), label, fontsize=7, fontname="FR", color=ink)
    for index, trace in enumerate(traces):
        pts = trace.get("points") or []
        if len(pts) < 2:
            continue
        color = palette[index % len(palette)]
        stroke_open(page, [_map(plot, x0, x1, y0, y1, x, y, y_down=y_down) for x, y in pts], color, 1.3)
        page.insert_text((plot.x0 + index * 140, rect.y1 - 8), trace.get("label") or "", fontsize=8, fontname="FB", color=color)
    page.insert_text((plot.x0, rect.y1 - 20), xlabel, fontsize=8, fontname="FR", color=ink)
    page.insert_text((rect.x0 + 130, rect.y0 + 11), ylabel, fontsize=8, fontname="FR", color=ink)
    if note:
        page.insert_text((plot.x0 + 180, rect.y1 - 8), note, fontsize=7, fontname="FR", color=(0.38, 0.43, 0.50))
