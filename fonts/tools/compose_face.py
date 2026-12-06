"""Bank Gothic Medium with the letters it lacks, made from its own letters and marks.

The menu fonts were drawn from Bitstream's Bank Gothic Medium (BankGothicMedium.otf,
version 003.001; build_hd_atlases.py), which has the Windows-1252 letters only. The
letters of the other code pages are made here from that file's own glyphs, by the rule
Bitstream itself built its accented letters by, read from its own composite glyphs in
BankGothic Md BT 2.001 (BankGothicMdBT-2.001.ttf, the same design as TrueType, where Á is
the glyph A and the glyph acute at an offset):

  * across, the mark's advance is centred on the letter's advance, plus a small shift
    the designer gave some letters (E +44, e +32.5, C +9, c +12.5 of 2048: the same for
    every mark on that letter), read per letter from the composites;
  * up, a mark above a capital is raised 190 of 2048 (the capitals are taller than the
    small capitals the lower case is drawn as); above a small capital, and a cedilla,
    not at all.

Three placements have no composite in Bank Gothic to read: the ogonek, the comma below
(Latvian Ģ Ķ Ļ Ņ Ŗ, which Apple's Helvetica draws with a comma, as here) and the caron
after a stem (Ľ ľ). They follow Helvetica's placement, measured against its own stem and
applied in Bank Gothic's: an ogonek's right edge on the letter's right foot (A a I i), or
1.2 stems inside it where the foot is an arm or a curve (E e U u); a comma centred on the
advance, its top half a stem below the baseline; the caron, Bank Gothic's apostrophe, 0.30
of the letter's height right of the stem, its top level with the letter's. đ is Bank
Gothic 2.001's own: its d with the bar the 2.001 file draws through it (2.001's đ less its
d), on the original's d. Đ is the original's Ð.

Every glyph of the original is kept as it is (its outlines and hints); the new ones are
added, unhinted. `--check` composes the letters the original already has and compares
them with the original's own: they must be the same.

    python compose_face.py            writes build/fonts/faces/BankGothicMedium-composed.otf
    python compose_face.py --check
"""
import argparse
import statistics
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pathops
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))     # design_bankgothic, under -P too
from kmrp_checkout import kmrp_root  # noqa: E402

FACES = kmrp_root() / "build-inputs/local-fonts"
ORIGINAL = FACES / "BankGothicMedium.otf"
RULE = FACES / "BankGothicMdBT-2.001.ttf"
OUT = REPO / "build/fonts/faces/BankGothicMedium-composed.otf"

# The letters the KMRP Original HD fonts gain for Windows-1250, 1254 and 1257, and the
# spacing marks of those code pages (docs: KMRP's docs/1.6.1-issue-fixes.md, #122).
NEW_LATIN = ("ĀāĂăĄąĆćČčĎďĐđ"
             "ĒēĖėĘęĚěĞğĢģĪī"
             "ĮįİıĶķĹĺĻļĽľŁł"
             "ŃńŅņŇňŌōŐőŔŕŖŗ"
             "ŘřŚśŞşŢţŤťŪūŮů"
             "ŰűŲųŹźŻżˇ˘˙˛˝")

# The spacing glyph each combining mark is drawn with.
MARK_GLYPH = {"́": "´", "̀": "`", "̂": "ˆ", "̃": "˜", "̈": "¨",
              "̊": "˚", "̌": "ˇ", "̆": "˘", "̇": "˙",
              "̋": "˝", "̄": "¯", "̧": "¸", "̨": "˛"}
BELOW = {"̧", "̨"}
# Latvian letters Unicode names "with cedilla" that are written with a comma below (Apple's
# Helvetica: Gcommaaccent and the rest), and ģ with the comma turned above it.
COMMA_BELOW = set("ĢĶķĻļŅņŖŗ")
TURNED_COMMA_ABOVE = {"ģ"}
CARON_AFTER_STEM = {"Ľ", "ľ"}
OGONEK_INSIDE = set("EeUu")          # the foot is an arm or a curve: 1.2 stems in (Helvetica)

# Measured on Apple's Helvetica Bold and Regular, in their own stems (helv_place, 2026-12-06).
OGONEK_INSET_STEMS = 1.2             # E e U: 1.03 to 1.38 stems in from the right foot
COMMA_TOP_STEMS = -0.5               # the comma's top: 0.35 to 0.80 stems under the baseline
CARON_GAP_HEIGHTS = 0.30             # Ľ: 0.29 (Bold) and 0.31 (Regular) of the cap height


