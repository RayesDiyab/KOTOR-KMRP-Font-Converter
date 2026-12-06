// KMRP Font Converter: a font face to the game's font atlases.
//
// The rules are KMRP's tools/build_font_from_ttf.py's, measured from the game's own atlases;
// read that file's notes before changing any of them:
//
//   * A slot is a byte of the game's text in its code page: Windows-1252, or the one the
//     game's dialog.tlk is in (codepage.rs, since 2026-12-06). Control codes and the bytes
//     the code page leaves undefined are blank.
//   * The engine draws one texel per pixel; `texturewidth * 100` is the atlas's width.
//   * A glyph's cell is its advance and nothing outside it is drawn, so a glyph whose ink
//     reaches past its advance gets a wider cell and is moved right inside it.
//   * No slot is zero wide: the game's word wrap loops until it runs out of memory on a
//     zero-wide glyph. A slot the face has no letter for keeps the width of KMRP's HD
//     Original font's glyph there.
//   * 4 pixels between glyphs, so filtering never reaches the next row's ink.
//
// For KMRP the atlases are made at the HD Original font's size, six times the original
// fonts', from its TXI headers: the same heights, baselines and spacing, so text keeps its
// place and size in every interface, and KMRP fits them to the size it draws them at. For
// the original game they are made at the original fonts' own size, a sixth of that: the
// TXI's heights and spacing divided by six (every one divides exactly: 10, 12, 14, 16, 19
// and 32 pixels), and each letter hinted by the font's own instructions, so the small
// letters are crisp. The game draws them one texel to one pixel as it draws its own.
//
// Ported from Atlas.cs on 2026-11-09; the KMRP version's arithmetic is unchanged. For the
// original game the hinted letters were drawn by Windows (DirectWrite, GDI classic); they
// are now hinted by skrifa and filled by the rasteriser below (font.rs).

use std::collections::HashMap;
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

use crate::codepage;
use crate::font::{Contours, FontError, LoadedFace, P};

/// One of the game's fonts as KMRP's HD Original draws it.
#[derive(Clone, Debug, Default)]
pub struct Reference {
    pub resref: String,
    pub atlas_width: i32,
    pub header: Vec<String>,
    pub widths: Vec<i32>,
    /// Each slot's width in the HD Original font's TXI for another code page (KMRP's
    /// assets/hd-original-fonts/cpNNNN, since 2026-12-06): the code page and the widths.
    pub page_widths: Vec<(u16, Vec<i32>)>,
    /// The original game's own font of this name (data/originals.txt, since 2026-11-09):
    /// its atlas width and its TXI header as written; 0 and empty where not known.
    pub original_atlas: i32,
    pub original_header: Vec<String>,
}

/// The 17 fonts' measurements: KMRP's HD Original (references.txt) and the original
/// game's own (originals.txt).
pub fn references(hd: &str, originals: &str) -> HashMap<String, Reference> {
    let mut all = Reference::parse(hd);
    for (name, game) in Reference::parse(originals) {
        if let Some(r) = all.get_mut(&name) {
            r.original_atlas = game.atlas_width;
            r.original_header = game.header;
        }
    }
    all
}

/// A field of a TXI header given as lines ("key value"), the key in any case.
fn header_field(header: &[String], name: &str) -> Option<f64> {
    header.iter().find_map(|line| {
        let mut parts = line.split_whitespace();
        if parts.next()?.eq_ignore_ascii_case(name) {
            parts.next()?.parse().ok()
        } else {
            None
        }
    })
}

impl Reference {
    pub fn field(&self, name: &str) -> f64 {
        for line in &self.header {
            let mut parts = line.split(' ');
            if parts.next() == Some(name) {
                if let Some(v) = parts.next() {
                    return v.parse().unwrap_or(0.0);
                }
            }
        }
        0.0
    }

    /// The widths a slot keeps when the face has no letter for it, in code page `page`.
    pub fn widths_in(&self, page: u16) -> &[i32] {
        self.page_widths.iter().find(|(p, _)| *p == page).map(|(_, w)| w.as_slice()).unwrap_or(&self.widths)
    }

    pub fn num_chars(&self) -> usize {
        self.field("numchars") as usize
    }

    pub fn glyph_height(&self) -> i32 {
        round(self.field("fontheight") * 100.0) as i32
    }

    /// references.txt, made by make_data.py.
    pub fn parse(text: &str) -> HashMap<String, Reference> {
        let mut all = HashMap::new();
        let mut current: Option<Reference> = None;
        for raw in text.split('\n') {
            let line = raw.trim_end_matches('\r');
            if let Some(rest) = line.strip_prefix("font ") {
                if let Some(done) = current.take() {
                    all.insert(done.resref.clone(), done);
                }
                let mut parts = rest.split(' ');
                let resref = parts.next().unwrap_or("").to_string();
                let atlas_width = parts.next().and_then(|s| s.parse().ok()).unwrap_or(0);
                current = Some(Reference { resref, atlas_width, ..Default::default() });
            } else if let Some(rest) = line.strip_prefix("  widths ") {
                if let Some(c) = current.as_mut() {
                    c.widths = rest.split(' ').filter_map(|s| s.parse().ok()).collect();
                }
            } else if let Some(rest) = line.strip_prefix("  pagewidths ") {
                if let Some(c) = current.as_mut() {
                    let mut parts = rest.split(' ');
                    if let Some(page) = parts.next().and_then(|s| s.parse().ok()) {
                        c.page_widths.push((page, parts.filter_map(|s| s.parse().ok()).collect()));
                    }
                }
            } else if line.starts_with("  ") {
                if let Some(c) = current.as_mut() {
                    c.header.push(line.trim().to_string());
                }
            }
        }
        if let Some(done) = current.take() {
            all.insert(done.resref.clone(), done);
        }
        all
    }
}

