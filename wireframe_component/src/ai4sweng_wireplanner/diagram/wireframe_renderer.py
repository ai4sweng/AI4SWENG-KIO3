"""
wireframe_renderer.py
─────────────────────
SVG renderer: converts a WireframeSpec into a drawsvg SVG string.

Key design decisions (v3):
  * auto_layout() uses Kahn's topological sort on PRIMARY, non-self-loop flows
    only. Back-navigation flows (dashed) and self-loops are excluded from
    column assignment so they cannot push ancestor screens rightward.
  * _card_height() computes card height dynamically from component/widget count.
  * Three arrow renderers: _draw_forward_arrow (left→right Bezier),
    _draw_back_arrow (dips below cards), _draw_self_loop (arc at card corner).
  * Canvas auto-expands to fit all cards + back-arrow dips.
  * drawsvg is imported at module level.
"""
from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING

import drawsvg as dw

if TYPE_CHECKING:
    from ..models.wireframe_metamodel import WireframeSpec

# ─── Layout constants ─────────────────────────────────────────────────────────
TITLE_H       = 28    # coloured title bar height
DESC_H        = 18    # description subtitle height
ROUTE_H       = 14    # route label height
COMP_H        = 18    # component row height
WIDGET_H      = 14    # widget row height (indented)
PADDING_BOT   = 10    # bottom padding inside card
CMP_GAP       = 2     # vertical gap between rows
WIDGET_INDENT = 14    # extra x-indent for widget rows
CMP_PAD       = 5     # horizontal padding inside card

SCREEN_W      = 200   # card width
H_GAP         = 80    # horizontal gap between columns
V_GAP         = 60    # vertical gap between cards in same column
MARGIN_X      = 40    # left canvas margin
MARGIN_Y      = 50    # top canvas margin (leaves room for title)

FONT          = "monospace"


# ─── Card height helper ────────────────────────────────────────────────────────

def _card_height(screen) -> int:
    """Compute card pixel height based on component/widget count."""
    h = TITLE_H + DESC_H + ROUTE_H
    for comp in screen.components:
        h += COMP_H + CMP_GAP
        h += len(comp.widgets) * (WIDGET_H + CMP_GAP)
    h += PADDING_BOT
    return max(h, 80)


# ─── auto_layout ─────────────────────────────────────────────────────────────

def auto_layout(spec: "WireframeSpec") -> dict[str, tuple[int, int]]:
    """
    Assign pixel (x, y) positions to each screen using Kahn's topological sort.

    Only PRIMARY, non-self-loop flows are used to build the layout DAG.
    Back-navigation flows (is_primary=False) and self-loops are deliberately
    excluded so they cannot pollute column assignments.

    Algorithm
    ---------
    1. Filter flows: primary=True and from_screen != to_screen.
    2. Build adjacency list + in-degree from filtered flows.
    3. Kahn's BFS: process one column layer per iteration.
    4. Screens unreachable (cycles or disconnected) go in an extra column.
    5. Within each column, preserve original screen order, stack with V_GAP.
    6. Convert (col, row) → pixel (x, y).
    """
    if not spec.screens:
        return {}

    screen_ids = [s.id for s in spec.screens]
    screen_map = {s.id: s for s in spec.screens}

    # ── 1. Layout flows: primary only, no self-loops ──────────────────────────
    layout_flows = [
        f for f in spec.flows
        if f.is_primary
        and f.from_screen != f.to_screen
        and f.from_screen in screen_map
        and f.to_screen in screen_map
    ]

    # ── 2. Build adjacency + in-degree ────────────────────────────────────────
    graph: dict[str, list[str]] = {sid: [] for sid in screen_ids}
    in_deg: dict[str, int]      = {sid: 0   for sid in screen_ids}
    for flow in layout_flows:
        if flow.to_screen not in graph[flow.from_screen]:
            graph[flow.from_screen].append(flow.to_screen)
            in_deg[flow.to_screen] += 1

    # ── 3. Kahn's BFS: process one layer per iteration ────────────────────────
    col: dict[str, int] = {}
    queue: deque[str] = deque(sid for sid in screen_ids if in_deg[sid] == 0)
    if not queue:
        queue.append(screen_ids[0])   # fully cyclic edge case

    current_col = 0
    while queue:
        next_q: deque[str] = deque()
        for _ in range(len(queue)):
            sid = queue.popleft()
            if sid in col:
                continue
            col[sid] = current_col
            for neighbour in graph[sid]:
                in_deg[neighbour] -= 1
                if in_deg[neighbour] == 0:
                    next_q.append(neighbour)
        current_col += 1
        queue = next_q

    # ── 4. Unreachable screens ────────────────────────────────────────────────
    max_col = max(col.values(), default=0)
    for sid in screen_ids:
        if sid not in col:
            max_col += 1
            col[sid] = max_col

    # ── 5. Group by column, preserving original order ─────────────────────────
    order = {sid: i for i, sid in enumerate(screen_ids)}
    col_rows: dict[int, list[str]] = {}
    for sid, c in col.items():
        col_rows.setdefault(c, []).append(sid)
    for c in col_rows:
        col_rows[c].sort(key=lambda sid: order[sid])

    # ── 6. Convert to pixel positions ─────────────────────────────────────────
    positions: dict[str, tuple[int, int]] = {}
    for c, sids in col_rows.items():
        x = MARGIN_X + c * (SCREEN_W + H_GAP)
        y = MARGIN_Y
        for sid in sids:
            positions[sid] = (x, y)
            y += _card_height(screen_map[sid]) + V_GAP

    return positions


