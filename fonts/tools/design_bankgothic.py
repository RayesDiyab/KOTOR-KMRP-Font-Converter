"""Bank Gothic Medium's Cyrillic and Greek, built from its own Latin letters (KMRP issue 122,
2026-12-06).

Bank Gothic has neither script in any version (BankGothicMedium.otf 003.001, BankGothic Md
BT 2.001, the Light and Bold files). The menu fonts need both, so they are made here the
way a type designer extends a face: every letter from the face's own parts, by mirroring,
flipping, cutting out and joining them, with the stroke weights measured on its own H, I
and E, so nothing is drawn by eye.

  * Letters a Latin one already is (А В Е К М Н О Р С Т Х, Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ, Ѕ І
    Ј) are that letter.
  * Mirrored or flipped: И (N), Я (R), Э (C, with E's middle bar), Г Γ (L upside down), Ь
    (P upside down).
  * Cut and joined: П Π (H's stems under E's top bar), Л (J's hooked leg, a top bar, a
    stem), Д (Л's body on a base bar with two descenders), Ж (K's arms both ways round its
    stem), З (B without its stem), У (X without its lower right leg), Ф Φ (O shortened
    through its straight sides, a stem through it), Ц Щ Џ (U and Ш with a descender), Ч Ψ
    (U shortened through its stems, a full stem), Ш (U widened through its bottom bar, a
    middle stem), Б Ъ Ы Љ Њ (Ь's bowl with E's top arm, a short arm, I, Л, H), Ю (I, a
    bar, O), Є (C with E's middle bar), Ђ Ћ (T's bar, a stem, an arch of U upside down),
    Ґ (Г with an upturn), Δ Λ (A without its crossbar, Δ on a base bar), Θ (O with a
    bar), Ξ (E's three bars), Σ (E's bars and two of the face's diagonals), Ω (O open at
    the bottom, on two feet).
  * The lower case is the face's own: small capitals, so each lower-case letter is built
    the same way from the small-capital letters (n for N, h for H, ...).
  * Accented letters (Ё Ї Й Ў Ѓ Ќ, Ά Έ Ϊ ά ϊ ΐ ...) by compose_face.py's rule; the Greek
    tonos is the face's acute made steeper, and stands before a capital, over a small one.

compose_face.py adds these to the composed face; build_hd_atlases.py draws the menu fonts'
new letters from it, as it draws the Latin ones.
"""
import math

import pathops
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen

DESCENDER = 0.18        # Д Ц Щ Џ: the descender, of the letter's height
UPTURN = 0.16           # Ґ: the upturn above the arm, of the letter's height
TONOS_SLANT = 0.32      # the tonos: the acute sheared this much more upright


# --- outlines --------------------------------------------------------------------------
def path_of(rec):
    p = pathops.Path()
    pen = p.getPen()
    for op, args in rec:
        getattr(pen, op)(*args)
    return p


def rec_of(path):
    r = RecordingPen()
    path.draw(r)
    return r.value


def clean(rec):
    p = path_of(rec)
    p.simplify(fix_winding=True)
    return rec_of(p)


def union(*recs):
    """The outlines joined by a boolean union: a bar inside a counter (Θ) stays, where
    simply drawing the contours together would let the counter's winding cancel it."""
    acc = None
    for r in recs:
        if not r:
            continue
        p = path_of(r)
        p.simplify(fix_winding=True)
        acc = p if acc is None else pathops.op(acc, p, pathops.PathOp.UNION, fix_winding=True)
    return rec_of(acc) if acc is not None else []


def minus(a, b):
    return rec_of(pathops.op(path_of(a), path_of(b), pathops.PathOp.DIFFERENCE, fix_winding=True))


def within(a, b):
    return rec_of(pathops.op(path_of(a), path_of(b), pathops.PathOp.INTERSECTION, fix_winding=True))