/// Who the fonts are made for: KMRP, which sizes them, or the original game.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Target {
    Kmrp,
    Original,
}

pub const PADDING: i32 = 4;
/// The original fonts are a sixth of KMRP's HD size.
pub const ORIGINAL_DIVISOR: i32 = 6;
/// The largest atlas written: KMRP's own largest (dialogfont32x32 at six times). A font that
/// needs more is refused rather than written as a picture of a gigabyte or more (audit F4).
pub const MAX_SIZE: i32 = 4096;
/// How much wider, in the original game's pixels, each hinted letter is made: its strokes
/// thicker sideways and its advance as much longer (2026-11-09, the maintainer: "I would
/// prefer if it was like slightly wider instead of slightly narrower" than Windows' drawing
/// of the C# program). Chosen from 0.25, 0.3, 0.35, 0.4 and 0.6 against that drawing.
pub const ORIGINAL_WIDEN: f32 = 0.3;

/// Rounds half to even, as .NET's Math.Round, so the arithmetic is the C# program's.
pub fn round(v: f64) -> f64 {
    let r = v.round();
    if (v - v.trunc()).abs() == 0.5 {
        2.0 * (v / 2.0).round()
    } else {
        r
    }
}

fn roundf(v: f32) -> f32 {
    round(v as f64) as f32
}

/// The character slot `index` holds in code page `page`, or None for a blank one.
pub fn slot_character(index: usize, page: u16) -> Option<u32> {
    if index < 0x20 || index == 0x7F || index > 0xFF {
        return None;
    }
    codepage::character(page, index)
}

/// The glyph a face draws in a slot: its own, a space for a missing no-break space, a hyphen
/// for a missing soft hyphen; 0 when it has none.
pub fn slot_glyph(face: &LoadedFace, character: u32) -> u16 {
    let mut glyph = face.glyph(character);
    if glyph == 0 && character == 0xA0 {
        glyph = face.glyph(' ' as u32);
    }
    if glyph == 0 && character == 0xAD {
        glyph = face.glyph('-' as u32);
    }
    glyph
}

/// The letters A to Z and a to z the face has no glyph for. A font missing them would turn
/// the game's text invisible (audit F5), so it is not taken.
pub fn missing_basic_latin(face: &LoadedFace) -> String {
    ('A'..='Z').chain('a'..='z').filter(|&c| face.glyph(c as u32) == 0).collect()
}

/// The letters of the game's text, in code page `page`, the face has no glyph for.
pub fn missing(face: &LoadedFace, page: u16) -> Vec<char> {
    (0x20..0x100)
        .filter_map(|i| slot_character(i, page))
        .filter(|&c| slot_glyph(face, c) == 0)
        .filter_map(char::from_u32)
        .collect()
}

/// What the glyph box holds, in design units above and below the baseline: the face's
/// ascent and descent, or more where a letter of the game's text reaches further (a caron
/// over a capital often does), so no letter is cut off. The letters of code page `page`.
pub fn glyph_box(face: &LoadedFace, page: u16) -> (f32, f32) {
    let mut cache = face.box_cache.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(&(_, b)) = cache.iter().find(|(p, _)| *p == page) {
        return b;
    }
    let found = {
        let (mut up, mut down) = (face.ascent as f32, face.descent as f32);
        for i in 0x20..0x100 {
            let Some(c) = slot_character(i, page) else { continue };
            let glyph = slot_glyph(face, c);
            if glyph == 0 {
                continue;
            }
            for contour in face.outline(glyph, face.units_per_em as f32) {
                for p in contour {
                    up = up.max(-p.y);
                    down = down.max(p.y);
                }
            }
        }
        (up, down)
    };
    cache.push((page, found));
    found
}

/// Fonts the game draws with a black ring round every letter, and its width at the atlas's
/// size: fnt_console, the HUD's numbers, one original pixel (six at the HD size), as KMRP's
/// tools/build_hd_original_fonts.py (OUTLINED) gives KMRP's own.
pub fn outlined(resref: &str) -> Option<f32> {
    if resref == "fnt_console" {
        Some(6.0)
    } else {
        None
    }
}

/// A letter drawn hinted, in a box relative to its pen on the baseline (y down).
struct Ink {
    coverage: Vec<u8>,
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
}