# ─── Card rendering ────────────────────────────────────────────────────────────

def _draw_card(d, screen, x: int, y: int, flow_map: dict) -> None:
    """Draw one screen card at position (x, y)."""
    h = _card_height(screen)
    color = screen.color

    # ── Shadow ────────────────────────────────────────────────────────────────
    d.append(dw.Rectangle(x + 3, y + 3, SCREEN_W, h,
                           fill="#00000018", rx=6))

    # ── Card body ─────────────────────────────────────────────────────────────
    d.append(dw.Rectangle(x, y, SCREEN_W, h,
                           fill="white", stroke="#e2e8f0", stroke_width=1, rx=6))

    # ── Title bar ─────────────────────────────────────────────────────────────
    d.append(dw.Rectangle(x, y, SCREEN_W, TITLE_H, fill=color, rx=6))
    # flatten bottom corners of title bar
    d.append(dw.Rectangle(x, y + TITLE_H - 6, SCREEN_W, 6, fill=color))
    d.append(dw.Text(
        screen.name.upper(), 9,
        x + SCREEN_W / 2, y + TITLE_H / 2 + 4,
        fill="white", font_family=FONT, font_weight="bold", text_anchor="middle",
    ))

    cursor = y + TITLE_H

    # ── Description ───────────────────────────────────────────────────────────
    desc = screen.description[:45] + "…" if len(screen.description) > 45 else screen.description
    d.append(dw.Text(
        desc, 7,
        x + SCREEN_W / 2, cursor + DESC_H / 2 + 3,
        fill="#64748b", font_family=FONT, text_anchor="middle",
    ))
    cursor += DESC_H

    # ── Route label ───────────────────────────────────────────────────────────
    d.append(dw.Rectangle(x, cursor, SCREEN_W, 1, fill="#e2e8f0"))
    d.append(dw.Text(
        screen.route, 7,
        x + 6, cursor + ROUTE_H / 2 + 3,
        fill="#94a3b8", font_family=FONT,
    ))
    cursor += ROUTE_H
    d.append(dw.Rectangle(x, cursor, SCREEN_W, 1, fill="#e2e8f0"))

    # ── Components and widgets ────────────────────────────────────────────────
    for comp in screen.components:
        cursor += CMP_GAP
        has_flow = bool(comp.flow_ref and comp.flow_ref in flow_map)
        prefix   = "→ " if has_flow else "□ "
        label    = (comp.label[:24] + "…") if len(comp.label) > 24 else comp.label
        d.append(dw.Rectangle(x + CMP_PAD, cursor, SCREEN_W - CMP_PAD * 2, COMP_H,
                               fill="#e0e7ff", stroke="#a5b4fc", stroke_width=1, rx=3))
        d.append(dw.Text(
            f"{prefix}{label}", 8,
            x + CMP_PAD + 4, cursor + COMP_H / 2 + 3,
            fill="#1e293b", font_family=FONT, font_weight="bold",
        ))
        cursor += COMP_H

        for widget in comp.widgets:
            cursor += CMP_GAP
            has_wflow = bool(widget.flow_ref and widget.flow_ref in flow_map)
            wprefix   = "→ " if has_wflow else "· "
            wlabel    = (widget.label[:20] + "…") if len(widget.label) > 20 else widget.label
            wx = x + CMP_PAD + WIDGET_INDENT
            ww = SCREEN_W - CMP_PAD * 2 - WIDGET_INDENT
            d.append(dw.Rectangle(wx, cursor, ww, WIDGET_H,
                                   fill="#f0fdf4", stroke="#86efac", stroke_width=1, rx=3))
            d.append(dw.Text(
                f"{wprefix}{wlabel}", 7,
                wx + 4, cursor + WIDGET_H / 2 + 2,
                fill="#475569", font_family=FONT,
            ))
            cursor += WIDGET_H


