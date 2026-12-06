// KMRP Font Converter: the code page the game's text is in (KMRP issue 122, 2026-12-06).
//
// The game draws text byte by byte, each byte a place in a font's atlas, and a translation's
// dialog.tlk is in the single-byte code page of its language: Polish in Windows-1250, a
// Russian translation in Windows-1251, and so on. The fonts are made for the code page of
// the game they are written for, read from that game's dialog.tlk by KMRP's own rules
// (KMRP's tools/kmrp_codepage.py, which says why each holds, and K1CodePage.h, the module's
// copy): languages 1 to 4 Windows-1252 and 5 Windows-1250; 128 and up a two-byte code page,
// which no atlas of 256 places can draw; otherwise the text's letters scored for each code
// page. data/codepages.txt (make_data.py, from KMRP's tools/kmrp_codepage.py) holds each
// code page's 256 characters and the letter classes the scoring reads.

use std::path::Path;
use std::sync::OnceLock;

/// Windows-1252, the English, French, German, Italian and Spanish game's.
pub const WESTERN: u16 = 1252;

pub struct Page {
    pub number: u16,
    /// A script whose words are its own letters alone (Cyrillic, Greek).
    pub own_words: bool,
    /// Each byte's character, 0 for none.
    pub chars: [u32; 256],
    /// Each byte's letter class: 0 none, 1 small and 2 capital of the code page's languages,
    /// 3 and 4 any other small and capital.
    pub classes: [u8; 256],
}

struct Table {
    pages: Vec<Page>,
    min_letters: u64,
}

fn table() -> &'static Table {
    static TABLE: OnceLock<Table> = OnceLock::new();
    TABLE.get_or_init(|| parse(include_str!("../data/codepages.txt")))
}

fn parse(text: &str) -> Table {
    let mut pages: Vec<Page> = Vec::new();
    let mut min_letters = 50;
    for line in text.lines() {
        let line = line.trim_end_matches('\r');
        if let Some(rest) = line.strip_prefix("page ") {
            let mut parts = rest.split(' ');
            let number = parts.next().and_then(|s| s.parse().ok()).unwrap_or(0);
            let own_words = parts.any(|p| p == "ownwords");
            pages.push(Page { number, own_words, chars: [0; 256], classes: [0; 256] });
        } else if let Some(rest) = line.strip_prefix("  chars ") {
            if let Some(page) = pages.last_mut() {
                for (i, c) in rest.split(' ').take(256).enumerate() {
                    page.chars[i] = u32::from_str_radix(c, 16).unwrap_or(0);
                }
            }
        } else if let Some(rest) = line.strip_prefix("  classes ") {
            if let Some(page) = pages.last_mut() {
                for (i, c) in rest.bytes().take(256).enumerate() {
                    page.classes[i] = c.saturating_sub(b'0');
                }
            }
        } else if let Some(rest) = line.strip_prefix("minletters ") {
            min_letters = rest.parse().unwrap_or(50);
        }
    }
    Table { pages, min_letters }
}

/// The code page's table; Windows-1252's for one there is none for (a two-byte one).
pub fn page(number: u16) -> &'static Page {
    let pages = &table().pages;
    pages.iter().find(|p| p.number == number).or_else(|| pages.iter().find(|p| p.number == WESTERN)).expect("data/codepages.txt has Windows-1252")
}

/// The character byte `index` is in code page `number`, None for none.
pub fn character(number: u16, index: usize) -> Option<u32> {
    match page(number).chars.get(index) {
        Some(&c) if c != 0 => Some(c),
        _ => None,
    }
}

/// The code pages there are, in the order ties go.
pub fn numbers() -> Vec<u16> {
    table().pages.iter().map(|p| p.number).collect()
}

/// What the player is told the letters are.
pub fn name(number: u16) -> &'static str {
    match number {
        1250 => "Central European (Windows-1250)",
        1251 => "Cyrillic (Windows-1251)",
        1253 => "Greek (Windows-1253)",
        1254 => "Turkish (Windows-1254)",
        1257 => "Baltic (Windows-1257)",
        0 => "a two-byte code page, so Western (Windows-1252)",
        _ => "Western (Windows-1252)",
    }
}

fn u32_at(data: &[u8], at: usize) -> u32 {
    u32::from_le_bytes([data[at], data[at + 1], data[at + 2], data[at + 3]])
}

/// The code page of a dialog.tlk's text: 1250, 1251, 1252, 1253, 1254 or 1257; 0 for a
/// two-byte one. Anything that is not a dialog.tlk is Windows-1252.
pub fn detect(tlk: &[u8]) -> u16 {
    if tlk.len() < 20 || &tlk[..8] != b"TLK V3.0" {
        return WESTERN;
    }
    let language = u32_at(tlk, 8);
    let text_at = u32_at(tlk, 16) as usize;
    match language {
        1..=4 => return WESTERN,
        5 => return 1250,
        128.. => return 0,
        _ => {}
    }
    let pages = &table().pages;
    let mut score = vec![0i64; pages.len()];
    let mut letters = 0u64;
    let ascii_letter = |b: u8| b.is_ascii_alphabetic();
    let mut previous = 0u8;
    for &byte in tlk.get(text_at..).unwrap_or(&[]) {
        // A script's letter and an ASCII letter side by side, either way round.
        let mixed = if ascii_letter(previous) { byte } else if ascii_letter(byte) { previous } else { 0 };
        if mixed >= 0x80 {
            for (p, page) in pages.iter().enumerate() {
                if page.own_words && matches!(page.classes[mixed as usize], 1 | 2) {
                    score[p] -= 2;
                }
            }
        }
        // A capital right after a small letter, one of the two from 0x80 up.
        if byte >= 0x80 || previous >= 0x80 {
            for (p, page) in pages.iter().enumerate() {
                if matches!(page.classes[byte as usize], 2 | 4) && matches!(page.classes[previous as usize], 1 | 3) {
                    score[p] -= 2;
                }
            }
        }
        if byte >= 0x80 {
            let mut any = false;
            for (p, page) in pages.iter().enumerate() {
                match page.classes[byte as usize] {
                    0 => {}
                    1 | 2 => {
                        any = true;
                        score[p] += 1;
                    }
                    _ => {
                        any = true;
                        score[p] -= 1;
                    }
                }
            }
            letters += any as u64;
        }
        previous = byte;
    }
    // The highest; a tie keeps the earlier.
    let mut best = 0;
    for p in 1..pages.len() {
        if score[p] > score[best] {
            best = p;
        }
    }
    if letters < table().min_letters || score[best] <= 0 {
        WESTERN
    } else {
        pages[best].number
    }
}