/// The outline made `strength` pixels wider, its strokes thicker sideways only, as FreeType's
/// FT_Outline_EmboldenXY does with no vertical strength: every edge moves out by half the
/// strength along its normal's horizontal part, each point by the miter of its two edges
/// (capped, so a sharp corner does not spike); then the whole is moved right by half, so the
/// left side bearing stays and the right grows by the strength.
pub fn embolden_x(contours: &Contours, strength: f32) -> Contours {
    let area: f32 = contours
        .iter()
        .map(|c| (0..c.len()).map(|i| { let (a, b) = (c[i], c[(i + 1) % c.len()]); a.x * b.y - b.x * a.y }).sum::<f32>())
        .sum();
    let outward = if area >= 0.0 { 1.0 } else { -1.0 };
    let half = strength / 2.0;
    let normal = |a: P, b: P| -> Option<(f32, f32)> {
        let (dx, dy) = (b.x - a.x, b.y - a.y);
        let len = (dx * dx + dy * dy).sqrt();
        if len < 1e-6 { None } else { Some((outward * dy / len, -outward * dx / len)) }
    };
    contours
        .iter()
        .map(|c| {
            let n = c.len();
            (0..n)
                .map(|i| {
                    let p = c[i];
                    // The nearest distinct neighbours, for points the flattening repeated.
                    let prev = (1..n).map(|k| c[(i + n - k) % n]).find(|q| (q.x - p.x).abs() + (q.y - p.y).abs() > 1e-6);
                    let next = (1..n).map(|k| c[(i + k) % n]).find(|q| (q.x - p.x).abs() + (q.y - p.y).abs() > 1e-6);
                    let (Some(prev), Some(next)) = (prev, next) else { return P { x: p.x + half, y: p.y } };
                    let (Some(n1), Some(n2)) = (normal(prev, p), normal(p, next)) else { return P { x: p.x + half, y: p.y } };
                    let d = 1.0 + n1.0 * n2.0 + n1.1 * n2.1;
                    let mx = if d > 0.25 { (n1.0 + n2.0) / d } else { (n1.0 + n2.0) / 0.25 };
                    P { x: p.x + half + half * mx.clamp(-2.0, 2.0), y: p.y }
                })
                .collect()
        })
        .collect()
}

/// The hinted outline filled in the whole pixels round its ink; None when it has no ink.
fn hinted_ink(contours: &Contours) -> Option<Ink> {
    let (mut min_x, mut min_y, mut max_x, mut max_y) = (f32::MAX, f32::MAX, f32::MIN, f32::MIN);
    for p in contours.iter().flatten() {
        min_x = min_x.min(p.x);
        max_x = max_x.max(p.x);
        min_y = min_y.min(p.y);
        max_y = max_y.max(p.y);
    }
    if min_x > max_x || min_y > max_y {
        return None;
    }
    let (left, top) = (min_x.floor() as i32, min_y.floor() as i32);
    let (right, bottom) = (max_x.ceil() as i32, max_y.ceil() as i32);
    let (w, h) = (right - left, bottom - top);
    if w <= 0 || h <= 0 {
        return None;
    }
    if w as i64 * h as i64 > 1 << 22 {
        return None;
    }
    let coverage = fill(contours, w as usize, h as usize, -left as f32, -top as f32);
    if coverage.iter().all(|&v| v == 0) {
        return None;
    }
    Some(Ink { coverage, left, top, right, bottom })
}