# ─── Arrow rendering ──────────────────────────────────────────────────────────

def _arrow_marker(d, flow_id: str, color: str) -> str:
    """Register and return a filled arrowhead marker for a flow."""
    mid = f"arr_{flow_id}"
    marker = dw.Marker(-0.1, -3.5, 0.9, 3.5, id=mid, orient="auto")
    marker.append(dw.Lines(0, -3, 0, 3, 9, 0, fill=color, close=True))
    d.append(marker)
    return f"url(#{mid})"


def _label_pill(d, label: str, cx: float, cy: float, color: str) -> None:
    """Draw a small pill label centred at (cx, cy)."""
    lw = max(len(label) * 5, 36)
    d.append(dw.Rectangle(cx - lw / 2, cy - 7, lw, 12,
                           rx=4, fill="white", stroke="#e2e8f0", stroke_width=1))
    d.append(dw.Text(label, 7, cx, cy + 4,
                     fill=color, font_family=FONT, text_anchor="middle"))


def _draw_self_loop(d, flow, pos: tuple[int, int], screen) -> None:
    """Draw a small circular arc at the top-right corner of the card."""
    x, y = pos
    color = "#6366f1" if flow.is_primary else "#94a3b8"
    marker = _arrow_marker(d, flow.id, color)

    # Arc anchored to top-right corner
    ax, ay = x + SCREEN_W - 8, y + TITLE_H // 2
    r = 14
    path = dw.Path(stroke=color, stroke_width=1.5, fill="none",
                   stroke_dasharray="" if flow.is_primary else "5,3",
                   marker_end=marker)
    # Draw ~330° arc (almost full circle), starting and ending near the same point
    path.M(ax, ay - r)
    path.A(r, r, 0, True, True, ax + 1, ay - r + 1)
    d.append(path)

    label = flow.trigger_label or flow.trigger.value.replace("_", " ")
    _label_pill(d, label, ax + r + len(label) * 2.5 + 4, ay, color)


def _draw_forward_arrow(d, flow, positions: dict, screen_map: dict) -> None:
    """Draw a left-to-right (or top-to-bottom) Bezier arrow."""
    fx, fy = positions[flow.from_screen]
    tx, ty = positions[flow.to_screen]
    fh = _card_height(screen_map[flow.from_screen])
    th = _card_height(screen_map[flow.to_screen])

    same_col = abs(fx - tx) < 10
    color  = "#6366f1" if flow.is_primary else "#94a3b8"
    stroke_w = 2 if flow.is_primary else 1.5
    dash   = "" if flow.is_primary else "6,4"
    marker = _arrow_marker(d, flow.id, color)

    if same_col:
        x1, y1 = fx + SCREEN_W / 2, fy + fh
        x2, y2 = tx + SCREEN_W / 2, ty
        cx1, cy1 = x1 + 30, y1 + abs(y2 - y1) * 0.4
        cx2, cy2 = x2 + 30, y2 - abs(y2 - y1) * 0.4
    else:
        x1, y1 = fx + SCREEN_W, fy + fh / 2
        x2, y2 = tx, ty + th / 2
        dx = abs(x2 - x1)
        cx1, cy1 = x1 + dx * 0.5, y1
        cx2, cy2 = x2 - dx * 0.5, y2

    path = dw.Path(stroke=color, stroke_width=stroke_w, fill="none",
                   stroke_dasharray=dash, marker_end=marker)
    path.M(x1, y1)
    path.C(cx1, cy1, cx2, cy2, x2, y2)
    d.append(path)

    label = flow.trigger_label or flow.trigger.value.replace("_", " ")
    _label_pill(d, label, (x1 + x2) / 2, (y1 + y2) / 2 - 8, color)