class Face:
    """A font's glyphs by character, at 1000 units per em."""

    def __init__(self, path):
        self.font = TTFont(path)
        self.k = 1000 / self.font["head"].unitsPerEm
        self.cmap, self.gs = self.font.getBestCmap(), self.font.getGlyphSet()
        self.hm = self.font["hmtx"].metrics
        self.extra = {}                  # letters made here: {character: (outline, advance)}

    def name(self, ch):
        if ch in self.extra:
            return f"uni{ord(ch):04X}"
        return self.cmap.get(ord(ch))

    def adv(self, ch):
        if ch in self.extra:
            return self.extra[ch][1]
        return self.hm[self.name(ch)][0] * self.k

    def rec(self, ch, dx=0.0, dy=0.0):
        if ch in self.extra:
            return [(op, tuple((x + dx, y + dy) for x, y in args)) for op, args in self.extra[ch][0]]
        r = RecordingPen()
        k = self.k
        self.gs[self.name(ch)].draw(TransformPen(r, (k, 0, 0, k, dx, dy)))
        return r.value

    def box(self, ch, dx=0.0, dy=0.0):
        bp = BoundsPen(None)
        for op, args in self.rec(ch, dx, dy):
            getattr(bp, op)(*args)
        return bp.bounds


def points(rec):
    return [p for op, args in rec for p in args if op in ("moveTo", "lineTo", "curveTo", "qCurveTo")]


def read_rule(rule: Face):
    """The designer's rule from the composites: how far capitals' marks are raised, and
    each base letter's shift across (marks above, marks below), at 1000 units."""
    glyf = rule.font["glyf"]
    rev = {g: chr(u) for u, g in rule.cmap.items()}
    rises, shifts = [], {}
    for name in rule.font.getGlyphOrder():
        g = glyf[name]
        if not g.isComposite() or len(g.components) != 2 or name not in rev:
            continue
        base, mark = g.components
        if base.glyphName not in rev or mark.glyphName not in rev:
            continue
        ch, base_ch, mark_ch = rev[name], rev[base.glyphName], rev[mark.glyphName]
        if mark_ch not in MARK_GLYPH.values():
            continue                     # ß (s and s), fi, fl, the franc sign: not a letter and a mark
        below = mark_ch in ("¸", "˛")
        centred = (rule.hm[base.glyphName][0] - rule.hm[mark.glyphName][0]) / 2
        shifts.setdefault((base_ch, below), []).append((mark.x - centred) * rule.k)
        if ch.isupper() and not below:
            rises.append(mark.y * rule.k)
    rise = statistics.median(rises)
    return rise, {key: statistics.median(v) for key, v in shifts.items()}


def stem(face: Face):
    b = face.box("I")
    return b[2] - b[0]


def right_foot(face: Face, ch, height):
    """The rightmost point of the letter's outline at or below `height`."""
    return max(x for x, y in points(face.rec(ch)) if y <= height)


def stem_top_right(face: Face, ch):
    """The right edge of the letter's stem at its top (L: where the caron goes after)."""
    b = face.box(ch)
    s = stem(face)
    return max(x for x, y in points(face.rec(ch)) if y >= b[3] - s * 0.5 and x <= b[0] + s * 1.6)


def compose(ch, face: Face, rule: Face, rise, shifts):
    """The outline (a RecordingPen value) and advance of a letter the face lacks, or None."""
    s = stem(face)
    if ch == "Đ":                                             # Đ: the face's Ð
        return face.rec("Ð"), face.adv("Ð")
    if ch == "đ":                                             # đ: 2.001's bar on the face's d
        with_bar, plain = pathops.Path(), pathops.Path()
        pen = with_bar.getPen()
        for op, args in rule.rec("đ"):
            getattr(pen, op)(*args)
        pen = plain.getPen()
        for op, args in rule.rec("d"):
            getattr(pen, op)(*args)
        bar = pathops.op(with_bar, plain, pathops.PathOp.DIFFERENCE)
        r = RecordingPen()
        bar.draw(r)
        return face.rec("d") + r.value, face.adv("d")
    if ch in CARON_AFTER_STEM:
        base = unicodedata.normalize("NFD", ch)[0]
        b = face.box(base)
        mark = face.box("’")
        dx = stem_top_right(face, base) + CARON_GAP_HEIGHTS * b[3] - mark[0]
        dy = b[3] - mark[3]
        adv = max(face.adv(base), face.box("’", dx, dy)[2] + (face.adv("’") - mark[2]))
        return face.rec(base) + face.rec("’", dx, dy), adv
    if ch in COMMA_BELOW or ch in TURNED_COMMA_ABOVE:
        base = unicodedata.normalize("NFD", ch)[0]
        if ch in COMMA_BELOW:
            mark_ch = ","
            m = face.box(mark_ch)
            dy = COMMA_TOP_STEMS * s - m[3]
        else:                                                      # ‘ where an accent stands on a small capital
            mark_ch = "‘"
            m = face.box(mark_ch)
            dy = face.box("´")[1] - m[1]
        dx = face.adv(base) / 2 - (m[0] + m[2]) / 2
        return face.rec(base) + face.rec(mark_ch, dx, dy), face.adv(base)
    parts = unicodedata.normalize("NFD", ch)
    if len(parts) != 2 or parts[1] not in MARK_GLYPH or face.name(parts[0]) is None:
        return None
    base, mark = parts
    mark_ch = MARK_GLYPH[mark]
    if face.name(mark_ch) is None:
        return None
    if mark == "̨":                                           # ogonek: under the right foot
        m = face.box(mark_ch)
        foot = right_foot(face, base, s)
        target = foot - (OGONEK_INSET_STEMS * s if base in OGONEK_INSIDE else 0.0)
        dx, dy = target - m[2], 0.0
    else:
        below = mark in BELOW
        dx = (face.adv(base) - face.adv(mark_ch)) / 2 + shifts.get((base, below), 0.0)
        dy = rise if (base.isupper() and not below) else 0.0
        if mark == "̊" and base.isupper() and base != "A":
            # A ring on a capital stands where the face's own Å has it: Bitstream drew Å
            # whole (no composite), its ring placed apart from the rule above.
            dx, dy = capital_ring(face, rise)
            dx += (face.adv(base) - face.adv("A")) / 2
    return face.rec(base) + face.rec(mark_ch, dx, dy), face.adv(base)


