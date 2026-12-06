"""The KMRP Original HD fonts' letters for the code pages beyond Windows-1252, made the way
their Windows-1252 letters were made (2026-12-06, KMRP issue 122).

The fonts' letters were made in two steps (README.md section 2): KMRP's HD atlases were
drawn from Bank Gothic Medium, Helvetica Bold and Helvetica, each face fitted to the
game's own font (build_hd_atlases.py, restored from KMRP), and every letter of those
atlases was then redrawn as straight lines, corners and arcs (measure.py, redraw2.py). The
new letters take both steps the same way:

  1. Each is drawn into an HD cell by the same builder, with the same fitted face, width
     factor, weight and small-capital pen as its base letter, on its base letter's cell
     (build_hd_atlases.build, `extra`). Helvetica has every one of them; Bank Gothic has
     few, and the rest are made from its own letters and marks (compose_face.py).
  2. Each cell is redrawn as lines, corners and arcs by measure.py and redraw2.py, as
     run.py redrew the others, at the fonts' scale: 1000 units to the cell's height.

The letters are then added to the finished fonts in fonts/otf without finishing those
again: every existing glyph, hint and kerning pair stays as it is (refinish_check.py found
that finishing a finished font rounds the points skia-pathops left between whole units,
up to half a unit). Each new glyph is rounded to whole units and its overlaps removed, as
finish.py does; hinted by otfautohint for those glyphs only (`-g`), in the font's own
alignment zones; kerned with its base letter's class (kern.py, which measures the plain
letters only, so no existing pair changes).

    python draw_new_letters.py              writes build/fonts/new-letters/otf
    python draw_new_letters.py --check      draws letters the fonts already have the same
                                            way and compares them with the fonts' own
    python draw_new_letters.py --install    also copies the new files into fonts/otf
"""
import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cffsubr
import numpy as np
import pathops
from fontTools.cffLib.specializer import generalizeProgram
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import area  # noqa: E402
import atlasref  # noqa: E402
import build_hd_atlases as B  # noqa: E402
import codepages  # noqa: E402
import compose_face  # noqa: E402
import finish  # noqa: E402
import kern  # noqa: E402
import measure  # noqa: E402
import redraw as R  # noqa: E402
import redraw2 as RD  # noqa: E402
from run import flatten, dense  # noqa: E402

ROOT = HERE.parents[1]
OTF = ROOT / "fonts/otf"
WORK = ROOT / "build/fonts/new-letters"
ORIGINALS = B.ROOT / "build/native-runtime/original-fonts"
FACES = B.ROOT / "build-inputs/local-fonts"
AUTOHINT = finish.AUTOHINT
NEW = codepages.ALL


def drawable(key):
    """The characters of NEW the face of font `key` draws: its own (Bank Gothic's composed
    by compose_face.py), and the capital sharp s from the donor. The HUD font (Console) is
    drawn from geometry, not a face (KMRP tools/hud_font_geometry.py and
    hud_font_international.py), and held ASCII only: every letter of Windows-1252 and of NEW
    the geometry draws."""
    if atlasref.RESREF[key] in B.GEOMETRIC:
        western = bytes(range(128, 256)).decode("cp1252", "ignore")
        return "".join(dict.fromkeys(c for c in western + NEW if c in B.hud_font_geometry.GLYPHS))
    face = B.FACES[atlasref.RESREF[key]]
    path = B.COMPOSED.get(face, FACES / face)
    cmap = TTFont(path).getBestCmap()
    return "".join(c for c in NEW if ord(c) in cmap or c == codepages.CAPITAL_SHARP_S)
# Letters the fonts have, drawn as new letters for --check: a mark above on a capital and
# on a small capital (lower case), a caron, a ring, a cedilla below.
CHECK = "ÁáÉéÓóŠšŽžÅåÇçÜüÑñ"