/// The atlas and TXI for one font, written into `folder`, its slots the letters of code page
/// `page` (codepage.rs).
pub fn write(face: &LoadedFace, reference: &Reference, folder: &Path, target: Target, page: u16) -> Result<(), FontError> {
    let original = target == Target::Original;
    let divisor = if original { ORIGINAL_DIVISOR } else { 1 };
    // For the original game, its own font's header where data/originals.txt has it (the
    // heights are the HD font's divided by six either way: the test checks they agree).
    let game = original && !reference.original_header.is_empty();
    let height = match header_field(&reference.original_header, "fontheight") {
        Some(h) if game => round(h * 100.0) as i32,
        _ => round(reference.glyph_height() as f64 / divisor as f64) as i32,
    };
    let count = match header_field(&reference.original_header, "numchars") {
        Some(n) if game => n as usize,
        _ => reference.num_chars(),
    };
    let ring = outlined(&reference.resref);
    let ring_width = ring.unwrap_or(0.0) / divisor as f32;
    // An outlined font's letter is drawn its ring's width smaller on every side, so the
    // letter and its ring together are the size the plain letter would be, as the game's own
    // HUD letters hold their outline inside their cell (2026-11-09, the maintainer: "make it
    // 2 pixels smaller to account for the black border"). Until then the letter was drawn
    // full size and its cell made 2 ring widths wider, and the ring cut at the box's top
    // and bottom.
    let inset = if ring.is_some() { ring_width.ceil() } else { 0.0 };
    let (top, bottom) = glyph_box(face, page);
    // The plain letter's scale, which gives the advances...
    let scale = height as f32 / (top + bottom).max(1.0);
    // ...and the scale the letter is drawn at, inside its ring.
    let drawn = (height as f32 - 2.0 * inset).max(1.0) / (top + bottom).max(1.0);
    let em = face.units_per_em as f32 * drawn;
    let ascent = inset + top * drawn;
    // The original game's letters stand on a whole pixel, where hinting puts them.
    let baseline = roundf(ascent) as i32;
    let ring_room = (2.0 * inset) as i32;

    let mut widths = vec![0i32; count];
    let mut offsets = vec![0f32; count];
    let mut outlines: Vec<Option<Contours>> = vec![None; count];
    let mut hinted: Vec<Option<Ink>> = (0..count).map(|_| None).collect();
    let mut hinter = if original { face.hinter(em) } else { None };
    let mut i = 0;
    while i < count {
        let glyph = slot_character(i, page).map(|c| slot_glyph(face, c)).unwrap_or(0);
        let mut advance = 0;
        if glyph != 0 {
            // The original game's letters a little wider and fuller than the outline (section
            // 9 of docs/font-converter.md), their advance with them.
            let widen = if original { ORIGINAL_WIDEN } else { 0.0 };
            advance = roundf(face.advance(glyph) as f32 * scale + widen) as i32;
            if let Some(h) = hinter.as_ref() {
                match face.hinted_outline(glyph, h) {
                    Ok(contours) => {
                        let contours = embolden_x(&contours, widen);
                        if let Some(ink) = hinted_ink(&contours) {
                            let left = ink.left.min(0);
                            advance = advance.max(ink.right - left + ring_room);
                            offsets[i] = -left as f32 + inset;
                            hinted[i] = Some(ink);
                        }
                    }
                    // Where the font's hints cannot be run, every letter is drawn unhinted
                    // instead, so the set is one style.
                    Err(_) => {
                        hinter = None;
                        hinted.iter_mut().for_each(|h| *h = None);
                        offsets.iter_mut().for_each(|o| *o = 0.0);
                        widths.iter_mut().for_each(|w| *w = 0);
                        i = 0;
                        continue;
                    }
                }
            } else {
                let outline = face.outline(glyph, em);
                // (for KMRP, widen is 0 and the outline is the font's, as before)
                let outline = if widen > 0.0 { embolden_x(&outline, widen) } else { outline };
                let (mut min_x, mut max_x) = (f32::MAX, f32::MIN);
                for p in outline.iter().flatten() {
                    min_x = min_x.min(p.x);
                    max_x = max_x.max(p.x);
                }
                if min_x <= max_x {
                    let left = min_x.min(0.0);
                    let right = max_x - left + 2.0 * inset;
                    if right > advance as f32 {
                        advance = right.ceil() as i32;
                    }
                    offsets[i] = -left + inset;
                    outlines[i] = Some(outline);
                }
            }
        }
        if advance <= 0 {
            advance = 1.max(match reference.widths_in(page).get(i) {
                Some(&w) => round(w as f64 / divisor as f64) as i32,
                None => height / 3,
            });
        }
        if advance > MAX_SIZE {
            return Err(FontError("A letter of this font is too wide for the game's fonts.".into()));
        }
        widths[i] = advance;
        i += 1;
    }

    // Powers of two: the original game's own atlases are, and older drivers want them.
    // For KMRP, the atlas is KMRP 1.6's own HD font's size (2026-11-09, the maintainer: "the
    // font converter needs to give the exact size font files for kmrp that kmrp 1.6 currently
    // uses"): the letters in slot order where they fit, as before; else packed tighter
    // (pack_tight); a larger atlas only when even that does not fit. For the original game
    // the same, from the game's own font's size (since 2026-11-09; until then from 64,
    // doubled), with one more step before a larger atlas: no gap between cells, as the
    // game's own HUD font packs its letters (its fnt_console: 8 by 16 cells side by side
    // in 128). The game draws these atlases one texel to one pixel.
    let mut size = if game && reference.original_atlas > 0 {
        reference.original_atlas
    } else if original {
        64
    } else {
        64.max(reference.atlas_width)
    };
    let blank: Vec<bool> = (0..count).map(|i| hinted[i].is_none() && outlines[i].is_none()).collect();
    let positions = loop {
        let packed = pack(&widths, height, size, PADDING)
            .or_else(|| pack_tight(&widths, &blank, height, size, PADDING))
            .or_else(|| if game { pack_tight(&widths, &blank, height, size, 0) } else { None });
        if let Some(p) = packed {
            break p;
        }
        size *= 2;
        if size > MAX_SIZE {
            return Err(FontError("This font's letters are too wide to fit the game's fonts.".into()));
        }
    };

    let s = size as usize;
    let mut alpha = vec![0u8; s * s];
    let mut rings = ring.map(|_| vec![0u8; s * s]);
    for i in 0..count {
        let w = widths[i] as usize;
        let h = height as usize;
        let cell = if let Some(ink) = &hinted[i] {
            place(ink, w, h, offsets[i] as i32, baseline)
        } else if let Some(outline) = &outlines[i] {
            fill(outline, w, h, offsets[i], if original { baseline as f32 } else { ascent })
        } else {
            continue;
        };
        let (ax, ay) = (positions[i].0 as usize, positions[i].1 as usize);
        for y in 0..h {
            alpha[(ay + y) * s + ax..(ay + y) * s + ax + w].copy_from_slice(&cell[y * w..y * w + w]);
        }
        if let Some(r) = rings.as_mut() {
            let spread = spread(&cell, w, h, ring_width);
            for y in 0..h {
                r[(ay + y) * s + ax..(ay + y) * s + ax + w].copy_from_slice(&spread[y * w..y * w + w]);
            }
        }
    }

    std::fs::create_dir_all(folder).map_err(|e| FontError(e.to_string()))?;
    write_tga(&folder.join(format!("{}.tga", reference.resref)), size, &alpha, rings.as_deref())
        .map_err(|e| FontError(e.to_string()))?;
    std::fs::write(folder.join(format!("{}.txi", reference.resref)), txi(reference, &positions, &widths, height, size, divisor, game))
        .map_err(|e| FontError(e.to_string()))?;
    Ok(())
}