def _draw_back_arrow(d, flow, positions: dict, screen_map: dict) -> None:
    """
    Draw a back-navigation arrow routed BELOW the cards.

    Starts at the bottom-centre of the from-card, dips below both cards,
    and ends at the bottom-centre of the to-card.  This keeps back-flows
    visually separate from the primary left-to-right flow.
    """
    fx, fy = positions[flow.from_screen]
    tx, ty = positions[flow.to_screen]
    fh = _card_height(screen_map[flow.from_screen])
    th = _card_height(screen_map[flow.to_screen])

    x1, y1 = fx + SCREEN_W / 2, fy + fh
    x2, y2 = tx + SCREEN_W / 2, ty + th

    color    = "#6366f1" if flow.is_primary else "#94a3b8"
    stroke_w = 2         if flow.is_primary else 1.5
    dash     = ""        if flow.is_primary else "6,4"
    marker   = _arrow_marker(d, flow.id, color)

    dip_y = max(y1, y2) + 40   # dip 40px below the taller card

    path = dw.Path(stroke=color, stroke_width=stroke_w, fill="none",
                   stroke_dasharray=dash, marker_end=marker)
    path.M(x1, y1)
    path.C(x1, dip_y, x2, dip_y, x2, y2)
    d.append(path)

    label = flow.trigger_label or flow.trigger.value.replace("_", " ")
    _label_pill(d, label, (x1 + x2) / 2, dip_y + 8, color)


def _draw_arrows(
    d,
    spec: "WireframeSpec",
    positions: dict[str, tuple[int, int]],
    screen_map: dict,
) -> None:
    """Dispatch each NavigationFlow to the correct arrow renderer."""
    for flow in spec.flows:
        if flow.from_screen not in positions or flow.to_screen not in positions:
            continue

        # Self-loop
        if flow.from_screen == flow.to_screen:
            _draw_self_loop(d, flow, positions[flow.from_screen],
                            screen_map[flow.from_screen])
            continue

        from_x = positions[flow.from_screen][0]
        to_x   = positions[flow.to_screen][0]

        # Back-flow: destination is same or earlier column
        if to_x <= from_x:
            _draw_back_arrow(d, flow, positions, screen_map)
        else:
            _draw_forward_arrow(d, flow, positions, screen_map)


# ─── Public API ───────────────────────────────────────────────────────────────

def render_wireframe_svg(spec: "WireframeSpec") -> str:
    """
    Render a WireframeSpec to an SVG string.

    Pipeline
    --------
    1. auto_layout()  — compute (x, y) per screen via BFS layering.
    2. Expand canvas to fit all cards + margins.
    3. Draw dot-grid background.
    4. Draw diagram title.
    5. Draw arrows (behind cards).
    6. Draw screen cards.

    Returns
    -------
    str
        SVG markup as a UTF-8 string. Caller handles file I/O.
    """
    positions  = auto_layout(spec)
    screen_map = {s.id: s for s in spec.screens}
    flow_map   = {f.id: f for f in spec.flows}

    if not positions:
        return '<svg xmlns="http://www.w3.org/2000/svg"/>'

    # ── Canvas size: expand to fit all cards + back-arrow dips ────────────────
    max_x = max(x + SCREEN_W + MARGIN_X for x, _ in positions.values())
    max_y = max(
        y + _card_height(screen_map[sid]) + MARGIN_X
        for sid, (x, y) in positions.items()
    )
    # Extra vertical space for back-arrows that dip below cards
    max_y += 80
    canvas_w = max(spec.canvas.width,  max_x)
    canvas_h = max(spec.canvas.height, max_y)

    d = dw.Drawing(canvas_w, canvas_h, origin=(0, 0))

    # ── Background ────────────────────────────────────────────────────────────
    d.append(dw.Rectangle(0, 0, canvas_w, canvas_h, fill="#f8fafc"))
    for row in range(0, canvas_h, 20):
        for col in range(0, canvas_w, 20):
            d.append(dw.Circle(cx=col, cy=row, r=1, fill="#e2e8f0"))

    # ── Diagram title ─────────────────────────────────────────────────────────
    d.append(dw.Text(
        spec.app_name, 16, canvas_w / 2, 28,
        fill="#1e293b", font_family=FONT, font_weight="bold", text_anchor="middle",
    ))

    # ── Arrows (drawn first — behind cards) ───────────────────────────────────
    _draw_arrows(d, spec, positions, screen_map)

    # ── Screen cards ─────────────────────────────────────────────────────────
    for screen in spec.screens:
        if screen.id not in positions:
            continue
        x, y = positions[screen.id]
        _draw_card(d, screen, x, y, flow_map)

    return d.as_svg()