def draw_cells(key, chars):
    """{character: (coverage, baseline row, cell width)} and the cell's height, drawn by the
    builder for the font file `key` on its atlas (atlasref.RESREF)."""
    out = {}
    report = B.build(ORIGINALS, atlasref.RESREF[key], FACES, WORK / "atlas", B.SCALE, {}, extra=chars, extra_out=out)
    grown = "".join(w for w in report.get("widened", []) if len(w) == 1)
    if grown:
        print(f"{key:12} cells grown for a wide mark: {grown}")
    cells = {ch: (np.asarray(cell, dtype=np.float64) / 255.0, base, width) for ch, (cell, width, base) in out.items()}
    height = next(iter(out.values()))[0].height
    return cells, height


def redrawn(cov, base, cell_h, name):
    """The cell's letter as lines, corners and arcs (measure.py, redraw2.py), in the fonts'
    units (1000 to the cell's height), and how far the redraw's coverage is from the cell's
    (mean over the ink, as run.py reports it)."""
    loops = measure.outlines(cov, base) if cov.max() >= 0.5 else []
    if not loops:
        return None, None
    contours, _ = RD.redraw(loops=loops, name=name)
    pen = RecordingPen()
    R.draw(contours, pen)
    h, w = cov.shape
    cn = area.coverage(flatten(pen.value, 0.25), 0, base * 10, w, h, 0.1)
    ink = (cov > 0.02) | (cn > 0.02)
    k = 100.0 / cell_h                            # 10 units per atlas pixel -> 1000 per cell height
    rec = [(op, tuple((x * k, y * k) for x, y in args)) for op, args in pen.value]
    return rec, float(np.abs(cn - cov)[ink].mean())


def finished_outline(rec):
    """As finish.py makes a glyph: points on whole units, outer contours counter-clockwise,
    overlaps removed (skia-pathops)."""
    rounded = [(op, tuple((round(x), round(y)) for x, y in args)) for op, args in rec]
    areas = finish.signed_area(rounded)
    if areas and areas[int(np.argmax(np.abs(areas)))] < 0:
        rev = RecordingPen()
        RecordingPen.replay(type("R", (), {"value": rounded})(), ReverseContourPen(rev))
        rounded = rev.value
    path = pathops.Path()
    pen = path.getPen()
    for op, args in rounded:
        getattr(pen, op)(*args)
    path.simplify(fix_winding=True, keep_starting_points=True)
    out = RecordingPen()
    path.draw(out)
    # Specks the redraw can leave where two strokes meet (Ў's breve in MenuSmallB, 2026-12-06:
    # a 3 unit hole and two contours of no area, which otfautohint refuses): a contour
    # under an atlas pixel (10 units) both ways is no part of the letter.
    kept, cur = [], []
    for op, args in out.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            pts = [p for _, a in cur for p in a]
            if pts and (max(x for x, _ in pts) - min(x for x, _ in pts) >= 10
                        or max(y for _, y in pts) - min(y for _, y in pts) >= 10):
                kept += cur
            else:
                SPECKS[0] += 1
            cur = []
    return kept


SPECKS = [0]                                      # contours finished_outline dropped


def middle(rec):
    bp = BoundsPen(None)
    RecordingPen.replay(type("R", (), {"value": rec})(), bp)
    return (bp.bounds[0] + bp.bounds[2]) / 2


def outline_gap(a, b):
    pa, pb = dense(flatten(a, 0.5), 0.5), dense(flatten(b, 0.5), 0.5)
    return max(cKDTree(pb).query(pa)[0].max(), cKDTree(pa).query(pb)[0].max())