/// A hinted letter (box relative to its pen on the baseline) put into its cell: the pen `pen`
/// pixels in, the baseline `baseline` pixels down; any ink past the cell's edge is cut.
fn place(ink: &Ink, width: usize, height: usize, pen: i32, baseline: i32) -> Vec<u8> {
    let mut cell = vec![0u8; width * height];
    let w = (ink.right - ink.left) as usize;
    for y in ink.top..ink.bottom {
        let row = baseline + y;
        if row < 0 || row >= height as i32 {
            continue;
        }
        for x in ink.left..ink.right {
            let col = pen + x;
            if col < 0 || col >= width as i32 {
                continue;
            }
            cell[row as usize * width + col as usize] = ink.coverage[(y - ink.top) as usize * w + (x - ink.left) as usize];
        }
    }
    cell
}

/// A cell's coverage spread by a disc `radius` pixels wide with a soft edge, inside the cell:
/// the letter's black ring.
pub fn spread(cell: &[u8], w: usize, h: usize, radius: f32) -> Vec<u8> {
    let mut out = vec![0u8; w * h];
    let reach = (radius + 1.0).ceil() as i32;
    let (wi, hi) = (w as i32, h as i32);
    for dy in -reach..=reach {
        for dx in -reach..=reach {
            let weight = (radius + 0.5 - ((dx * dx + dy * dy) as f32).sqrt()).clamp(0.0, 1.0);
            if weight <= 0.0 {
                continue;
            }
            for y in dy.max(0)..hi.min(hi + dy) {
                for x in dx.max(0)..wi.min(wi + dx) {
                    let v = (cell[((y - dy) * wi + x - dx) as usize] as f32 * weight) as u8;
                    let o = &mut out[(y * wi + x) as usize];
                    if v > *o {
                        *o = v;
                    }
                }
            }
        }
    }
    out
}

/// The cells packed tighter, for a set that does not fit `size` in slot order: every blank
/// slot (a control code, an undefined byte, a space: no ink) points at one empty cell as wide
/// as the widest of them, each keeping its own width, so the game spaces text as before; and
/// the cells go widest first into the first row with room (first-fit decreasing), so rows end
/// with less left over. The game reads each slot's place from the TXI, in any order.
fn pack_tight(widths: &[i32], blank: &[bool], height: i32, size: i32, padding: i32) -> Option<Vec<(i32, i32)>> {
    let blank_width = (0..widths.len()).filter(|&i| blank[i]).map(|i| widths[i]).max();
    // The items to place: each inked slot, and the one shared blank cell (index None).
    let mut items: Vec<(i32, Option<usize>)> = (0..widths.len()).filter(|&i| !blank[i]).map(|i| (widths[i], Some(i))).collect();
    if let Some(w) = blank_width {
        items.push((w, None));
    }
    items.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut rows: Vec<i32> = Vec::new(); // each row's next free x
    let mut positions = vec![(0, 0); widths.len()];
    let mut blank_at = (0, 0);
    for (width, slot) in items {
        if width > size {
            return None;
        }
        let row = match rows.iter().position(|&x| x + width + padding <= size) {
            Some(r) => r,
            None => {
                let r = rows.len();
                if r as i32 * (height + padding) + height > size {
                    return None;
                }
                rows.push(0);
                r
            }
        };
        let at = (rows[row], row as i32 * (height + padding));
        rows[row] += width + padding;
        match slot {
            Some(i) => positions[i] = at,
            None => blank_at = at,
        }
    }
    for i in 0..widths.len() {
        if blank[i] {
            positions[i] = blank_at;
        }
    }
    Some(positions)
}

fn pack(widths: &[i32], height: i32, size: i32, padding: i32) -> Option<Vec<(i32, i32)>> {
    let mut positions = Vec::with_capacity(widths.len());
    let (mut x, mut y) = (0, 0);
    for &width in widths {
        if x + width + padding > size {
            x = 0;
            y += height + padding;
        }
        if y + height > size || width > size {
            return None;
        }
        positions.push((x, y));
        x += width + padding;
    }
    Some(positions)
}

// The TXI fields that are lengths in pixels (times 100), divided for the original game.
const LENGTHS: [&str; 4] = ["fontheight", "baselineheight", "spacingR", "spacingB"];

