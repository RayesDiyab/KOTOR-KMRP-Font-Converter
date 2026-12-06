"""The characters the KMRP Original HD fonts hold beyond Windows-1252 (KMRP issue 122): every
character of the other Windows code pages a KOTOR edition's text can be written in, and
the capital sharp s.

The game reads its text one byte at a time through a 256-slot font atlas, so an edition
shows the letters of one code page: Windows-1250 (Central Europe: Polish, Czech, Slovak,
Hungarian, Romanian, Croatian, Slovene), 1251 (Cyrillic: Russian, Ukrainian, Belarusian,
Bulgarian, Serbian, Macedonian), 1253 (Greek), 1254 (Turkish) and 1257 (Baltic: Latvian,
Lithuanian, Estonian). The fonts hold all of them, so KMRP can build each code page's
atlas from one set of letters.
"""
import unicodedata

PAGES = ("cp1250", "cp1251", "cp1253", "cp1254", "cp1257")


def page(cp: str) -> list[str]:
    """The printable characters of a code page's bytes 0x20 to 0xFF."""
    out = []
    for b in range(0x20, 0x100):
        try:
            ch = bytes([b]).decode(cp)
        except UnicodeDecodeError:
            continue
        if ch.isprintable():
            out.append(ch)
    return out


WESTERN = set(page("cp1252"))
# The capital sharp s: in no code page the game can show, but German capitals have used it
# since 2017, and the fonts serve beyond the game.
CAPITAL_SHARP_S = "ẞ"


def beyond_1252() -> str:
    """Every character of PAGES not in Windows-1252, once, in code page order, then ẞ."""
    seen = []
    for cp in PAGES:
        for ch in page(cp):
            if ch not in WESTERN and ch not in seen:
                seen.append(ch)
    return "".join(seen) + CAPITAL_SHARP_S


ALL = beyond_1252()


# Cyrillic and Greek letters that are a Latin letter's shape (2026-12-06):
# build_hd_atlases.py draws them on its cell, so they stand and space exactly as it does
# and an O-shape is round or square as the O is; kern.py kerns them in its class.
TWIN = dict(zip("\u0410\u0412\u0415\u0405\u0406\u0408\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425"
                "\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0455\u0456\u0458"
                "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7\u03bf",
                "ABESIJKMHOPCTXaeopcxysijABEZHIKMNOPTYXo"))


def script(ch: str) -> str:
    """latin, cyrillic, greek or other, from the character's Unicode name."""
    name = unicodedata.name(ch, "")
    for s in ("LATIN", "CYRILLIC", "GREEK"):
        if name.startswith(s):
            return s.lower()
    return "other"


if __name__ == "__main__":
    for s in ("latin", "cyrillic", "greek", "other"):
        part = "".join(c for c in ALL if script(c) == s)
        print(f"{s:9} {len(part):3} {part}")
    print(f"all       {len(ALL)}")
