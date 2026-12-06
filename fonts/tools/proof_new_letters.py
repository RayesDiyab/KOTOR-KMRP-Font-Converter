"""Proof sheets of the letters draw_new_letters.py adds, one sheet per font (KMRP issue
122): every new Latin letter after its plain letter, the Cyrillic and Greek alphabets, the
signs, then sample lines in the languages of each code page the game's editions use.
Rendered by FreeType through Pillow, black on white.

    python proof_new_letters.py [fonts dir] [output dir]
"""
import sys
import unicodedata
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import codepages  # noqa: E402

FONTS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/fonts/new-letters/otf"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "build/fonts/new-letters/proof"
KEYS = ["Menu", "MenuSmall", "MenuSmallB", "MenuMedium", "MenuLarge",
        "Dialogue", "Descriptions", "Credits", "CreditsBold", "Light", "Console"]
WESTERN = "".join(c for c in bytes(range(160, 256)).decode("cp1252") if c.isalpha())
CYRILLIC = "".join(c for c in codepages.ALL if codepages.script(c) == "cyrillic")
GREEK = "".join(c for c in codepages.ALL if codepages.script(c) == "greek")
SIGNS = "".join(c for c in codepages.ALL if not c.isalpha()) + "  ß ẞ"
SAMPLES = [
    "Français: ÇA, CŒUR, NAÏVE, À L'ÉTÉ  ça, cœur, naïve, à l'été;  Deutsch: GROẞE STRAẞE  große Straße",
    "Polski: ZAŻÓŁĆ GĘŚLĄ JAŹŃ  zażółć gęślą jaźń;  Magyar: ÁRVÍZTŰRŐ  árvíztűrő",
    "Čeština: PŘÍLIŠ ŽLUŤOUČKÝ KŮŇ  příliš žluťoučký kůň úpěl ďábelské ódy",
    "Türkçe: IĞDIR, İSTANBUL, ŞİŞLİ  ığdır, istanbul, şişli;  Română: ŞTIINŢĂ  ştiinţă",
    "Latviešu: ĢĒRBONIS ĶĒNIŅŠ ĻOTI  ģērbonis ķēniņš ļoti;  Lietuvių: ĄŽUOLĖLIS ąžuolėlis",
    "Русский: СЪЕШЬ ЖЕ ЕЩЁ ЭТИХ МЯГКИХ БУЛОК  съешь же ещё этих мягких французских булок, да выпей чаю",
    "Українська: ЧУЄШ ЇХ, ДОЦЮ, ГА?  чуєш їх, доцю, га? Кумедна ж ти, прощайся без ґольфів!",
    "Српски: ЉУБАЗНИ ФЕЊЕРЏИЈА  љубазни фењерџија чађавог лица хоће да ми покаже штос.",
    "Македонски: ЅИДАРСКИ ПЕЈЗАЖ  ѕидарски пејзаж: шугав билмез со чудење џвака ќофте и кељ на туѓ цех.",
    "Беларуская: У ІЎІ ХУДЫ ЖВАВЫ ЧОРТ  у Іўі худы жвавы чорт у зялёнай камізэльцы",
    "Ελληνικά: ΞΕΣΚΕΠΑΖΩ ΤΗΝ ΨΥΧΟΦΘΟΡΑ ΒΔΕΛΥΓΜΙΑ  ξεσκεπάζω την ψυχοφθόρα βδελυγμία",
    "Ελληνικά: Άρης, Έλενα, Ήλιος, Ίων, Όλγα, Ύδρα, Ώρα;  ΐ ΰ ϊ ϋ ά έ ή ί ό ύ ώ ς",
    "№ 42 ― 1 234,50 €",
]
SIZE = 44
WIDTH = 2600


def latin_groups():
    """Each new Latin letter after its plain letter: A Ā Ă Ą ..."""
    out, last = [], None
    latin = [c for c in codepages.ALL if codepages.script(c) == "latin" and c.isalpha()]
    first = lambda c: unicodedata.normalize("NFD", c)[0]
    for ch in sorted(latin, key=lambda c: (first(c).upper(), first(c).islower())):   # stable: page order within
        base = first(ch)
        if base != last:
            out.append(" " + base)
            last = base
        out.append(ch)
    return [g for g in "".join(out).split(" ") if g]


def wrap(draw, words, font, sep="   "):
    lines, cur = [], ""
    for w in words:
        trial = (cur + sep + w) if cur else w
        if draw.textlength(trial, font=font) > WIDTH - 60 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    return lines + [cur]


def sheet(key):
    path = FONTS / f"KMRP-OriginalHD-{key}.otf"
    size = SIZE * (2 if key == "Console" else 1)
    font = ImageFont.truetype(str(path), size)
    small = ImageFont.truetype(str(path), round(size * 0.72))
    cmap = TTFont(path).getBestCmap()
    wanted = codepages.ALL + (WESTERN if key == "Console" else "")
    missing = "".join(c for c in dict.fromkeys(wanted) if ord(c) not in cmap)
    label = ImageFont.truetype("arial.ttf", 22)
    tmp = ImageDraw.Draw(Image.new("L", (1, 1)))
    blocks = []
    if key == "Console":
        blocks.append(("Windows-1252", wrap(tmp, list(WESTERN), font, " "), font))
    blocks += [("Latin", wrap(tmp, latin_groups(), font), font),
               ("Cyrillic", wrap(tmp, [CYRILLIC[i:i + 8] for i in range(0, len(CYRILLIC), 8)], font, " "), font),
               ("Greek", wrap(tmp, [GREEK[i:i + 8] for i in range(0, len(GREEK), 8)], font, " "), font),
               ("Signs", [SIGNS], font),
               ("Samples", [l for s in SAMPLES for l in wrap(tmp, s.split(" "), small, " ")], small)]
    line = lambda f: round(f.size * 1.55)
    height = 50 + sum(34 + len(lines) * line(f) + 10 for _, lines, f in blocks)
    img = Image.new("L", (WIDTH, height), 255)
    d = ImageDraw.Draw(img)
    d.text((24, 12), f"KMRP-OriginalHD-{key}" + (f"   (lacks: {missing})" if missing else "   (all letters)"),
           font=label, fill=90)
    y = 50
    for title, lines, f in blocks:
        d.line([(0, y), (WIDTH, y)], fill=190)
        d.text((24, y + 6), title, font=label, fill=130)
        y += 34
        for text in lines:
            d.text((30, y + 4), text, font=f, fill=0)
            y += line(f)
        y += 10
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"proof-{key}.png"
    img.save(out)
    return out, missing


def main():
    for key in KEYS:
        out, missing = sheet(key)
        print(out, "lacks:", missing or "nothing")


if __name__ == "__main__":
    main()
