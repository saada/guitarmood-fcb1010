"""The layout audit's rules: judge one probe dump (audit/probe.py) of the live QML item tree (D93).

Only what is on top is judged. A panel is a full-window Rectangle with an (almost) opaque fill drawn
over the board; everything painted before the topmost such cover is hidden behind it, so it's skipped.

Subjects are the visible Texts with text (by their ink: where the glyphs are painted, not their box)
and the visible interactive items (enabled MouseAreas that take a button, TextInputs, TextEdits).

  rule            severity  what
  off-window      hard      a subject not wholly inside the window, and no scrolling brings it in
  clipped         hard      a subject cut by a clipping ancestor (clip: true) that doesn't scroll to it
                            (wholly outside it counts as hidden, e.g. a strip scrolled by code: no finding)
  escapes-box     hard      a subject sticking out of a drawn box around it (a Rectangle with a fill or
                            border: a button, a card, a modal), e.g. a label wider than its button
  text-overflow   hard      a Text whose glyphs are wider/taller than its own box, with no elide
  overlap         hard      two Texts' glyphs overlap, or two interactive items partly overlap (one
                            inside the other is layering, e.g. a button on a clickable card: fine); what a
                            later opaque strip covers across its whole width or height (the doctor's stage
                            banner over the board) is cut off first: it isn't on screen
  small-target    hard/soft an interactive item under 24 (hard) / 28 (soft) logical px on a side
  font-small      hard      a Text under 11 logical px (a Fit text: its minimumPixelSize)
  font-large      soft      a Text over 160 logical px
  action-hidden   hard      in a panel, an action not wholly visible right now (scrolling doesn't count): a
                            short label starting Close / Esc / ✕ / Cancel / Save / Done / OK / Back / Upload /
                            Install / Keep / Discard… (is_action), or an item with `audit: "action"` (UiButton's
                            `action: true`)
  no-close        soft      a panel is open and no Close/Esc/Back action is visible
                            (D105: a mode's page, an item tagged audit: "page" that fills the slot between the mode
                            bar and the foot strip, is a panel for these two rules too, its own subtree only; a
                            mode's root page, audit: "page-root", has no Back to show)
  elided          info      a Text cut short by its elide: fine, but where names get shortened

Opting out: an item (or any ancestor) with `property var audit: "exempt"` skips every rule, and a list
of rule names skips those (e.g. `audit: ["small-target"]` on a scroll bar's thin MouseArea). An item
inside a ScrollMark is exempt from small-target (a thin bar on purpose).

score(findings) = max(0, 100 - 5 * hard - 1 * soft) per render (info is free); a panel's score is its mean over sizes.
"""

import re

TOL = 1.5  # px of slack for subpixel layout
MIN_TARGET_HARD, MIN_TARGET = 24, 28
MIN_FONT, MAX_FONT = 11, 160
HARD, SOFT, INFO = "hard", "soft", "info"
ACTIONS = {"close", "esc", "cancel", "save", "done", "ok", "back", "upload", "install", "apply", "confirm", "keep",
           "discard", "delete", "remove", "×", "✕"}
CLOSERS = {"close", "esc", "back", "done", "×", "✕"}


def _words(label):
    return [w.lower() for w in re.findall(r"[A-Za-z]+|[×✕]", label)]


def is_action(label):
    """A button that acts on the panel: a short label (5 words at most) that starts with an action verb
    ("SAVE & PRACTICE", "✕", "Install & play it"); not a row that happens to say "Back in Black"."""
    w = _words(label)
    return bool(w) and len(label.split()) <= 5 and w[0] in ACTIONS and not re.match(r"^\W*\w+-", label)


def is_closer(label):
    w = _words(label)
    return bool(w) and (w[0] in CLOSERS or "esc" in w)
THIN_BARS = {"ScrollMark"}


def _r(rect):
    x, y, w, h = rect
    return x, y, x + w, y + h


def inside(a, b, tol=TOL):
    ax0, ay0, ax1, ay1 = _r(a)
    bx0, by0, bx1, by1 = _r(b)
    return ax0 >= bx0 - tol and ay0 >= by0 - tol and ax1 <= bx1 + tol and ay1 <= by1 + tol


def intersect(a, b):
    ax0, ay0, ax1, ay1 = _r(a)
    bx0, by0, bx1, by1 = _r(b)
    x0, y0, x1, y1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0:
        return None
    return [x0, y0, x1 - x0, y1 - y0]