def add_letters(src: Path, letters: dict, out: Path):
    """The finished font `src` with `letters` ({character: (outline, advance)}) added,
    hinted and kerned; its own glyphs, hints and kerning as they were."""
    font = TTFont(src)
    cffsubr.desubroutinize(font)
    cff = font["CFF "].cff
    top = cff.topDictIndex[0]
    cs = top.CharStrings
    order = list(font.getGlyphOrder())
    cmaps = [t for t in font["cmap"].tables if t.isUnicode()]
    names = []
    y_min, y_max = 0, 0
    for ch, (rec, adv) in letters.items():
        name = finish.glyph_name(ord(ch))
        assert name not in cs.charStrings, name
        pen = T2CharStringPen(round(adv), None)
        RecordingPen.replay(type("R", (), {"value": rec})(), pen)
        cs.charStringsIndex.append(pen.getCharString(private=top.Private, globalSubrs=cff.GlobalSubrs))
        cs.charStrings[name] = len(cs.charStringsIndex) - 1
        top.charset.append(name)
        order.append(name)
        bp = BoundsPen(None)
        RecordingPen.replay(type("R", (), {"value": rec})(), bp)
        b = bp.bounds or (0, 0, 0, 0)
        y_min, y_max = min(y_min, b[1]), max(y_max, b[3])
        font["hmtx"].metrics[name] = (round(adv), math.floor(b[0]))
        for t in cmaps:
            if t.format in (4, 12):
                t.cmap[ord(ch)] = name
        names.append(name)
    font.setGlyphOrder(order)
    os2 = font["OS/2"]
    # Windows clips what reaches beyond the win metrics (finish.py's rule).
    os2.usWinAscent = max(os2.usWinAscent, int(math.ceil(y_max)))
    os2.usWinDescent = max(os2.usWinDescent, int(math.ceil(-y_min)))
    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)
    unhinted = WORK / "unhinted" / src.name
    unhinted.parent.mkdir(parents=True, exist_ok=True)
    font.save(unhinted)
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(AUTOHINT), str(unhinted), "-o", str(out), "-g", ",".join(names)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"otfautohint failed on {src.name}:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    font = TTFont(out)
    cffsubr.subroutinize(font)
    font.save(out)
    if not kern.monospaced(out):
        kern.kern_font(out)
    return names


def without_width(program, private):
    """A Type 2 program without its leading width operand, and the glyph's width: the
    operand plus nominalWidthX, or defaultWidthX where the program has none."""
    first = next(i for i, v in enumerate(program) if isinstance(v, str))
    op, n = program[first], first
    if op in ("hstem", "hstemhm", "vstem", "vstemhm", "hintmask", "cntrmask"):
        has = n % 2 == 1
    elif op == "rmoveto":
        has = n == 3
    elif op in ("hmoveto", "vmoveto"):
        has = n == 2
    elif op == "endchar":
        has = n in (1, 5)
    else:
        has = False
    if has:
        return program[1:], program[0] + private.nominalWidthX
    return program, private.defaultWidthX


def kern_pairs(font):
    """Every kerning pair of the font's GPOS: {(left, right): advance change}."""
    out = {}
    if "GPOS" not in font:
        return out
    order = font.getGlyphOrder()
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for st in lookup.SubTable:
            if st.Format == 1:
                for first, ps in zip(st.Coverage.glyphs, st.PairSet):
                    for r in ps.PairValueRecord:
                        out[(first, r.SecondGlyph)] = r.Value1.XAdvance
            else:
                c1, c2 = st.ClassDef1.classDefs, st.ClassDef2.classDefs
                for g1 in st.Coverage.glyphs:
                    for g2 in order:
                        v = st.Class1Record[c1.get(g1, 0)].Class2Record[c2.get(g2, 0)].Value1
                        if v is not None and v.XAdvance:
                            out.setdefault((g1, g2), v.XAdvance)
    return out


