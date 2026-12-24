//! Looks through the fonts installed on this machine for one that can draw
//! characters the diagram's usual font lacks.

use fontdb::{Database, Source, Style};
use pyo3::prelude::*;
use std::collections::BTreeSet;
use std::path::PathBuf;
use std::sync::OnceLock;

/// The fonts a diagram is normally drawn with (same order as novasvg's sans-serif stand-ins).
const PRIMARY: &[&str] = &[
    "Arial", "Liberation Sans", "Arimo", "Nimbus Sans", "FreeSans", "DejaVu Sans",
];

fn database() -> &'static Database {
    static DB: OnceLock<Database> = OnceLock::new();
    DB.get_or_init(|| {
        let mut db = Database::new();
        db.load_system_fonts();
        db
    })
}

fn missing_in(data: &[u8], index: u32, chars: &BTreeSet<char>) -> Option<BTreeSet<char>> {
    let face = ttf_parser::Face::parse(data, index).ok()?;
    // novasvg needs outlines; bitmap-only (color emoji) fonts would draw nothing.
    let tables = face.tables();
    if tables.glyf.is_none() && tables.cff.is_none() {
        return None;
    }
    let mut missing = BTreeSet::new();
    let mut covered = 0usize;
    let mut distinct = BTreeSet::new();
    for &c in chars {
        match face.glyph_index(c) {
            Some(id) => {
                covered += 1;
                distinct.insert(id.0);
            }
            None => {
                missing.insert(c);
            }
        }
    }
    // Placeholder fonts (Apple's LastResort) give a whole Unicode block one shared glyph.
    if covered >= 2 && distinct.len() * 2 <= covered {
        return None;
    }
    Some(missing)
}

/// Fonts that "cover" everything by drawing a box for the character's Unicode block.
fn is_placeholder(face: &fontdb::FaceInfo) -> bool {
    let squash = |s: &str| s.to_ascii_lowercase().replace([' ', '.', '-', '_'], "");
    face.families.iter().any(|(name, _)| squash(name).contains("lastresort"))
        || squash(&face.post_script_name).contains("lastresort")
}

/// Returns `(font_path, still_missing)` for the characters of `text`.
///
/// `font_path` is None when the usual font already covers everything, or when no
/// installed font helps. `still_missing` lists what will not be drawn.
#[pyfunction]
pub fn find_fallback_font(py: Python<'_>, text: &str) -> (Option<PathBuf>, String) {
    let chars: BTreeSet<char> = text
        .chars()
        .filter(|&c| !c.is_whitespace() && !c.is_control())
        // Joiners, direction marks and variation selectors have no glyph of their own.
        .filter(|&c| !matches!(c, '\u{200B}'..='\u{200F}' | '\u{2060}' | '\u{FE00}'..='\u{FE0F}' | '\u{FEFF}'))
        .collect();
    if chars.iter().all(char::is_ascii) {
        return (None, String::new());
    }
    py.detach(|| search(&chars))
}

fn search(chars: &BTreeSet<char>) -> (Option<PathBuf>, String) {
    let db = database();

    let primary = PRIMARY.iter().find_map(|name| {
        db.faces().find(|f| {
            f.style == Style::Normal
                && f.weight.0 == 400
                && f.families.iter().any(|(family, _)| family.eq_ignore_ascii_case(name))
        })
    });
    let needed = primary
        .and_then(|f| db.with_face_data(f.id, |data, index| missing_in(data, index, chars))?)
        // No usual font installed: novasvg's embedded one is only a Latin subset.
        .unwrap_or_else(|| chars.iter().copied().filter(|c| !c.is_ascii()).collect());
    if needed.is_empty() {
        return (None, String::new());
    }

    // (missing count, distance from regular weight, path): smallest wins.
    let mut best: Option<((usize, u16, PathBuf), BTreeSet<char>)> = None;
    for face in db.faces() {
        if face.style != Style::Normal || is_placeholder(face) {
            continue;
        }
        let path = match &face.source {
            Source::File(path) => path,
            Source::SharedFile(path, _) => path,
            Source::Binary(_) => continue,
        };
        // novasvg's Python API can only open face 0 of a .ttc collection.
        if face.index != 0 {
            continue;
        }
        let Some(Some(missing)) =
            db.with_face_data(face.id, |data, index| missing_in(data, index, &needed))
        else {
            continue;
        };
        if missing.len() == needed.len() {
            continue;
        }
        let key = (missing.len(), face.weight.0.abs_diff(400), path.clone());
        if best.as_ref().map_or(true, |(k, _)| key < *k) {
            best = Some((key, missing));
        }
    }

    match best {
        Some(((_, _, path), missing)) => (Some(path), missing.into_iter().collect()),
        None => (None, needed.into_iter().collect()),
    }
}