def area(r):
    return max(0.0, r[2]) * max(0.0, r[3])


class Tree:
    def __init__(self, dump):
        self.items = dump["items"]
        self.win = [0, 0, *dump["window"]]
        self.by = {it["i"]: it for it in self.items}
        self.kids = {}
        for it in self.items:
            self.kids.setdefault(it["parent"], []).append(it)

    def ancestors(self, it):
        p = it["parent"]
        while p is not None:
            a = self.by[p]
            yield a
            p = a["parent"]

    def is_ancestor(self, a, b):
        return any(x["i"] == a["i"] for x in self.ancestors(b))

    def exempt(self, it, rule):
        for x in (it, *self.ancestors(it)):
            tag = x.get("audit")
            if tag == "exempt" or (isinstance(tag, list) and (rule in tag or "exempt" in tag)):
                return True
        return False

    def subtree(self, it):
        out, stack = [], [it]
        while stack:
            x = stack.pop()
            out.append(x)
            stack.extend(self.kids.get(x["i"], []))
        return out


def is_cover(it, win):
    return (it["kind"] == "rect" and it.get("fill", 0) >= 0.85 and it["opacity"] >= 0.85
            and inside(win, it["rect"], tol=2))


def active_layer(tree):
    """The items on top: from the last full-window opaque cover on (in paint order), else all.
    Returns (items, cover or None)."""
    cover = None
    for it in tree.items:
        if is_cover(it, tree.win):
            cover = it
    if cover is None:
        return tree.items, None
    keep = {x["i"] for x in tree.subtree(cover)}
    return [it for it in tree.items if it["i"] in keep or it["i"] > max(keep)], cover


def subject_rect(it):
    return it["ink"] if it["kind"] == "text" else it["rect"]


def is_subject(it):
    w, h = it["rect"][2], it["rect"][3]
    if it["kind"] == "text":
        return bool(it.get("text")) and it["content"][0] > 0.5 and it["content"][1] > 0.5
    if it["kind"] == "mouse":
        return it.get("enabled", True) and it.get("buttons", 1) != 0 and w > 0.5 and h > 0.5
    if it["kind"] == "input":
        return it.get("enabled", True) and not it.get("readOnly") and w > 0.5 and h > 0.5
    return False


def label_of(tree, it, texts):
    """What a person would read on it: its own text, or the Texts sitting on an interactive item."""
    if it["kind"] == "text":
        return it["text"]
    if it.get("name"):
        own = it["name"]
    else:
        own = ""
    parent = tree.by.get(it["parent"]) if it["parent"] is not None else None
    scope = {x["i"] for x in tree.subtree(parent)} if parent else {x["i"] for x in tree.subtree(it)}
    words = [t["text"] for t in texts if t["i"] in scope and inside(t["ink"], it["rect"], tol=4)]
    return (own + " " + " ".join(words[:3])).strip()[:80] or it["type"]


def _scrollers(tree, it):
    """The Flickables this item scrolls in, innermost first."""
    out = []
    s = it.get("scroll")
    while s is not None:
        f = tree.by[s]
        out.append(f)
        s = f.get("scroll")
    return out


def _scrollable(f):
    cw, ch = f["contentSize"]
    return f.get("interactive") and (ch > f["rect"][3] + 1 or cw > f["rect"][2] + 1)


def visible_region(tree, it):
    """The part of the window this item can be seen in right now: the window cut by every clipping
    ancestor. Returns (region or None if nothing shows, the ancestor that cut it last or "window")."""
    region, cutter = list(tree.win), None
    for a in tree.ancestors(it):
        if a["clip"] or a["kind"] == "flick":
            region = intersect(region, a["rect"]) if region else None
            if not inside(subject_rect(it), a["rect"]) and cutter is None:
                cutter = a
    return region, cutter


def within(tree, it):
    """The custom QML components around an item, innermost first: 'Knob<Pedalboard' (QtQuick's own
    types and the window's root are left out), so findings can be grouped by the file that owns them."""
    names = []
    for x in (it, *tree.ancestors(it)):
        t = x["type"]
        if not t.startswith("QQuick") and t not in names:
            names.append(t)
    return "<".join(names)