/// A number as the C# program wrote it (.NET Framework's "0.000000"): the value to 15
/// significant digits, then rounded half away from zero to six decimals. Ties are common
/// (2 / 256 is 0.0078125), and Rust's own formatting rounds them to even.
pub fn f(v: f64) -> String {
    if v == 0.0 || !v.is_finite() {
        return "0.000000".into();
    }
    let s = format!("{:.14e}", v.abs());
    let (mantissa, exp) = s.split_once('e').unwrap_or((&s, "0"));
    let exp: i32 = exp.parse().unwrap_or(0);
    let m: i128 = mantissa.bytes().filter(|b| b.is_ascii_digit()).fold(0, |n, b| n * 10 + (b - b'0') as i128);
    // v = m * 10^(exp - 14); in millionths, m * 10^(exp - 8).
    let shift = exp - 8;
    let n: i128 = if shift >= 0 {
        m * 10i128.pow(shift as u32)
    } else if -shift > 30 {
        0
    } else {
        let d = 10i128.pow((-shift) as u32);
        let (q, r) = (m / d, m % d);
        if 2 * r >= d { q + 1 } else { q }
    };
    let sign = if v < 0.0 && n != 0 { "-" } else { "" };
    format!("{}{}.{:06}", sign, n / 1_000_000, n % 1_000_000)
}

/// The TXI text. For the original game with its own font's header (`game`): that header
/// line for line, misspelt keys and all, only texturewidth set to the atlas written, and
/// every line ended CR LF as the game's are (2026-11-09; until then the HD font's header
/// with its lengths divided by six, and LF). Otherwise the HD font's header, as before.
#[allow(clippy::too_many_arguments)]
fn txi(reference: &Reference, positions: &[(i32, i32)], widths: &[i32], height: i32, size: i32, divisor: i32, game: bool) -> String {
    let mut b = String::new();
    let header = if game { &reference.original_header } else { &reference.header };
    for line in header {
        let key = line.split_whitespace().next().unwrap_or("");
        if key.eq_ignore_ascii_case("texturewidth") {
            b += &format!("{} {}\n", key, f(size as f64 / 100.0));
        } else if !game && divisor != 1 && LENGTHS.contains(&key) {
            b += &format!("{} {}\n", key, f(reference.field(key) / divisor as f64));
        } else {
            b += line;
            b.push('\n');
        }
    }
    let s = size as f64;
    b += &format!("upperleftcoords {}\n", positions.len());
    for p in positions {
        b += &format!("{} {} 0\n", f(p.0 as f64 / s), f(1.0 - p.1 as f64 / s));
    }
    b += &format!("lowerrightcoords {}\n", positions.len());
    for (i, p) in positions.iter().enumerate() {
        b += &format!("{} {} 0\n", f((p.0 + widths[i]) as f64 / s), f(1.0 - (p.1 + height) as f64 / s));
    }
    if game {
        b = b.replace('\n', "\r\n");
    }
    b
}

/// Uncompressed 32-bit TGA, bottom-up like the game's own: white ink, the glyphs in alpha.
fn write_tga(path: &Path, size: i32, alpha: &[u8], ring: Option<&[u8]>) -> std::io::Result<()> {
    let mut file = BufWriter::with_capacity(1 << 20, File::create(path)?);
    let mut header = [0u8; 18];
    header[2] = 2;
    header[12] = size as u8;
    header[13] = (size >> 8) as u8;
    header[14] = size as u8;
    header[15] = (size >> 8) as u8;
    header[16] = 32;
    header[17] = 8;
    file.write_all(&header)?;
    let s = size as usize;
    let mut row = vec![0u8; s * 4];
    for y in (0..s).rev() {
        for x in 0..s {
            let (o, i) = (x * 4, y * s + x);
            match ring {
                None => {
                    row[o] = 255;
                    row[o + 1] = 255;
                    row[o + 2] = 255;
                    row[o + 3] = alpha[i];
                }
                Some(ring) => {
                    // White letter over its black ring.
                    let a = alpha[i] as f32 / 255.0;
                    let r = ring[i] as f32 / 255.0;
                    let total = a + r * (1.0 - a);
                    let white = if total > 0.0 { round((255.0 * a / total) as f64) as u8 } else { 0 };
                    row[o] = white;
                    row[o + 1] = white;
                    row[o + 2] = white;
                    row[o + 3] = round((total * 255.0) as f64) as u8;
                }
            }
        }
        file.write_all(&row)?;
    }
    file.flush()
}

/// A line of text in the face, as the tiles show it.
pub struct LineImage {
    pub width: usize,
    pub height: usize,
    /// Premultiplied RGBA.
    pub rgba: Vec<u8>,
    /// The box asked for, and the margin round it.
    pub box_height: i32,
    pub pad: i32,
}