def rect(x0, y0, x1, y1):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    return [("moveTo", ((x0, y0),)), ("lineTo", ((x1, y0),)), ("lineTo", ((x1, y1),)),
            ("lineTo", ((x0, y1),)), ("closePath", ())]


def poly(*pts):
    return [("moveTo", (pts[0],))] + [("lineTo", (p,)) for p in pts[1:]] + [("closePath", ())]


def transform(rec, m):
    r = RecordingPen()
    tp = TransformPen(r, m)
    for op, args in rec:
        getattr(tp, op)(*args)
    return clean(r.value)


def shift(rec, dx=0.0, dy=0.0):
    return transform(rec, (1, 0, 0, 1, dx, dy))


def mirror(rec, about_x):
    return transform(rec, (-1, 0, 0, 1, 2 * about_x, 0))


def flip(rec, about_y):
    return transform(rec, (1, 0, 0, -1, 0, 2 * about_y))


def box(rec):
    bp = BoundsPen(None)
    for op, args in rec:
        getattr(bp, op)(*args)
    return bp.bounds


BIG = 1e4


def cut(rec, axis, at, length):
    """The outline with the band [at, at + length] across `axis` ("x" or "y") taken out and
    the two sides closed up: only straight strokes may cross the band."""
    if axis == "x":
        low, high = rect(-BIG, -BIG, at, BIG), rect(at + length, -BIG, BIG, BIG)
        return union(within(rec, low), shift(within(rec, high), dx=-length))
    low, high = rect(-BIG, -BIG, BIG, at), rect(-BIG, at + length, BIG, BIG)
    return union(within(rec, low), shift(within(rec, high), dy=-length))


def widen(rec, axis, at, length):
    """The outline with a band `length` wide put in at `at` across `axis`: the strokes that
    cross `at` carried straight across it."""
    eps = 0.5
    if axis == "x":
        low, high = within(rec, rect(-BIG, -BIG, at, BIG)), within(rec, rect(at, -BIG, BIG, BIG))
        fill = [rect(at - eps, y0, at + length + eps, y1) for y0, y1 in spans(rec, "x", at)]
        return union(low, shift(high, dx=length), *fill)
    low, high = within(rec, rect(-BIG, -BIG, BIG, at)), within(rec, rect(-BIG, at, BIG, BIG))
    fill = [rect(x0, at - eps, x1, at + length + eps) for x0, x1 in spans(rec, "y", at)]
    return union(low, shift(high, dy=length), *fill)


def spans(rec, axis, at):
    """The ink's runs along the line x = at (axis "x": runs in y) or y = at (runs in x)."""
    band = rect(at - 0.25, -BIG, at + 0.25, BIG) if axis == "x" else rect(-BIG, at - 0.25, BIG, at + 0.25)
    cutp = within(rec, band)
    out, cur = [], []
    for op, args in cutp:
        cur.append((op, args))
        if op == "closePath":
            b = box(cur)
            if b:
                out.append((b[1], b[3]) if axis == "x" else (b[0], b[2]))
            cur = []
    return sorted(out)


# --- the face's measures -----------------------------------------------------------------
class Kit:
    """One size of the face: capitals, or the small capitals the lower case is."""

    def __init__(self, face, lower):
        self.face, self.lower = face, lower
        L = (lambda c: c.lower()) if lower else (lambda c: c)
        self.L = L
        h = face.box(L("H"))
        self.top = h[3]
        i = face.box(L("I"))
        self.stem = i[2] - i[0]
        e = face.box(L("E"))
        x = e[2] - self.stem * 0.5
        runs = spans(face.rec(L("E")), "x", x)
        self.bar = runs[-1][1] - runs[-1][0]                     # the top arm's thickness
        # The middle arm, read just right of the stem: Bank Gothic's is shorter than the
        # top and bottom arms, so it does not reach where those are read.
        mids = spans(face.rec(L("E")), "x", e[0] + self.stem * 1.5)
        self.mid = sorted(mids, key=lambda r: abs((r[0] + r[1]) / 2 - self.top / 2))[0]
        self.hstems = spans(face.rec(L("H")), "y", self.top * 0.85)   # H's two stems
        self.desc = DESCENDER * self.top

    def rec(self, ch):
        return self.face.rec(self.L(ch))

    def adv(self, ch):
        return self.face.adv(self.L(ch))

    def box(self, ch):
        return self.face.box(self.L(ch))

    def lsb(self, ch):
        return self.box(ch)[0]

    def rsb(self, ch):
        return self.adv(ch) - self.box(ch)[2]