def check(dump, panel="", size=""):
    """[finding dict] for one render: panel, size, rule, severity, label, type, name, x, y, w, h, within, detail."""
    tree = Tree(dump)
    layer, cover = active_layer(tree)
    opaque = [it for it in layer if it["kind"] == "rect" and it.get("fill", 0) >= 0.85 and it["opacity"] >= 0.85]

    def hidden(it):  # painted over by a later opaque box (a dialog inside a panel): not on screen
        r = subject_rect(it)
        return any(o["i"] > it["i"] and not tree.is_ancestor(o, it) and inside(r, o["rect"], tol=0) for o in opaque)
    subjects = [it for it in layer if is_subject(it) and not hidden(it)]

    def uncovered(vis, it):  # the part of vis not under a later opaque strip across it (a stage banner over the board)
        for o in opaque:
            if vis is None or o["i"] <= it["i"] or tree.is_ancestor(o, it):
                continue
            ox0, oy0, ox1, oy1 = _r(o["rect"])
            vx0, vy0, vx1, vy1 = _r(vis)
            if ox0 <= vx0 + TOL and ox1 >= vx1 - TOL:  # spans its width: cut from the top or the bottom
                if oy0 <= vy0 + TOL and oy1 > vy0:
                    vy0 = oy1
                elif oy1 >= vy1 - TOL and oy0 < vy1:
                    vy1 = oy0
            elif oy0 <= vy0 + TOL and oy1 >= vy1 - TOL:  # spans its height: cut from the left or the right
                if ox0 <= vx0 + TOL and ox1 > vx0:
                    vx0 = ox1
                elif ox1 >= vx1 - TOL and ox0 < vx1:
                    vx1 = ox0
            vis = [vx0, vy0, vx1 - vx0, vy1 - vy0] if vx1 > vx0 and vy1 > vy0 else None
        return vis
    texts = [it for it in subjects if it["kind"] == "text"]
    found, seen = [], set()

    def add(it, rule, sev, detail=""):
        if tree.exempt(it, rule) or (it["i"], rule) in seen:
            return
        seen.add((it["i"], rule))
        r = subject_rect(it)
        found.append({"panel": panel, "size": size, "rule": rule, "severity": sev, "label": label_of(tree, it, texts),
                      "type": it["type"], "name": it.get("name", ""), "x": r[0], "y": r[1], "w": r[2], "h": r[3],
                      "within": within(tree, it), "detail": detail})

    placed = {}  # subject -> "ok" | "scroll" | rule
    for it in subjects:
        r = subject_rect(it)
        if r[2] <= 0.5 or r[3] <= 0.5:
            continue
        status = "ok"
        scrollers = _scrollers(tree, it)
        cut = None
        for a in tree.ancestors(it):  # the innermost clip or scroller it doesn't fit
            if (a["clip"] or a["kind"] == "flick") and not inside(r, a["rect"]):
                cut = a
                break
        if cut is not None:
            if cut["kind"] == "flick" and _scrollable(cut) and inside(r, cut.get("contentOrigin", cut["rect"]), tol=4):
                status = "scroll"  # scrolling brings it in
            elif cut["kind"] != "flick" and not intersect(r, cut["rect"]):
                status = "hidden"  # wholly outside its clip (a strip scrolled by code, a pager): not on screen
            elif cut["kind"] == "flick" and cut in scrollers and not _scrollable(cut):
                status = "clipped"
                add(it, "clipped", HARD, f"cut by a {cut['type']} that can't scroll ({cut['rect']})")
            else:
                status = "clipped"
                add(it, "clipped", HARD, f"cut by clipping {cut['type']} {cut['rect']}")
        if status == "ok" and not inside(r, tree.win):
            status = "off-window"
            add(it, "off-window", HARD, f"window {tree.win[2]}x{tree.win[3]}")
        if status == "ok":  # sticking out of a drawn box around it (up to the scroller it lives in)
            stop = scrollers[0]["i"] if scrollers else None
            for a in tree.ancestors(it):
                if a["i"] == stop:
                    break
                if a["kind"] == "rect" and (a.get("fill", 0) > 0.05 or a.get("border", 0) > 0) and not is_cover(a, tree.win) \
                        and not inside(r, a["rect"]):
                    status = "escapes-box"
                    add(it, "escapes-box", HARD, f"outside its {a['type']} {a['rect']}")
                    break
        placed[it["i"]] = status

    for it in texts:
        cw, ch = it["content"]
        w, h = it["rect"][2], it["rect"][3]
        if not it.get("fit"):
            if it.get("elide", 0) == 3 and (cw > w + TOL or ch > h + TOL + 2):  # Text.ElideNone = 3
                add(it, "text-overflow", HARD, f"glyphs {cw:.0f}x{ch:.0f} in a {w:.0f}x{h:.0f} box")
            elif it.get("elide", 0) != 3 and it.get("truncated"):
                add(it, "elided", INFO, f"{it['text'][:40]}")
        px = it.get("minPx", 0) if it.get("fit") else it.get("px", 0)
        if 0 < px < MIN_FONT:
            add(it, "font-small", HARD, f"{px:g} px")
        if it.get("px", 0) > MAX_FONT and not it.get("fit"):
            add(it, "font-large", SOFT, f"{it['px']:g} px")

    for it in subjects:
        if it["kind"] == "text":
            continue
        if any(a["type"] in THIN_BARS for a in tree.ancestors(it)):
            continue
        r = it["rect"]
        m = min(r[2], r[3])
        if m < MIN_TARGET_HARD:
            add(it, "small-target", HARD, f"{r[2]:.0f}x{r[3]:.0f}")
        elif m < MIN_TARGET:
            add(it, "small-target", SOFT, f"{r[2]:.0f}x{r[3]:.0f}")

    # overlaps, on what is actually showing (cut to the visible region)
    shown = []
    for it in subjects:
        if placed.get(it["i"]) in ("clipped", "hidden"):
            continue
        region, _ = visible_region(tree, it)
        vis = uncovered(intersect(subject_rect(it), region) if region else None, it)
        if vis and vis[2] > 2 and vis[3] > 2:
            shown.append((it, vis))
    shown.sort(key=lambda p: p[1][0])
    for n, (a, ra) in enumerate(shown):
        ax1 = ra[0] + ra[2]
        for b, rb in shown[n + 1:]:
            if rb[0] >= ax1:
                break
            if a["kind"] == "text" and b["kind"] == "text":
                pass
            elif a["kind"] != "text" and b["kind"] != "text":
                if inside(ra, rb, tol=2) or inside(rb, ra, tol=2):
                    continue  # layering: a button on a clickable card
            else:
                continue
            if tree.is_ancestor(a, b) or tree.is_ancestor(b, a):
                continue
            x = intersect(ra, rb)
            if not x or x[2] <= 3 or x[3] <= 3 or area(x) < 0.12 * min(area(ra), area(rb)):
                continue
            other = label_of(tree, b, texts)
            if not tree.exempt(b, "overlap"):
                add(a, "overlap", HARD, f"with {b['type']} '{other[:40]}' at {[round(v) for v in rb]}")

    panel_items, needs_close = None, True
    if cover is not None:
        panel_items = subjects
    else:  # a mode's page (D105): not a full-window cover, but a panel all the same for its actions
        pages = [it for it in layer if it.get("audit") in ("page", "page-root")]
        if pages:
            cover = pages[-1]
            mine = {x["i"] for x in tree.subtree(cover)}
            for sib in tree.kids.get(cover["parent"], []):  # a sheet opened over the page is its later sibling
                if sib["i"] > cover["i"]:
                    mine |= {x["i"] for x in tree.subtree(sib)}
            panel_items = [it for it in subjects if it["i"] in mine]
            needs_close = cover.get("audit") == "page"
    if cover is not None:  # a panel is open: its actions must show without scrolling
        closers = 0
        for it in panel_items:
            if it["kind"] != "mouse":
                continue
            lab = label_of(tree, it, texts)
            tagged = it.get("audit") == "action"
            if not (tagged or is_action(lab)):
                continue
            if placed.get(it["i"]) == "ok" or (placed.get(it["i"]) == "escapes-box" and inside(it["rect"], tree.win)):
                if is_closer(lab):
                    closers += 1
                continue
            add(it, "action-hidden", HARD, f"{placed.get(it['i'], '?')}")
        if closers == 0 and needs_close and not tree.exempt(cover, "no-close"):
            add(cover, "no-close", SOFT, "no Close / Esc / Back on screen")
    return found


def score(findings):
    hard = sum(1 for f in findings if f["severity"] == HARD)
    soft = sum(1 for f in findings if f["severity"] == SOFT)
    return max(0, 100 - 5 * hard - soft)
