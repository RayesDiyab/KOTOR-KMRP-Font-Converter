"""finish.py run again on finished fonts gives them back: the check that a font finished
from fonts/otf plus new letters differs from today's only by those letters.

Each file is finished from a copy of itself (finish.finish and kern.kern_font, as
finish.py's main does, written to build/fonts/final only) and compared with the original
table by table, through each table's XML (fontTools), the head table's dates and checksum
left out. A font that comes back different is listed with the tables that differ.

    python refinish_check.py [SOURCE_DIR]     default fonts/otf
"""
import io
import shutil
import sys
from pathlib import Path

from fontTools.misc.xmlWriter import XMLWriter
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import finish  # noqa: E402
import kern  # noqa: E402

ROOT = HERE.parents[1]
COPY = ROOT / "build/fonts/refinish-source"


def table_xml(font, tag):
    buf = io.StringIO()
    w = XMLWriter(buf)
    font[tag].toXML(w, font)
    return buf.getvalue()


def compare(a: Path, b: Path):
    fa, fb = TTFont(a), TTFont(b)
    diff = []
    for tag in sorted(set(fa.keys()) | set(fb.keys())):
        if tag == "GlyphOrder":
            continue
        if tag not in fa or tag not in fb:
            diff.append(f"{tag} (only in one)")
            continue
        if tag == "head":
            ha, hb = fa["head"], fb["head"]
            fields = [k for k in vars(ha) if k not in ("created", "modified", "checkSumAdjustment")]
            if any(getattr(ha, k) != getattr(hb, k) for k in fields):
                diff.append("head")
            continue
        if table_xml(fa, tag) != table_xml(fb, tag):
            diff.append(tag)
    return diff


def main():
    src_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "fonts/otf"
    COPY.mkdir(parents=True, exist_ok=True)
    bad = 0
    for f in sorted(src_dir.glob("*.otf")):
        src = COPY / f.name
        shutil.copyfile(f, src)
        out = finish.finish(src)
        if not kern.monospaced(out):
            kern.kern_font(out)
        diff = compare(f, out)
        bad += bool(diff)
        print(f"{f.name:36} {'same' if not diff else 'differs: ' + ', '.join(diff)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