/// A line of text in the face: the glyph box `box_height` pixels high, the face's ascent and
/// descent fitted into it as the atlases are (for the letters of code page `page`), in
/// `colour` over its black ring, if any.
pub fn line(face: &LoadedFace, page: u16, text: &str, box_height: f32, colour: [u8; 3], ring_radius: f32) -> LineImage {
    let (top, bottom) = glyph_box(face, page);
    // With a ring, the letter drawn inside it, as the atlas has it (write).
    let inset = if ring_radius > 0.0 { ring_radius.ceil() } else { 0.0 };
    let scale = (box_height - 2.0 * inset).max(1.0) / (top + bottom).max(1.0);
    let em = face.units_per_em as f32 * scale;
    let ascent = inset + top * scale;
    let mut glyphs: Vec<(f32, Contours)> = Vec::new();
    let (mut pen, mut min_x, mut max_x) = (0f32, 0f32, 1f32);
    for c in text.chars() {
        let glyph = slot_glyph(face, c as u32);
        if glyph == 0 {
            pen += box_height / 3.0;
            continue;
        }
        let outline = face.outline(glyph, em);
        for p in outline.iter().flatten() {
            min_x = min_x.min(pen + p.x);
            max_x = max_x.max(pen + p.x);
        }
        glyphs.push((pen, outline));
        // spaced by the plain letter's advance, as the atlas's cells are
        pen += face.advance(glyph) as f32 * box_height / (top + bottom).max(1.0);
    }
    max_x = max_x.max(pen);
    let pad = ring_radius.ceil() as i32 + 1;
    let width = (max_x - min_x).ceil() as usize + 2 + 2 * pad as usize;
    let height = box_height.ceil() as usize + 2 + 2 * pad as usize;
    let all: Contours = glyphs
        .iter()
        .flat_map(|(at, outline)| outline.iter().map(move |c| c.iter().map(|p| P { x: p.x + at, y: p.y }).collect()))
        .collect();
    let cover = fill(&all, width, height, 1.0 - min_x + pad as f32, ascent + 1.0 + pad as f32);
    let ring = if ring_radius > 0.0 { Some(spread(&cover, width, height, ring_radius)) } else { None };
    let mut rgba = vec![0u8; width * height * 4];
    for i in 0..width * height {
        // Premultiplied: the coloured letter over its black ring, if any.
        let a = cover[i] as u32;
        let r = ring.as_ref().map(|r| r[i] as u32).unwrap_or(0);
        let total = a + r * (255 - a) / 255;
        rgba[i * 4] = (colour[0] as u32 * a / 255) as u8;
        rgba[i * 4 + 1] = (colour[1] as u32 * a / 255) as u8;
        rgba[i * 4 + 2] = (colour[2] as u32 * a / 255) as u8;
        rgba[i * 4 + 3] = total as u8;
    }
    LineImage { width, height, rgba, box_height: box_height.ceil() as i32, pad }
}

// ---- the rasteriser ----

/// Exact-area coverage of filled outlines: every pixel the share of it the shape covers, so
/// edges are smooth at any size without supersampling.
pub fn fill(contours: &Contours, width: usize, height: usize, dx: f32, dy: f32) -> Vec<u8> {
    let stride = width + 2;
    let mut acc = vec![0f32; stride * height];
    for contour in contours {
        let n = contour.len();
        for i in 0..n {
            let (a, b) = (contour[i], contour[(i + 1) % n]);
            edge(&mut acc, stride, width, height, a.x + dx, a.y + dy, b.x + dx, b.y + dy);
        }
    }
    let mut cover = vec![0u8; width * height];
    for y in 0..height {
        let mut sum = 0f32;
        for x in 0..width {
            sum += acc[y * stride + x];
            let v = sum.abs().min(1.0);
            cover[y * width + x] = (v * 255.0 + 0.5) as u8;
        }
    }
    cover
}

