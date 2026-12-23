"""Diagram: boxes and arrows for automata, graphs, flowcharts, trees, timelines and cycles.

Nodes are placed by hand (at=) or laid out by themselves; edges route around nodes and labels keep clear of each other.
How the layout and the routing work is described in references/architecture.md.
"""

import math

from examprep.core.errors import UserError
from examprep.drawing import typeset as ts
from examprep.drawing.colours import col, hexstr, readable
from examprep.drawing.elements import El

DIAGRAM_TEXT = 0.72  # a diagram's text size as a share of the deck's body size


class Diagram(El):
    """Boxes and arrows: flowcharts, trees, graphs, timelines, cycles, state diagrams.
    nodes  {id: dict(at=(x, y), text='...', shape='box'|'round'|'circle'|'diamond'|'ellipse'|'none', w=, h=,
           fill='#hex', bold=False,
                     double=False, start=None)}
           at = centre, from 0 to 1 across and down the diagram's area; text='' stays blank, as in the source.
           Give at= for every node, or for none: then the nodes are laid out by themselves (_auto), in columns by their
           distance from the start node along the edges, left to right; a long chain continues in a second band, right
           to left. double=True draws a second outline inside (an accepting state); start='left'|'top'|'right'|'bottom'
           draws an entry arrow from that side (a start state)
    edges  [(a, b)] or [(a, b, label)] or dict(a=, b=, label=, dashed=False, color=, bend=0, side='top', arrow=True)
           arrow=False draws a plain line (an undirected graph); a label may have several lines (\n).
           Edges between the same two nodes in the same direction and style are drawn once, their labels joined ('0,
           1'). a == b draws a self-loop on the node's side (default top; in a laid-out diagram, the side away from its
           neighbours); bend curves the edge (points, + to the left of the direction a -> b). Without bend, an edge
           whose reverse edge also exists bends by itself, so the two stay apart, and an edge that would cross another
           node curves around it.
    h      height in logical points; it must contain every node and loop (a laid-out diagram takes the height it needs,
           at least h).
    size   text size; None follows the deck's body size (DIAGRAM_TEXT of it, at least 12).  title  caption above.
    Edge labels are drawn in the deck's accent colour, so they stand apart from the lines."""

    SHAPES = ('box', 'round', 'circle', 'diamond', 'ellipse', 'none')
    SLACK = 4  # points a box may pass the area's edge or touch another box
    LOOP = 22  # how far a self-loop reaches out of its node
    SIDES = {'top': (0, 1), 'bottom': (0, -1), 'left': (-1, 0), 'right': (1, 0)}
    COLUMN = 80  # least width of a column of a laid-out diagram
    COLUMN_MAX = (
        150  # most width of a column: a short chain stays compact and centred instead of spreading over the slide
    )
    ROW = 78  # height of a row of a laid-out diagram
    STYLE = ('dashed', 'color', 'bend', 'side', 'arrow')

    def __init__(self, nodes, edges=(), h=None, size=None, title=None):
        """See the class for the arguments. Raises a UserError for an unknown shape, side or node, or a size that is not
        positive."""
        self._check_nodes(nodes)
        for name, value, what in (('h', h, 'a height'), ('size', size, 'a text size')):
            if value is not None and not (isinstance(value, (int, float)) and value > 0):
                raise UserError(f'Diagram: {name} must be {what} in points, got {value!r}')
        self.nodes, self.size, self.size_given, self.title = nodes, size or 12, size, title
        self.auto = not any('at' in nd for nd in nodes.values())
        self.h = h if h is not None else (0 if self.auto else 200)
        self.edges = self._merged([self._edge(e) for e in edges])
        self._cache = {}

    @classmethod
    def _check_nodes(cls, nodes):
        """Raise a UserError unless nodes is a valid {id: dict(...)}, with at= on every node or on none."""
        if not (isinstance(nodes, dict) and nodes and all(isinstance(nd, dict) for nd in nodes.values())):
            raise UserError('Diagram: nodes must be a non-empty {id: dict(at=(x, y), text=...)}')
        placed = [n for n, nd in nodes.items() if 'at' in nd]
        if placed and len(placed) != len(nodes):
            raise UserError(
                'Diagram: give at=(x, y) for every node or for none (then they are laid out by themselves); '
                f'missing for {[n for n in nodes if n not in placed][:5]}'
            )
        for n, nd in nodes.items():
            at = nd.get('at')
            if placed and not (
                isinstance(at, (list, tuple))
                and len(at) == 2
                and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in at)
            ):
                raise UserError(f'Diagram: node {n!r} needs at=(x, y) with x and y from 0 to 1, got {at!r}')
            if nd.get('shape', 'box') not in cls.SHAPES:
                raise UserError(f'Diagram: node {n!r}: shape must be one of {cls.SHAPES}, got {nd.get("shape")!r}')
            if nd.get('start') is not None and nd['start'] not in cls.SIDES:
                raise UserError(f'Diagram: node {n!r}: start must be one of {tuple(cls.SIDES)}, got {nd["start"]!r}')

    def _edge(self, e):
        """An edge as given, (a, b), (a, b, label) or dict(a=, b=, ...), as a checked dict."""
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            e = dict(a=e[0], b=e[1], label=e[2] if len(e) > 2 else '')
        elif not isinstance(e, dict):
            e = None
        if e is None or e.get('a') not in self.nodes or e.get('b') not in self.nodes:
            raise UserError(
                f'Diagram: an edge must join two declared nodes ({", ".join(map(repr, self.nodes))}), got {e!r}'
            )
        if e.get('side') is not None and e['side'] not in self.SIDES:
            raise UserError(
                f'Diagram: edge {e["a"]!r} -> {e["b"]!r}: side must be one of {tuple(self.SIDES)}, got {e["side"]!r}'
            )
        return dict(e)

    def _merged(self, edges):
        """One edge per pair of nodes, direction and style (STYLE), its labels joined: symbols in a row ('0, 1, 2'),
        longer labels stacked."""
        groups = {}
        for e in edges:
            groups.setdefault((e['a'], e['b']) + tuple(str(e.get(k)) for k in self.STYLE), []).append(e)
        for same in groups.values():
            if len(same) > 1:
                labels = [str(e['label']) for e in same if e.get('label')]
                short = all(len(x) <= 3 and '\n' not in x for x in labels)
                same[0]['label'] = (', ' if short else '\n').join(labels)
        return [same[0] for same in groups.values()]

    # ---- layout

    def _levels(self):
        """Columns of the automatic layout: breadth-first distance from the start nodes (those with start=, else those
        nothing points to, else the first), each column ordered by where the nodes pointing into it sit."""
        out = {n: [] for n in self.nodes}
        into = {n: [] for n in self.nodes}
        for e in self.edges:
            if e['a'] != e['b']:
                out[e['a']].append(e['b'])
                into[e['b']].append(e['a'])
        roots = (
            [n for n, nd in self.nodes.items() if nd.get('start')]
            or [n for n in self.nodes if not into[n]]
            or [next(iter(self.nodes))]
        )
        level, queue = {}, list(roots)
        for r in roots:
            level[r] = 0
        while True:
            while queue:
                n = queue.pop(0)
                for m in out[n]:
                    if m not in level:
                        level[m] = level[n] + 1
                        queue.append(m)
            rest = [n for n in self.nodes if n not in level]
            if not rest:
                break
            level[rest[0]] = max(level.values()) + 1  # an unconnected part starts a new column
            queue = [rest[0]]
        cols = [[] for _ in range(max(level.values()) + 1)]
        for n in self.nodes:
            cols[level[n]].append(n)
        for i in range(1, len(cols)):  # barycentre ordering, one sweep
            pos = {n: j for j, n in enumerate(cols[i - 1])}

            def centre(n, pos=pos):
                src = [pos[m] for m in into[n] if m in pos]
                return sum(src) / len(src) if src else len(pos)

            cols[i].sort(key=centre)
        return cols

    def _auto(self, w):
        """{node: (x, y)} as fractions, the height and {node: default loop side} of the automatic layout for width w.
        Two passes: the columns and rows give each loop its side; then each row is as tall as the loops and labels above
        and below its nodes need, so a loop's label takes room only on the side it is drawn."""
        cols = self._levels()
        side = self.LOOP + self.size + 6  # room for a loop or an entry arrow at either end of a row
        per_band = max(1, min(len(cols), int((w - 2 * side) // self.COLUMN)))
        bands = [cols[i : i + per_band] for i in range(0, len(cols), per_band)]
        place = {}  # node -> (x in points, band, slot within the column, slots)
        for b, band in enumerate(bands):
            xs = self._column_xs(band, w, side, per_band)
            slots = max(len(c) for c in band)
            for j, column in enumerate(band):
                x = xs[j] if b % 2 == 0 else w - xs[j]  # the next band runs back, so the chain stays short
                for i, n in enumerate(column):
                    place[n] = (x, b, i + (slots - len(column)) / 2, slots)
        rough = {
            n: (x / w, (sum(max(len(c) for c in bands[q]) for q in range(b)) + i + 0.5) * self.ROW)
            for n, (x, b, i, _) in place.items()
        }
        total = sum(max(len(c) for c in band) for band in bands) * self.ROW
        sides = self._loop_sides({n: (x, y / total) for n, (x, y) in rough.items()}, w, total)
        lead, radius = self.size + 1, max(12, self.size * 0.95)

        def reach(n, sd):  # how far a node's loop and its label stand out on side sd
            lines = [
                len(self._lines(e))
                for e in self.edges
                if e['a'] == e['b'] == n and (e.get('side') or sides.get(n, 'top')) == sd
            ]
            return radius + (self.LOOP + max(lines) * lead + 4 if lines else 8)

        above, below = {n: reach(n, 'top') for n in self.nodes}, {n: reach(n, 'bottom') for n in self.nodes}
        at, y = {}, 0.0
        for b, band in enumerate(bands):
            slots = max(len(c) for c in band)
            mine = [n for n in place if place[n][1] == b]
            centres = []
            for r in range(slots):
                near = [n for n in mine if abs(place[n][2] - r) < 1]  # nodes in row r, or centred next to it
                up = max([above[n] for n in near] or [radius + 8])
                down = max([below[n] for n in near] or [radius + 8])
                if r == 0:  # room for edges that curve around the outer rows
                    up = max(up, self.ROW / 2)
                if r == slots - 1:
                    down = max(down, self.ROW / 2)
                gap = max(up + down + 6, self.ROW) - (up + down)  # rows at least ROW apart, for the edges between them
                centres.append(y + up + gap / 2)
                y = centres[-1] + down + gap / 2
            for n in mine:  # a short column sits between rows, centred
                t = place[n][2]
                lo = min(int(t), slots - 1)
                cy = centres[lo] + (t - lo) * (centres[min(lo + 1, slots - 1)] - centres[lo])
                at[n] = place[n][0], cy
            y += 12
        h = max(self.h, y - 12 + 6)
        return {n: (x / w, cy / h) for n, (x, cy) in at.items()}, h, sides

    def _column_xs(self, band, w, side, per_band):
        """The x of each column of a band, in points, centred. Columns sit an even pitch apart (at most COLUMN_MAX); a
        gap widens for the longest label on the edges crossing it and for a fan of many edges, as far as the width
        allows."""
        pitch = min((w - 2 * side) / per_band, self.COLUMN_MAX)
        index = {n: j for j, column in enumerate(band) for n in column}
        need = [pitch] * (len(band) - 1)
        for j in range(len(band) - 1):
            crossing = [e for e in self.edges if {index.get(e['a']), index.get(e['b'])} == {j, j + 1}]
            longest = max([len(t) for e in crossing for t in self._lines(e)] or [0])
            need[j] = max(pitch, longest * self.size * 0.55 + 2 * self.size + 34, 40 + 30 * len(crossing))
        total, room = sum(need), w - 2 * side - pitch  # half a pitch of air at either end
        if total > room and total:
            need = [g * room / total for g in need]
        xs = [0.0]
        for g in need:
            xs.append(xs[-1] + g)
        shift = (w - xs[-1]) / 2
        return [x + shift for x in xs]

    def _loop_sides(self, at, w, h):
        """{node: side} for the self-loops of a laid-out diagram: the side farthest, by angle, from the node's other
        edges (top, then bottom, right and left on a tie)."""
        out = {}
        for n in {e['a'] for e in self.edges if e['a'] == e['b']}:
            others = {
                e['b'] if e['a'] == n else e['a'] for e in self.edges if n in (e['a'], e['b']) and e['a'] != e['b']
            }
            angles = [math.atan2(-(at[m][1] - at[n][1]) * h, (at[m][0] - at[n][0]) * w) for m in others]
            if self.nodes[n].get('start'):  # the entry arrow takes its side too
                angles.append(math.atan2(*reversed(self.SIDES[self.nodes[n]['start']])))
            out[n] = max(
                ('top', 'bottom', 'right', 'left'),
                key=lambda sd, angles=angles: min(
                    [_angle_between(math.atan2(*reversed(self.SIDES[sd])), a) for a in angles] or [math.pi]
                ),
            )
        return out

    def _geometry(self, w):
        """(positions, height, default loop sides) for width w."""
        key = round(w, 1)
        if key not in self._cache:
            self._cache[key] = (
                self._auto(w) if self.auto else ({n: tuple(nd['at']) for n, nd in self.nodes.items()}, self.h, {})
            )
        return self._cache[key]

    def _side(self, e, sides):
        """The side a self-loop goes on: its own side=, else the one the layout chose, else the top."""
        return e.get('side') or sides.get(e['a'], 'top')

    def _text_size(self, s):
        """Follow the deck's body size unless size= was given (the layout depends on it, so a change clears the
        cache)."""
        size = self.size_given or max(12, round(s.size * DIAGRAM_TEXT))
        if size != self.size:
            self.size, self._cache = size, {}

    def height(self, s, w):
        """The drawing area and the caption."""
        self._text_size(s)
        return self._geometry(w)[1] + 6 + (self.size + 14 if self.title else 0)

    def _box(self, s, n, x, y, w, at, h):
        """(centre x, centre y, half width, half height, shape) of a node."""
        nd = self.nodes[n]
        lines = self._node_lines(n)
        cx, cy, shape = x + at[n][0] * w, y - at[n][1] * h, nd.get('shape', 'circle' if self.auto else 'box')
        bw = nd.get('w') or max(36, max(ts.width(t, s.font_for(), self.size) for t in lines) + 16)
        bh = nd.get('h') or max(24, len(lines) * self.size * 1.25 + 10)
        if shape == 'diamond':
            bw, bh = nd.get('w') or bw * 1.5, nd.get('h') or bh * 1.6
        if shape == 'circle':
            bw = bh = max(bw, bh)
        return cx, cy, bw / 2, bh / 2, shape

    def _fits(self, boxes, x, y, w, h, sides):
        """Every box inside the diagram's area and clear of the others; build.py --check reports this with the config
        line."""
        k = self.SLACK
        loops = {}
        for e in self.edges:
            if e['a'] == e['b']:
                loops.setdefault(e['a'], set()).add(self._side(e, sides))
        hint = (
            'give fewer states per row, shorten their text, or a wider area'
            if self.auto
            else 'move it inward, shorten its text (a line break is \\n), or raise h'
        )
        for n, (cx, cy, hw, hh, _) in boxes.items():
            out = {
                sd: (self.LOOP + self.size if sd in loops.get(n, ()) else 0)
                for sd in ('top', 'bottom', 'left', 'right')
            }
            if (
                cx - hw - out['left'] < x - k
                or cx + hw + out['right'] > x + w + k
                or cy + hh + out['top'] > y + k
                or cy - hh - out['bottom'] < y - h - k
            ):
                raise UserError(f'Diagram: node {n!r} does not fit in the diagram ({w:.0f} x {h:.0f} pt): {hint}')
        ids = list(boxes)
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                (ax, ay, aw, ah, _), (bx, by, bw, bh, _) = boxes[a], boxes[b]
                if abs(ax - bx) < aw + bw - k and abs(ay - by) < ah + bh - k:
                    raise UserError(
                        f'Diagram: nodes {a!r} and {b!r} overlap: '
                        + (
                            'shorten their text, or give the diagram more width'
                            if self.auto
                            else 'move them apart, or shorten their text (a line break is \\n)'
                        )
                    )

    @staticmethod
    def _edge_point(box, toward):
        """Where the line from the box centre toward a point leaves the shape."""
        cx, cy, hw, hh, shape = box
        dx, dy = toward[0] - cx, toward[1] - cy
        if dx == dy == 0:
            return cx, cy
        if shape in ('circle', 'ellipse'):
            t = 1 / math.sqrt((dx / hw) ** 2 + (dy / hh) ** 2)
        elif shape == 'diamond':
            t = 1 / (abs(dx) / hw + abs(dy) / hh)
        else:
            t = min(hw / abs(dx) if dx else 1e9, hh / abs(dy) if dy else 1e9)
        return cx + dx * t, cy + dy * t

    def _curve(self, a, b, bend):
        """(start, control 1, control 2, end, label point) of the edge from box a to box b, curved by bend."""
        ax, ay, bx, by = a[0], a[1], b[0], b[1]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln  # the left normal of a -> b
        mid = ((ax + bx) / 2 + nx * bend * 2, (ay + by) / 2 + ny * bend * 2)
        p0, p3 = self._edge_point(a, mid if bend else b[:2]), self._edge_point(b, mid if bend else a[:2])
        c1 = (p0[0] + (mid[0] - p0[0]) * 0.66, p0[1] + (mid[1] - p0[1]) * 0.66)
        c2 = (p3[0] + (mid[0] - p3[0]) * 0.66, p3[1] + (mid[1] - p3[1]) * 0.66)
        off = math.copysign(min(abs(bend) * 0.5, 8), bend)  # a curved edge's label sits just outside its curve's middle
        lab = (
            (p0[0] + 3 * c1[0] + 3 * c2[0] + p3[0]) / 8 + nx * off,
            (p0[1] + 3 * c1[1] + 3 * c2[1] + p3[1]) / 8 + ny * off,
        )
        return p0, c1, c2, p3, lab

    @staticmethod
    def _cost(curve, boxes, skip, area):
        """(nodes passed through, how far the curve leaves the diagram's area) of an edge's curve, sampled along it."""
        x0, y0, x1, y1 = area
        hits, out = set(), 0.0
        for i in range(1, 20):
            px, py = _bezier(curve, i / 20)
            out = max(out, x0 - px, px - x1, y0 - py, py - y1)
            hits |= {
                n
                for n, (cx, cy, hw, hh, _) in boxes.items()
                if n not in skip and abs(px - cx) < hw + 3 and abs(py - cy) < hh + 3
            }
        return len(hits), out

    def _route(self, e, boxes, pairs, area):
        """The curve of an edge between two nodes: its own bend; else apart from its reverse edge; else straight, or
        curved just enough to pass around the nodes in its way. When every bend meets a node, the one passing through
        the fewest nodes and then staying closest to the diagram's area (x0, y0, x1, y1) is taken."""
        a, b = boxes[e['a']], boxes[e['b']]
        if e.get('bend') is not None:
            return self._curve(a, b, e['bend'])
        first = 16 if (e['b'], e['a']) in pairs else 0
        best = None
        for bend in (
            first,
            first + 18,
            -first - 18,
            first + 36,
            -first - 36,
            first + 60,
            -first - 60,
            first + 90,
            -first - 90,
        ):
            curve = self._curve(a, b, bend)
            hits, out = self._cost(curve, boxes, (e['a'], e['b']), area)
            if not hits and out <= 0:
                return curve
            score = (hits, max(out, 0))
            if best is None or score < best[0]:
                best = (score, curve)
        return best[1]

    # ---- drawing

    def _label_box(self, s, at, lines, grow='centre'):
        """(x0, y0, x1, y1, baseline of the first line) of an edge label at `at`. Several lines stack around it, or away
        from the node for a loop's label (grow = the loop's side: 'top' stacks upward, 'bottom' downward)."""
        size, lead = self.size - 1, self.size + 1
        mx, my = at
        extra = (len(lines) - 1) * lead
        top = {'top': my + extra, 'bottom': my}.get(grow, my + extra / 2)
        lw = max(ts.width(t, s.font_for(), size) for t in lines)
        y0 = top - extra - 4
        return mx - lw / 2 - 2, y0, mx + lw / 2 + 2, y0 + len(lines) * lead, top

    def _label(self, s, at, lines, ink, grow='centre'):
        """An edge label on the background colour at `at` (see _label_box)."""
        c, size, lead = s.c, self.size - 1, self.size + 1
        x0, y0, x1, y1, top = self._label_box(s, at, lines, grow)
        c.setFillColor(col(s.ground))
        c.rect(x0, y0, x1 - x0, y1 - y0, stroke=0, fill=1)
        ink = readable(ink, s.ground)
        for i, t in enumerate(lines):
            s.write(at[0], top - i * lead - 1, t, s.font_for(), size, ink, 'c')

    def _free_spot(self, s, lab, curve, lines, taken, area, lean=0.0):
        """Where an edge label goes: its usual point, else the first point further along the curve whose box lies inside
        the diagram's area (x0, y0, x1, y1) and overlaps no label or node already there (labels of edges that fan out of
        one node would otherwise sit on each other; a curve that bends out of the area would carry its label onto the
        text around it). lean > 0 moves the label towards the end of the edge, lean < 0 towards its start: away from a
        node many edges meet at. When no point is free, the usual point is moved into the area."""
        ax0, ay0, ax1, ay1 = area

        def clear(pt):
            x0, y0, x1, y1, _ = self._label_box(s, pt, lines)
            inside = ax0 <= x0 and x1 <= ax1 and ay0 <= y0 and y1 <= ay1
            return inside and not any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in taken)

        first = [_bezier(curve, 0.5 + lean)] if lean else [lab]
        for pt in first + [_bezier(curve, t) for t in (0.35, 0.65, 0.25, 0.75)]:
            if clear(pt):
                return pt
        x0, y0, x1, y1, _ = self._label_box(s, lab, lines)
        return (lab[0] + max(ax0 - x0, 0) - max(x1 - ax1, 0), lab[1] + max(ay0 - y0, 0) - max(y1 - ay1, 0))

    def _loop(self, s, e, boxes, sides):
        """(curve, label point) of a self-loop: a small arc out of one side of its node."""
        box, (ux, uy) = boxes[e['a']], self.SIDES[self._side(e, sides)]
        cx, cy, hw, hh, _ = box
        vx, vy = -uy, ux
        r = hh if uy else hw
        reach = r + self.LOOP
        start = self._edge_point(box, (cx + ux * r + vx * 7, cy + uy * r + vy * 7))
        end = self._edge_point(box, (cx + ux * r - vx * 7, cy + uy * r - vy * 7))
        c1 = (cx + ux * reach + vx * 16, cy + uy * reach + vy * 16)
        c2 = (cx + ux * reach - vx * 16, cy + uy * reach - vy * 16)
        half = ts.width(max(self._lines(e), key=len), s.font_for(), self.size - 1) / 2 + 3 if ux else 0
        return (start, c1, c2, end), (
            cx + ux * (reach + half),
            cy + uy * (reach - 2) - (self.size if uy < 0 else 0) - (self.size * 0.35 if ux else 0),
        )

    @staticmethod
    def _lines(e):
        """The lines of an edge's label; [''] when it has none."""
        return str(e.get('label') or '').split('\n')

    def _draw_edges(self, s, boxes, sides, area):
        """Draw every edge, then every label, so no later edge is drawn over a label."""
        pairs = {(e['a'], e['b']) for e in self.edges}
        degree = {n: sum(1 for e in self.edges if e['a'] != e['b'] and n in (e['a'], e['b'])) for n in self.nodes}
        labels, taken = [], [(cx - hw, cy - hh, cx + hw, cy + hh) for cx, cy, hw, hh, _ in boxes.values()]
        for e in sorted(self.edges, key=lambda e: e['a'] != e['b']):  # loops first: their labels have fixed places
            loop, lines = e['a'] == e['b'], self._lines(e)
            if loop:
                curve, spot = self._loop(s, e, boxes, sides)
            else:
                *curve, spot = self._route(e, boxes, pairs, area)
                if e.get('label'):
                    busy = degree[e['a']] - degree[e['b']]
                    lean = 0.17 if busy >= 3 else -0.17 if busy <= -3 else 0.0
                    spot = self._free_spot(s, spot, curve, lines, taken, area, lean)
            self._draw_curve(s.c, curve, e.get('color') or s.body, e.get('dashed'), e.get('arrow', True))
            if e.get('label'):
                grow = self._side(e, sides) if loop else 'centre'
                labels.append((spot, lines, e.get('color') or hexstr(s.t['accent']), grow))
                taken.append(self._label_box(s, spot, lines, grow)[:4])
        for label in labels:
            self._label(s, *label)

    @staticmethod
    def _draw_curve(c, curve, ink, dashed, arrow):
        """One edge: its curve (start, control 1, control 2, end) in colour ink, with an arrow head at its end if
        arrow."""
        start, c1, c2, end = curve
        c.setStrokeColor(col(ink))
        c.setFillColor(col(ink))
        c.setLineWidth(1)
        if dashed:
            c.setDash(4, 3)
        else:
            c.setDash()
        path = c.beginPath()
        path.moveTo(*start)
        path.curveTo(*c1, *c2, *end)
        c.drawPath(path, stroke=1, fill=0)
        c.setDash()
        if arrow:
            _arrowhead(c, end, math.atan2(end[1] - c2[1], end[0] - c2[0]))

    def _draw_entry(self, s, n, box):
        """The entry arrow of a start state (start=side); nothing for any other node."""
        side = self.nodes[n].get('start')
        if not side:
            return
        c, (cx, cy, hw, hh, _), (ux, uy) = s.c, box, self.SIDES[side]
        r = hh if uy else hw
        tip = (cx + ux * r, cy + uy * r)
        tail = (tip[0] + ux * 22, tip[1] + uy * 22)
        c.setStrokeColor(col(s.body))
        c.setFillColor(col(s.body))
        c.line(*tail, *tip)
        _arrowhead(c, tip, math.atan2(tip[1] - tail[1], tip[0] - tail[0]))

    def _draw_node(self, s, n, box):
        """A node: its shape (outlined twice with double=True) on the slide's background or its own fill, and its
        text."""
        c, nd, (cx, cy, hw, hh, shape) = s.c, self.nodes[n], box
        fill = nd.get('fill') or s.ground  # the deck's own boxes sit on its background, outlined in its accent
        c.setStrokeColor(col(readable(hexstr(s.t['bcolor']), fill)))
        c.setFillColor(col(fill))
        c.setLineWidth(1)
        if shape == 'box':
            c.rect(cx - hw, cy - hh, 2 * hw, 2 * hh, stroke=1, fill=1)
            if nd.get('double'):
                c.rect(cx - hw + 3, cy - hh + 3, 2 * hw - 6, 2 * hh - 6, stroke=1, fill=0)
        elif shape == 'round':
            c.roundRect(cx - hw, cy - hh, 2 * hw, 2 * hh, min(hh, 10), stroke=1, fill=1)
        elif shape in ('circle', 'ellipse'):
            c.ellipse(cx - hw, cy - hh, cx + hw, cy + hh, stroke=1, fill=1)
            if nd.get('double'):
                c.ellipse(cx - hw + 3, cy - hh + 3, cx + hw - 3, cy + hh - 3, stroke=1, fill=0)
        elif shape == 'diamond':
            p = c.beginPath()
            p.moveTo(cx, cy + hh)
            p.lineTo(cx + hw, cy)
            p.lineTo(cx, cy - hh)
            p.lineTo(cx - hw, cy)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        lines = self._node_lines(n)
        ink, font = readable(nd.get('color') or s.body, fill), s.font_for(bold=nd.get('bold', False))
        top = cy + (len(lines) - 1) * self.size * 0.62
        for i, line in enumerate(lines):
            s.write(cx, top - i * self.size * 1.25 - self.size * 0.35, line, font, self.size, ink, 'c')

    def _node_lines(self, n):
        """The lines of a node's text; a laid-out node without text= shows its id."""
        return str(self.nodes[n].get('text', n if self.auto else '')).split('\n')

    def draw(self, s, x, y, w):
        """The caption, the edges with their labels, the entry arrows, then the nodes over the ends of the edges. Raises
        a UserError when nodes overlap or leave the area (_fits)."""
        self._text_size(s)
        height = self.height(s, w)
        if self.title:
            s.caption(x, y - self.size - 2, self.title, self.size + 2)
            y -= self.size + 14
        at, h, sides = self._geometry(w)
        boxes = {n: self._box(s, n, x, y, w, at, h) for n in self.nodes}
        self._fits(boxes, x, y, w, h, sides)
        self._draw_edges(s, boxes, sides, (x, y - h, x + w, y))
        for n, box in boxes.items():
            self._draw_entry(s, n, box)
        for n, box in boxes.items():
            self._draw_node(s, n, box)
        return height


def _angle_between(a, b):
    """The angle between two directions, in radians, from 0 to pi."""
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def _bezier(curve, t):
    """The point at t (0 to 1) along a cubic Bézier curve (start, control 1, control 2, end)."""
    p0, c1, c2, p3 = curve[:4]
    u = 1 - t
    return tuple(u**3 * p0[i] + 3 * u * u * t * c1[i] + 3 * u * t * t * c2[i] + t**3 * p3[i] for i in (0, 1))


def _arrowhead(c, tip, ang):
    """A filled arrow head with its tip at (x, y), pointing in direction ang (radians), in the current fill colour."""
    head = c.beginPath()
    head.moveTo(*tip)
    head.lineTo(tip[0] - 8 * math.cos(ang - 0.35), tip[1] - 8 * math.sin(ang - 0.35))
    head.lineTo(tip[0] - 8 * math.cos(ang + 0.35), tip[1] - 8 * math.sin(ang + 0.35))
    head.close()
    c.drawPath(head, stroke=0, fill=1)