def stems_of(rec, at):
    return spans(rec, "y", at)


def left_stem(k: "Kit", r):
    """The left stem's edges: the first run of a height where the letter has two or more
    runs and the first is a stem's width (B's top bar fills its top row)."""
    for f in [0.92, 0.85, 0.75, 0.65, 0.55, 0.35, 0.25]:
        runs = stems_of(r, k.top * f)
        if len(runs) >= 2 and abs((runs[0][1] - runs[0][0]) - k.stem) < 0.35 * k.stem:
            return runs[0]
    raise ValueError("no stem found")


def without_stem(k: Kit, ch):
    """The letter less its left stem (K's arms, B's bars and bowls), from the stem's right."""
    r = k.rec(ch)
    s0, s1 = left_stem(k, r)
    return within(r, rect(s1, -BIG, BIG, BIG)), s0, s1


def bowl(k: Kit):
    """Ь's bowl: P upside down less its stem, from the stem's right edge at x 0."""
    b = flip(k.rec("P"), k.top / 2)
    s0, s1 = left_stem(k, b)
    return shift(within(b, rect(s1, -BIG, BIG, BIG)), dx=-s1)


# --- the letters -------------------------------------------------------------------------
def build(k: Kit):
    """{capital: (outline, advance)} for one size; the caller maps capitals to lower case."""
    out = {}
    T, S, B = k.top, k.stem, k.bar
    (h0, h1), (h2, h3) = k.hstems[0], k.hstems[-1]
    gap = h2 - h1                                                 # H's inside

    def put(ch, rec, adv):
        out[ch] = (clean(rec), adv)

    # letters a Latin one already is
    for cyr, lat in zip("АВЕЅІЈКМНОРСТХ", "ABESIJKMHOPCTX"):
        put(cyr, k.rec(lat), k.adv(lat))
    for grk, lat in zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX"):
        put(grk, k.rec(lat), k.adv(lat))

    # mirrored, flipped
    put("И", mirror(k.rec("N"), k.adv("N") / 2), k.adv("N"))
    put("Я", mirror(k.rec("R"), k.adv("R") / 2), k.adv("R"))
    g = flip(k.rec("L"), T / 2)
    put("Г", g, k.adv("L"))
    put("Γ", g, k.adv("L"))
    b = box(g)
    put("Ґ", union(g, rect(b[2] - S, T - B, b[2], T + UPTURN * T)), k.adv("L"))
    soft = flip(k.rec("P"), T / 2)
    put("Ь", soft, k.adv("P"))
    mb0, mb1 = k.mid
    c = mirror(k.rec("C"), k.adv("C") / 2)
    cb = box(c)
    put("Э", union(c, rect(cb[0] + 0.38 * (cb[2] - cb[0]), mb0, cb[2] - S * 0.5, mb1)), k.adv("C"))
    cb = box(k.rec("C"))
    put("Є", union(k.rec("C"), rect(cb[0] + S * 0.5, mb0, cb[2] - 0.38 * (cb[2] - cb[0]), mb1)), k.adv("C"))

    # П: H's stems under E's top bar
    hr = k.rec("H")
    stems = minus(hr, rect(h1, -BIG, h2, BIG))
    pe = union(stems, rect(h0, T - B, h3, T))
    put("П", pe, k.adv("H"))
    put("Π", pe, k.adv("H"))

    # Л: J's hooked leg, a top bar, a stem
    j = k.rec("J")
    j0, j1 = stems_of(j, T * 0.92)[-1]
    right = j1 + gap
    el = union(j, rect(j0, T - B, right + S, T), rect(right, 0, right + S, T))
    put("Л", el, right + S + k.rsb("H"))

    # Д: Л's body on a base bar, a descender at each end
    x0 = k.lsb("H")
    l0, l1 = x0 + S * 0.9, x0 + S * 0.9 + S
    r0 = l1 + gap * 0.9
    body = union(rect(l0, B, l1, T), rect(l0, T - B, r0 + S, T), rect(r0, B, r0 + S, T))
    base = union(rect(x0, 0, r0 + S + S * 0.9, B), rect(x0, -k.desc, x0 + S, B),
                 rect(r0 + S * 0.9, -k.desc, r0 + S * 1.9, B))
    put("Д", union(body, base), r0 + S * 1.9 + k.rsb("H"))

    # Ж: K's arms both ways round its stem
    arms, s0, s1 = without_stem(k, "K")
    ab = box(arms)
    reach = ab[2] - s1
    cx = k.lsb("K") + reach + S / 2
    zh = union(shift(arms, dx=cx + S / 2 - s1), mirror(shift(arms, dx=cx + S / 2 - s1), cx),
               rect(cx - S / 2, 0, cx + S / 2, T))
    put("Ж", zh, cx + S / 2 + reach + k.rsb("K"))

    # З: B without its stem, the middle bar shorter on the left
    rest, s0, s1 = without_stem(k, "B")
    rest = shift(rest, dx=s0 - s1)
    rb = box(rest)
    rest = minus(rest, rect(rb[0] - 1, mb0 - 1, rb[0] + 0.3 * (rb[2] - rb[0]), mb1 + 1))
    put("З", rest, k.adv("B") - (s1 - s0))

    # У: X without its lower right leg
    xb = box(k.rec("X"))
    xc, yc = (xb[0] + xb[2]) / 2, (xb[1] + xb[3]) / 2
    put("У", minus(k.rec("X"), rect(xc + 0.5, -BIG, BIG, yc)), k.adv("X"))

    # Ф Φ: O shortened through its straight sides, a stem through its middle
    o = k.rec("O")
    ob = box(o)
    short = 0.26 * T
    of = shift(cut(o, "y", T / 2 - short / 2, short), dy=short / 2)
    ocx = (ob[0] + ob[2]) / 2
    ef = union(of, rect(ocx - S / 2, 0, ocx + S / 2, T))
    put("Ф", ef, k.adv("O"))
    put("Φ", ef, k.adv("O"))

    # Θ: O with a bar inside
    ins = spans(o, "y", T / 2)
    i0, i1 = ins[0][1], ins[-1][0]
    put("Θ", union(o, rect(i0 + S * 0.75, mb0, i1 - S * 0.75, mb1)), k.adv("O"))

    # Ц Џ: U with a descender at its right, at its middle
    u = k.rec("U")
    ub = box(u)
    put("Ц", union(u, rect(ub[2] - S, -k.desc, ub[2], B)), k.adv("U"))
    ucx = (ub[0] + ub[2]) / 2
    put("Џ", union(u, rect(ucx - S / 2, -k.desc, ucx + S / 2, B)), k.adv("U"))

    # Ч Ψ: U shortened through its stems (its bowl raised to mid height), a full stem
    lift = 0.42 * T
    uu = shift(cut(u, "y", B + S, lift), dy=lift)
    put("Ч", union(uu, rect(ub[2] - S, 0, ub[2], T)), k.adv("U"))
    put("Ψ", union(uu, rect(ucx - S / 2, 0, ucx + S / 2, T)), k.adv("U"))

    # Ш Щ: U widened through its bottom bar, a middle stem
    wide = k.adv("W") - k.adv("U")
    sh = widen(u, "x", ucx, wide)
    mcx = ucx + wide / 2
    sh = union(sh, rect(mcx - S / 2, 0, mcx + S / 2, T))
    put("Ш", sh, k.adv("W"))
    put("Щ", union(sh, rect(ub[2] + wide - S, -k.desc, ub[2] + wide, B)), k.adv("W"))

    # Ь's bowl with: E's top arm (Б), a short arm (Ъ), I (Ы), Л (Љ), H (Њ)
    bw = bowl(k)
    p0, p1 = left_stem(k, k.rec("P"))
    eb = box(k.rec("E"))
    put("Б", union(soft, rect(p0, T - B, p0 + (eb[2] - eb[0]), T)), k.adv("P"))
    arm = 0.45 * gap
    put("Ъ", union(shift(soft, dx=arm), rect(p0, T - B, p0 + arm + S, T)), k.adv("P") + arm)
    iw = k.adv("I")
    put("Ы", union(soft, shift(k.rec("I"), dx=k.adv("P") - k.rsb("P") * 0.5)), k.adv("P") + iw)
    bb = box(bw)
    put("Љ", union(el, shift(bw, dx=right + S)), right + S + bb[2] + k.rsb("P"))
    put("Њ", union(hr, shift(bw, dx=h3)), h3 + bb[2] + k.rsb("P"))

    # Ю: I, a bar, O
    ob0 = k.lsb("O")
    xo = h0 + S + 0.45 * gap
    put("Ю", union(rect(h0, 0, h0 + S, T), rect(h0 + S, mb0, xo + S * 0.5, mb1), shift(o, dx=xo - ob0)),
        xo - ob0 + k.adv("O"))

    # Ћ Ђ: T's bar over a stem, an arch of U upside down from the stem at mid height
    tb = box(k.rec("T"))
    st0 = tb[0] + 0.25 * (tb[2] - tb[0])
    arch = flip(u, T / 2)                                          # ∩
    arch = cut(arch, "y", B + 1, 0.4 * T)                         # its legs shortened
    arch = shift(arch, dx=st0 - ub[0])
    ab = box(arch)
    tse = union(rect(tb[0], T - B, st0 + S + 0.55 * gap, T), rect(st0, 0, st0 + S, T), arch)
    put("Ћ", tse, max(k.adv("T"), ab[2] + k.rsb("U")))
    hook = within(k.rec("J"), rect(-BIG, -BIG, BIG, 0.45 * T))
    jb = box(k.rec("J"))
    hook = shift(hook, dx=ab[2] - jb[2])
    dje = union(minus(tse, rect(ab[2] - S - 1, -1, ab[2] + 1, 0.45 * T)), hook)
    put("Ђ", dje, max(k.adv("T"), ab[2] + k.rsb("U")))

    # Δ Λ: A without its crossbar; Δ on a base bar
    a = k.rec("A")
    abx = box(a)
    runs = spans(a, "x", (abx[0] + abx[2]) / 2)
    cross = [r for r in runs if r[1] < T * 0.8][-1]
    up, dn = cross[1] + 1, cross[0] - 1
    lu, ld = stems_of(a, up), stems_of(a, dn)
    hole = poly((ld[0][1], dn), (ld[-1][0], dn), (lu[-1][0], up), (lu[0][1], up))
    lam = minus(a, hole)
    put("Λ", lam, k.adv("A"))
    put("Δ", union(lam, rect(abx[0], 0, abx[2], B)), k.adv("A"))

    # Ξ: E's three bars
    ew = eb[2] - eb[0]
    xe = k.lsb("E")
    put("Ξ", union(rect(xe, T - B, xe + ew, T), rect(xe + 0.15 * ew, mb0, xe + 0.85 * ew, mb1),
                   rect(xe, 0, xe + ew, B)), k.adv("E"))

    # Σ: E's top and bottom bars, two diagonals meeting at the middle
    xv = xe + 0.62 * ew
    sig = union(rect(xe, T - B, xe + ew, T), rect(xe, 0, xe + ew, B),
                poly((xe, T - B), (xe + S * 1.15, T - B), (xv + S * 0.6, T / 2), (xv - S * 0.6, T / 2)),
                poly((xv - S * 0.6, T / 2), (xv + S * 0.6, T / 2), (xe + S * 1.15, B), (xe, B)))
    put("Σ", sig, k.adv("E"))

    # Ω: O open at the bottom, what is left of its bottom bar carried out past its sides
    # as two feet
    foot = 0.6 * S
    half = 0.17 * (ob[2] - ob[0])
    ot = spans(o, "x", ocx)[0][1]                    # the top of O's own bottom stroke
    om = minus(o, rect(ocx - half, -1, ocx + half, ot + 1))
    om = union(om, rect(ob[0] - foot, 0, ob[0] + S, ot), rect(ob[2] - S, 0, ob[2] + foot, ot))
    put("Ω", shift(om, dx=foot), k.adv("O") + 2 * foot)
    return out