// One edge's signed area into the accumulation buffer (as in font-rs): a cell gets the area
// left of the edge inside it, the running sum along a row then fills.
#[allow(clippy::too_many_arguments)]
fn edge(acc: &mut [f32], stride: usize, width: usize, height: usize, x0: f32, y0: f32, x1: f32, y1: f32) {
    if y0 == y1 {
        return;
    }
    let (mut x0, mut y0, mut x1, mut y1) = (x0, y0, x1, y1);
    let mut dir = 1f32;
    if y0 > y1 {
        dir = -1.0;
        std::mem::swap(&mut x0, &mut x1);
        std::mem::swap(&mut y0, &mut y1);
    }
    let w = width as f32;
    x0 = x0.clamp(0.0, w);
    x1 = x1.clamp(0.0, w);
    let dxdy = (x1 - x0) / (y1 - y0);
    let mut x = x0;
    if y0 < 0.0 {
        x -= y0 * dxdy;
        y0 = 0.0;
    }
    if y1 > height as f32 {
        y1 = height as f32;
    }
    if y0 >= y1 {
        return;
    }
    let (y_start, y_end) = (y0.floor() as i32, y1.ceil() as i32);
    for y in y_start..y_end {
        let row = y as usize * stride;
        let dy = (y as f32 + 1.0).min(y1) - (y as f32).max(y0);
        let x_next = x + dxdy * dy;
        let d = dy * dir;
        let (xa, xb) = (x.min(x_next), x.max(x_next));
        let xa_floor = xa.floor() as i32;
        let xb_ceil = xb.ceil();
        let at = |i: i32| row + i.max(0) as usize;
        if xb_ceil <= (xa_floor + 1) as f32 {
            let xmf = 0.5 * (x + x_next) - xa_floor as f32;
            acc[at(xa_floor)] += d - d * xmf;
            acc[at(xa_floor + 1)] += d * xmf;
        } else {
            let s = 1.0 / (xb - xa);
            let xaf = xa - xa_floor as f32;
            let a0 = 0.5 * s * (1.0 - xaf) * (1.0 - xaf);
            let xbf = xb - xb_ceil + 1.0;
            let am = 0.5 * s * xbf * xbf;
            let xb_int = xb_ceil as i32;
            acc[at(xa_floor)] += d * a0;
            if xb_int == xa_floor + 2 {
                acc[at(xa_floor + 1)] += d * (1.0 - a0 - am);
            } else {
                let a1 = s * (1.5 - xaf);
                acc[at(xa_floor + 1)] += d * (a1 - a0);
                for xi in xa_floor + 2..xb_int - 1 {
                    acc[at(xi)] += d * s;
                }
                let a2 = a1 + (xb_int - xa_floor - 3) as f32 * s;
                acc[at(xb_int - 1)] += d * (1.0 - a2 - am);
            }
            acc[at(xb_int)] += d * am;
        }
        x = x_next;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_is_bankers() {
        assert_eq!(round(2.5), 2.0);
        assert_eq!(round(3.5), 4.0);
        assert_eq!(round(-2.5), -2.0);
        assert_eq!(round(2.4), 2.0);
    }

    #[test]
    fn numbers_as_dotnet() {
        assert_eq!(f(2.0 / 256.0), "0.007813");
        assert_eq!(f(10.24), "10.240000");
        assert_eq!(f(1.0 - 18.0 / 256.0), "0.929688");
        assert_eq!(f(0.6 / 6.0), "0.100000");
        assert_eq!(f(-0.01), "-0.010000");
        assert_eq!(f(1.0), "1.000000");
    }

    #[test]
    fn slots() {
        assert_eq!(slot_character(0x41, 1252), Some(0x41));
        assert_eq!(slot_character(0x80, 1252), Some(0x20AC));
        assert_eq!(slot_character(0x81, 1252), None);
        assert_eq!(slot_character(0x7F, 1252), None);
        assert_eq!(slot_character(0x1F, 1251), None);
        assert_eq!(slot_character(0x9F, 1252), Some(0x0178));
        assert_eq!(slot_character(0x92, 1252), Some(0x2019));
        assert_eq!(slot_character(0xFF, 1251), Some(0x044F));
        assert_eq!(slot_character(0xD2, 1253), None);
    }

    #[test]
    fn page_widths_read() {
        let r = Reference::parse("font x 1024\n  numchars 256\n  widths 1 2 3\n  pagewidths 1251 4 5 6\n");
        let x = &r["x"];
        assert_eq!(x.header, vec!["numchars 256".to_string()]);
        assert_eq!(x.widths_in(1252), &[1, 2, 3]);
        assert_eq!(x.widths_in(1251), &[4, 5, 6]);
        assert_eq!(x.widths_in(1250), &[1, 2, 3]);
    }

    #[test]
    fn widened_sideways_only() {
        // A 2x2 square, either winding, comes out 2.3 wide from the same left edge, as high.
        let cw = vec![vec![P { x: 1.0, y: 1.0 }, P { x: 3.0, y: 1.0 }, P { x: 3.0, y: 3.0 }, P { x: 1.0, y: 3.0 }]];
        let ccw = vec![cw[0].iter().rev().copied().collect::<Vec<P>>()];
        for square in [cw, ccw] {
            let w = embolden_x(&square, 0.3);
            let xs: Vec<f32> = w[0].iter().map(|p| p.x).collect();
            let ys: Vec<f32> = w[0].iter().map(|p| p.y).collect();
            let min = xs.iter().copied().fold(f32::MAX, f32::min);
            let max = xs.iter().copied().fold(f32::MIN, f32::max);
            assert!((min - 1.0).abs() < 1e-5 && (max - 3.3).abs() < 1e-5, "{xs:?}");
            assert_eq!(ys, square[0].iter().map(|p| p.y).collect::<Vec<f32>>());
        }
    }

    #[test]
    fn tight_packing_shares_blanks() {
        // 10 blank slots 16 wide and 6 letters 50 wide, rows 30 high in a 128 atlas, which
        // holds 3 rows: in slot order the blanks take 2 rows and the letters 3 more; tight,
        // the letters go two to a row and the one shared blank cell beside them.
        let mut widths = vec![16; 10];
        widths.extend([50; 6]);
        let blank: Vec<bool> = (0..16).map(|i| i < 10).collect();
        assert!(pack(&widths, 30, 128, PADDING).is_none());
        let p = pack_tight(&widths, &blank, 30, 128, PADDING).expect("fits tight");
        // every blank slot at one place; letters apart, inside the atlas, 4 between
        assert!(p[..10].iter().all(|&q| q == p[0]));
        assert!(p[0].0 + 16 + PADDING <= 128 && p[0].1 + 30 <= 128);
        for i in 10..16 {
            assert!(p[i].0 + 50 + PADDING <= 128 && p[i].1 + 30 <= 128);
            assert!(p[i].1 != p[0].1 || p[i].0 + 50 + PADDING <= p[0].0 || p[0].0 + 16 + PADDING <= p[i].0);
            for j in i + 1..16 {
                assert!(p[i].1 != p[j].1 || (p[i].0 - p[j].0).abs() >= 50 + PADDING);
            }
        }
    }

    #[test]
    fn square_fills() {
        let square = vec![vec![P { x: 1.0, y: 1.0 }, P { x: 3.0, y: 1.0 }, P { x: 3.0, y: 3.0 }, P { x: 1.0, y: 3.0 }]];
        let c = fill(&square, 4, 4, 0.0, 0.0);
        assert_eq!(c[1 * 4 + 1], 255);
        assert_eq!(c[0], 0);
        assert_eq!(c[3 * 4 + 3], 0);
    }
}