# Cyrillic and Greek letters that are a Latin letter with its accent (the face has them).
SAME_AS = {"\u0401": "\u00CB", "\u0451": "\u00EB", "\u0407": "\u00CF", "\u0457": "\u00EF",
           "\u03AA": "\u00CF", "\u03CA": "\u00EF", "\u03AB": "\u0178", "\u03CB": "\u00FF"}
TONOS = "\u0301"


def cyrillic_greek(face: Face, rule: Face, rise, shifts):
    """Bank Gothic's Cyrillic and Greek: the plain letters built from its own
    (design_bankgothic.py), the accented ones by this file's rule, the tonos standing
    before a Greek capital and over a small one."""
    import design_bankgothic as DB
    face.extra.update(DB.letters(face))
    t_rec, t_adv = DB.tonos(face)
    face.extra["\u0384"] = (t_rec, t_adv)                       # ΄ the spacing tonos
    d = face.box("\u00A8")
    t = DB.box(t_rec)
    # ΅: the tonos between the dieresis's two dots, its foot level with theirs
    face.extra["\u0385"] = (DB.union(face.rec("\u00A8"),
                                     DB.shift(t_rec, (d[0] + d[2]) / 2 - (t[0] + t[2]) / 2, d[1] - t[1])),
                            face.adv("\u00A8"))
    face.extra["\u2015"] = (face.rec("\u2014"), face.adv("\u2014"))   # ― the horizontal bar
    face.extra["\u2116"] = DB.numero(face)
    stem_w = stem(face)
    for code in list(range(0x0386, 0x03D0)) + list(range(0x0400, 0x0460)) + [0x0490, 0x0491]:
        ch = chr(code)
        if ch in face.extra or not ch.isprintable() or not ch.isalpha():
            continue
        if ch in SAME_AS:
            face.extra[ch] = (face.rec(SAME_AS[ch]), face.adv(SAME_AS[ch]))
            continue
        parts = unicodedata.normalize("NFD", ch)
        if len(parts) < 2 or parts[0] not in face.extra:
            continue
        base = parts[0]
        if parts[1:] == TONOS and base.isupper():
            # Ά Έ Ή Ί Ό Ύ Ώ: the tonos before the capital, its top level with the letter's.
            b, tb = face.box(base), DB.box(t_rec)
            gap_x = 0.35 * stem_w
            lead = (tb[2] - tb[0]) + gap_x
            letter = face.rec(base, lead, 0)
            mark = DB.shift(t_rec, b[0] - tb[0], b[3] - tb[3])   # its left edge at the letter's ink
            face.extra[ch] = (DB.union(letter, mark), face.adv(base) + lead)
            continue
        if parts[1:] in (TONOS, "\u0308" + TONOS):
            # ά έ ή ί ό ύ ώ ΐ ΰ: the tonos (or ΅) over the small capital, as an acute stands
            mark_ch = "\u0384" if parts[1:] == TONOS else "\u0385"
            dx = (face.adv(base) - face.adv(mark_ch)) / 2
            face.extra[ch] = (face.rec(base) + face.rec(mark_ch, dx, 0.0), face.adv(base))
            continue
        got = compose(ch, face, rule, rise, shifts)          # Й Ў Ѓ Ќ and small ones
        if got is not None:
            face.extra[ch] = got
    return dict(face.extra)


