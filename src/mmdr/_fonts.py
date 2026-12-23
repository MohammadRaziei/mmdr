"""Font fallback for rasterization.

novasvg 0.11.x draws a whole text with one font and has no per-glyph fallback, so
characters that font lacks come out as empty boxes. When that would happen, pick an
installed font that has them and put it first in the SVG's font-family lists.

TODO: re-check this module when moving to a newer novasvg (>= 0.12). If novasvg
does per-glyph fallback by then, delete it together with src/fonts.rs.
"""

from __future__ import annotations

import html
import re
import warnings

import novasvg.fonts

from . import _mmdr

_registered: dict[str, str] = {}  # font path -> private family name

_ATTRIBUTE = re.compile(r"""(\bfont-family\s*=\s*["'])""")
_CSS = re.compile(r"(\bfont-family\s*:\s*)")
_ROOT = re.compile(r"<svg\b[^>]*>")
_HIDDEN = re.compile(r"<(style|script)\b.*?</\1\s*>|<!--.*?-->", re.S)
_TAG = re.compile(r"<[^>]*>")
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


def _visible_text(svg: str) -> str:
    """All text a viewer could see (merman keeps label text inside <defs>, so that is kept). Regex instead of an XML parser: a parse error
    (HTML entities, unclosed tags inside labels) must not silently disable the fallback."""
    svg = _HIDDEN.sub(" ", _CDATA.sub(r"\1", svg))
    return html.unescape(_TAG.sub(" ", svg))


def _register(path: str) -> str | None:
    if path not in _registered:
        family = f"mmdr-fallback-{len(_registered)}"
        if not novasvg.fonts.add_font_face_from_file(family, False, False, path):
            return None
        _registered[path] = family
    return _registered[path]


def _prefer(svg: str, family: str) -> str:
    svg = _ATTRIBUTE.sub(lambda m: f"{m[1]}{family}, ", svg)
    svg = _CSS.sub(lambda m: f"{m[1]}{family}, ", svg)
    # Text that names no font at all inherits from the root element.
    root = _ROOT.search(svg)
    if root and not re.search(r"\sfont-family\s*=", root[0]):
        at = root.start() + len("<svg")
        svg = f'{svg[:at]} font-family="{family}"{svg[at:]}'
    return svg


def with_fallback_font(svg: str) -> str:
    """Return *svg*, adjusted for rasterization if its text needs another font."""
    path, missing = _mmdr.find_fallback_font(_visible_text(svg))
    family = None
    if path is not None:
        family = _register(str(path))
        if family is None:
            warnings.warn(f"mmdr: could not load fallback font {path}", stacklevel=4)
    if missing:
        shown = missing[:20]
        warnings.warn(
            f"mmdr: no usable installed font for {shown!r}; "
            "these characters may render as empty boxes",
            stacklevel=4,
        )
    return svg if family is None else _prefer(svg, family)