LOWER = {"И": "и", "Я": "я", "Г": "г", "Ґ": "ґ", "Ь": "ь", "Э": "э", "Є": "є", "П": "п", "Л": "л",
         "Д": "д", "Ж": "ж", "З": "з", "У": "у", "Ф": "ф", "Ц": "ц", "Џ": "џ", "Ч": "ч", "Ш": "ш",
         "Щ": "щ", "Б": "б", "Ъ": "ъ", "Ы": "ы", "Љ": "љ", "Њ": "њ", "Ю": "ю", "Ћ": "ћ", "Ђ": "ђ",
         "А": "а", "В": "в", "Е": "е", "Ѕ": "ѕ", "І": "і", "Ј": "ј", "К": "к", "М": "м", "Н": "н",
         "О": "о", "Р": "р", "С": "с", "Т": "т", "Х": "х",
         "Α": "α", "Β": "β", "Γ": "γ", "Δ": "δ", "Ε": "ε", "Ζ": "ζ", "Η": "η", "Θ": "θ", "Ι": "ι",
         "Κ": "κ", "Λ": "λ", "Μ": "μ", "Ν": "ν", "Ξ": "ξ", "Ο": "ο", "Π": "π", "Ρ": "ρ", "Σ": "σ",
         "Τ": "τ", "Υ": "υ", "Φ": "φ", "Χ": "χ", "Ψ": "ψ", "Ω": "ω"}


def letters(face):
    """Every plain Cyrillic and Greek letter, capitals and the small-capital lower case."""
    out = dict(build(Kit(face, False)))
    for cap, (rec, adv) in build(Kit(face, True)).items():
        if cap in LOWER:
            out[LOWER[cap]] = (rec, adv)
    out["ς"] = out["σ"]                       # final sigma: the small-capital Σ, as small caps write it
    return out


def tonos(face):
    """The tonos: the face's acute, sheared more upright about its middle."""
    a = face.rec("´")
    b = box(a)
    yc = (b[1] + b[3]) / 2
    t = transform(a, (1, 0, -TONOS_SLANT, 1, TONOS_SLANT * yc, 0))
    return t, face.adv("´")


def numero(face):
    """№: N and a raised small-capital o over a bar."""
    n, o = face.rec("N"), face.rec("o")
    T = face.box("H")[3]
    ob = face.box("o")
    k = Kit(face, True)
    dx = face.adv("N") - face.box("o")[0] - k.rsb("H") * 0.3
    dy = T - ob[3]
    bar_y = dy + ob[1] - k.bar * 1.6
    return union(n, shift(o, dx, dy), rect(dx + ob[0], bar_y, dx + ob[2], bar_y + k.bar)), dx + face.adv("o")