def capital_ring(face: Face, rise):
    """Where Å's ring stands against the composite rule: the offset of the face's ˚ that
    puts it on Å's ring (the parts of Å above A's top), for an A."""
    a_top = face.box("A")[3]
    ring_pts = [(x, y) for x, y in points(face.rec("Å")) if y > a_top]
    xs, ys = [p[0] for p in ring_pts], [p[1] for p in ring_pts]
    m = face.box("˚")
    dx = (min(xs) + max(xs)) / 2 - (m[0] + m[2]) / 2
    dy = max(ys) - m[3]
    return dx, dy


def union(rec):
    """Overlapping contours joined into one outline (skia-pathops), as the fonts are."""
    path = pathops.Path()
    pen = path.getPen()
    for op, args in rec:
        getattr(pen, op)(*args)
    path.simplify(fix_winding=True)
    out = RecordingPen()
    path.draw(out)
    return out.value


def gap(rec_a, rec_b):
    """The largest distance between two outlines' sampled points, both ways."""
    from scipy.spatial import cKDTree

    def sample(rec):
        pts, last, start = [], None, None
        for op, args in rec:
            if op == "moveTo":
                last = start = np.array(args[0], float)
            elif op in ("lineTo", "curveTo", "qCurveTo"):
                p = np.array(args[-1], float)
                ctrl = [np.array(a, float) for a in args[:-1]]
                t = np.linspace(0, 1, 24)[:, None]
                if op == "curveTo" and len(ctrl) == 2:
                    c1, c2 = ctrl
                    seg = (1 - t) ** 3 * last + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t * t * c2 + t ** 3 * p
                else:
                    seg = (1 - t) * last + t * p
                pts += list(seg)
                last = p
            elif op in ("closePath", "endPath") and start is not None:
                t = np.linspace(0, 1, 24)[:, None]
                pts += list((1 - t) * last + t * start)
        return np.array(pts)
    a, b = sample(rec_a), sample(rec_b)
    return max(cKDTree(b).query(a)[0].max(), cKDTree(a).query(b)[0].max())


def add_glyphs(face: Face, new):
    """The face's font with the new glyphs added to its CFF table; its own glyphs kept."""
    font = face.font
    cff = font["CFF "].cff
    top = cff.topDictIndex[0]
    cs = top.CharStrings
    order = list(font.getGlyphOrder())
    cmap_tables = [t for t in font["cmap"].tables if t.isUnicode()]
    for ch, (rec, adv) in new.items():
        name = f"uni{ord(ch):04X}"
        pen = T2CharStringPen(round(adv), None)
        for op, args in union(rec):
            getattr(pen, op)(*[(round(x), round(y)) for x, y in args])
        charstring = pen.getCharString(private=top.Private, globalSubrs=cff.GlobalSubrs)
        cs.charStringsIndex.append(charstring)
        cs.charStrings[name] = len(cs.charStringsIndex) - 1
        top.charset.append(name)
        order.append(name)
        bp = BoundsPen(None)
        for op, args in union(rec):
            getattr(bp, op)(*args)
        font["hmtx"].metrics[name] = (round(adv), round(bp.bounds[0]) if bp.bounds else 0)
        for t in cmap_tables:
            if t.format in (4, 12) and (t.format == 12 or ord(ch) <= 0xFFFF):
                t.cmap[ord(ch)] = name
    font.setGlyphOrder(order)
    return font


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compose the letters the original has and compare them with its own")
    args = parser.parse_args()
    face, rule = Face(ORIGINAL), Face(RULE)
    rise, shifts = read_rule(rule)
    print(f"rule from {RULE.name}: capitals' marks up {rise:.2f}; shifts "
          + ", ".join(f"{b}{' below' if below else ''} {v:+.1f}" for (b, below), v in sorted(shifts.items()) if abs(v) > 0.8))
    if args.check:
        worst = []
        for code in range(0xC0, 0x180):
            ch = chr(code)
            if face.name(ch) is None or len(unicodedata.normalize("NFD", ch)) != 2:
                continue
            got = compose(ch, face, rule, rise, shifts)
            if got is None:
                continue
            rec, adv = got
            worst.append((gap(union(rec), union(face.rec(ch))), ch, adv - face.adv(ch)))
        worst.sort(reverse=True)
        for d, ch, da in worst:
            print(f"  U+{ord(ch):04X} {ch}: outline gap {d:.2f} units, advance {da:+.1f}")
        return 0
    new = {}
    for ch in NEW_LATIN:
        if face.name(ch) is not None:
            continue
        got = compose(ch, face, rule, rise, shifts)
        if got is None:
            print(f"  U+{ord(ch):04X} {ch}: cannot be composed")
            continue
        new[ch] = got
    designed = cyrillic_greek(face, rule, rise, shifts)
    for ch, got in designed.items():
        if face.cmap.get(ord(ch)) is None:
            new[ch] = got
    font = add_glyphs(face, new)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    font.save(OUT)
    print(f"{OUT}: {len(new)} letters added ({''.join(new)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