/// The code page of the game the fonts go to: its dialog.tlk beside the Override folder they
/// are written into, or in the folder itself. Windows-1252 where there is no game.
pub fn of_game(output: &Path) -> u16 {
    for game in [output.parent(), Some(output)].into_iter().flatten() {
        if let Ok(data) = std::fs::read(game.join("dialog.tlk")) {
            return detect(&data);
        }
    }
    WESTERN
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A dialog.tlk of `text` in `number`, twenty times over, as Test-CodePage.py makes them.
    fn tlk(text: &str, number: u16, language: u32) -> Vec<u8> {
        let page = page(number);
        let mut body = Vec::new();
        for _ in 0..20 {
            for c in text.chars() {
                let byte = (0..256).find(|&b| page.chars[b] == c as u32).unwrap_or_else(|| panic!("{c} not in {number}"));
                body.push(byte as u8);
            }
            body.push(0);
        }
        let mut out = b"TLK V3.0".to_vec();
        out.extend(language.to_le_bytes());
        out.extend(1u32.to_le_bytes());
        out.extend(60u32.to_le_bytes());
        out.extend([0u8; 40]);
        out.extend(body);
        out
    }

    #[test]
    fn tables() {
        assert_eq!(numbers(), vec![1252, 1254, 1250, 1257, 1251, 1253]);
        assert_eq!(character(1252, 0x41), Some(0x41));
        assert_eq!(character(1252, 0x80), Some(0x20AC));
        assert_eq!(character(1252, 0x81), None);
        assert_eq!(character(1252, 0x7F), None);
        assert_eq!(character(1252, 0x92), Some(0x2019));
        assert_eq!(character(1251, 0xC0), Some(0x0410));
        assert_eq!(character(1250, 0xB3), Some(0x0142));
        assert_eq!(character(1253, 0xC1), Some(0x0391));
        assert_eq!(character(1254, 0xFD), Some(0x0131));
        assert_eq!(character(1257, 0xE0), Some(0x0105));
        assert_eq!(character(0, 0xC0), Some(0xC0));
    }

    #[test]
    fn languages_read() {
        let samples: [(&str, u16, u32); 9] = [
            ("Ça ne sera pas facile. Où est le vaisseau ? Les Siths ont été vaincus, mais à quel prix ? Noël approche, la forêt est pleine de bêtes.", 1252, 0),
            ("¿Qué quieres de mí? ¡Señor, la nave está aquí! Después de la batalla, los Jedi están débiles. Mañana iremos a la ciudad.", 1252, 0),
            ("Zażółć gęślą jaźń. Gdzie jest statek? Musimy się spieszyć, zanim Sithowie nas znajdą. Źródło mocy leży głęboko.", 1250, 0),
            ("Příliš žluťoučký kůň úpěl ďábelské ódy. Kde je loď? Musíme spěchat, než nás Sithové najdou. Řekni mi pravdu.", 1250, 0),
            ("Съешь же ещё этих мягких французских булок, да выпей чаю. Где корабль? Мы должны спешить, пока ситхи нас не нашли.", 1251, 0),
            ("Ξεσκεπάζω την ψυχοφθόρα βδελυγμία. Πού είναι το σκάφος; Πρέπει να βιαστούμε πριν μας βρουν οι Σιθ. Άκουσέ με.", 1253, 0),
            ("Gemi nerede? Sith'ler bizi bulmadan önce acele etmeliyiz. Iğdır'dan geliyorum. İstanbul çok uzakta. Şimdi gitmeliyiz.", 1254, 0),
            ("Kur ir kuģis? Mums jāsteidzas, pirms siti mūs atrod. Ģērbonis un ķēniņš. Ļoti labi. Šodien iesim uz pilsētu.", 1257, 0),
            ("The Republic needs you. Where are you going?", 1252, 0),
        ];
        for (text, number, language) in samples {
            assert_eq!(detect(&tlk(text, number, language)), number, "{text}");
        }
        assert_eq!(detect(&tlk("Zażółć gęślą jaźń.", 1250, 5)), 1250);
        assert_eq!(detect(&tlk("Ça va.", 1252, 1)), 1252);
        let mut korean = tlk("abc", 1252, 128);
        korean.extend([0xB0, 0xA1]);
        assert_eq!(detect(&korean), 0);
        assert_eq!(detect(b"not a tlk"), 1252);
    }
}