def unchanged(src: Path, out: Path):
    """The glyphs, hints, widths and kerning `src` had, compared with `out`'s."""
    def programs(path):
        f = TTFont(path)
        cffsubr.desubroutinize(f)
        top = f["CFF "].cff.topDictIndex[0]
        progs = {}
        for g in f.getGlyphOrder():
            c = top.CharStrings[g]
            c.decompile()
            # Generalised (one operator per segment): the subroutiniser joins a few
            # neighbours (hlineto then vlineto, rrcurveto then rlineto) into one operator,
            # the same points and hints written shorter. The width is read out as it is
            # (the operand counts from nominalWidthX, which the subroutiniser chooses anew).
            prog, width = without_width(list(c.program), top.Private)
            progs[g] = [width] + generalizeProgram(prog, getNumRegions=lambda _: 1)
        return f, progs
    a, pa = programs(src)
    b, pb = programs(out)
    glyphs = [g for g in pa if pb.get(g) != pa[g] or a["hmtx"].metrics[g] != b["hmtx"].metrics.get(g)]
    ka, kb = kern_pairs(a), kern_pairs(b)
    pairs = [k for k in ka if kb.get(k) != ka[k]]
    return glyphs, pairs, len(kb) - len(ka)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--fonts", nargs="*", default=list(atlasref.RESREF))
    args = parser.parse_args()
    if not compose_face.OUT.is_file() or compose_face.OUT.stat().st_mtime < Path(compose_face.__file__).stat().st_mtime:
        subprocess.run([sys.executable, "-P", str(HERE / "compose_face.py")], check=True)
    for key in args.fonts:
        src = OTF / f"KMRP-OriginalHD-{key}.otf"
        font = TTFont(src)
        cmap, gs = font.getBestCmap(), font.getGlyphSet()
        chars = CHECK if args.check else "".join(c for c in drawable(key) if ord(c) not in cmap)
        cells, cell_h = draw_cells(key, chars)
        letters, quality, missing = {}, [], []
        for ch in chars:
            if ch not in cells:
                missing.append(ch)
                continue
            cov, base, width = cells[ch]
            rec, q = redrawn(cov, base, cell_h, f"uni{ord(ch):04X}")
            if rec is None:
                missing.append(ch)
                continue
            letters[ch] = (finished_outline(rec), width * 1000.0 / cell_h)
            quality.append((q, ch))
        q = sorted(quality, reverse=True)
        if SPECKS[0]:
            print(f"{key:12} specks under a pixel dropped: {SPECKS[0]}")
            SPECKS[0] = 0
        line = (f"{key:12} {len(letters)} letters, redraw against its cell: mean {np.mean([v for v, _ in q]) * 100:.2f}%, "
                f"most {q[0][1]} {q[0][0] * 100:.2f}%" + (f"; not drawn: {''.join(missing)}" if missing else ""))
        if args.check:
            # As placed, and the shape alone (the two ink boxes' middles put together): the
            # original's letters stand where the game's own stand in their slots, a whole
            # atlas pixel or two from their base letter's place in some fonts.
            gaps, shapes = [], []
            for ch, (rec, adv) in letters.items():
                own = RecordingPen()
                gs[cmap[ord(ch)]].draw(own)
                dx = middle(own.value) - middle(rec)
                moved = [(op, tuple((x + dx, y) for x, y in a)) for op, a in rec]
                gaps.append((outline_gap(rec, own.value), ch, adv - font["hmtx"].metrics[cmap[ord(ch)]][0]))
                shapes.append((outline_gap(moved, own.value), ch))
            gaps.sort(reverse=True)
            shapes.sort(reverse=True)
            print(line + "\n    as placed: " + ", ".join(f"{ch} {g:.1f}u (adv {da:+.0f})" for g, ch, da in gaps[:5])
                  + f"; median {np.median([g for g, _, _ in gaps]):.1f}u"
                  + "\n    shape: " + ", ".join(f"{ch} {g:.1f}u" for g, ch in shapes[:5])
                  + f"; median {np.median([g for g, _ in shapes]):.1f}u")
            continue
        out = WORK / "otf" / src.name
        names = add_letters(src, letters, out)
        glyphs, pairs, added_pairs = unchanged(src, out)
        print(line + f"; added {len(names)}; existing glyphs changed {len(glyphs)}, kerning pairs changed "
              f"{len(pairs)}, pairs added {added_pairs}")
        if glyphs or pairs:
            raise SystemExit(f"{src.name}: existing glyphs or pairs changed: {glyphs[:5]} {pairs[:5]}")
        if args.install:
            shutil.copyfile(out, src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
