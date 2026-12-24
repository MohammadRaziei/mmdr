import warnings

import mmdr
from mmdr import _fonts, _mmdr


def test_ascii_diagram_is_left_alone():
    svg = mmdr.render("flowchart LR\n  A[user] --> B[server]").svg()
    assert _fonts.with_fallback_font(svg) == svg


def test_prefer_rewrites_attributes_and_css():
    svg = '<svg><style>text{font-family:arial}</style><text font-family="serif">x</text></svg>'
    out = _fonts._prefer(svg, "f")
    assert "font-family:f, arial" in out
    assert 'font-family="f, serif"' in out
    assert out.startswith('<svg font-family="f">')


def test_chinese_labels_differ_or_warn():
    def png(label):
        return mmdr.render(f"flowchart LR\n  A[{label}] --> B[ok]").png()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        first, second = png("用户"), png("客户")
    svg = mmdr.render("flowchart LR\n  A[用户] --> B[ok]").svg()
    seen = _fonts._visible_text(svg)
    found = _mmdr.find_fallback_font(seen)
    assert first != second or caught, (
        f"text seen: {' '.join(seen.split())[:200]!r}; "
        f"find_fallback_font -> {found!r}; svg head: {svg[:300]!r}"
    )


def test_fallback_is_never_a_placeholder_font():
    path, _ = _mmdr.find_fallback_font("用户客户")
    assert path is None or "lastresort" not in str(path).lower()


def test_visible_text_survives_html_entities():
    svg = "<svg><style>.a{x:用}</style><text>&#29992;&nbsp;户<br></text></svg>"
    assert "户" in _fonts._visible_text(svg)
    assert "&#" not in _fonts._visible_text(svg)
    assert "用" in _fonts._visible_text(svg)  # from the character reference, not the CSS
    assert _fonts._visible_text("<svg><style>.a{x:客}</style></svg>").strip() == ""


def test_visible_text_reads_text_inside_defs():
    svg = "<svg><defs><g><text>用户</text></g></defs><use href='#x'/></svg>"
    assert "用户" in _fonts._visible_text(svg)


def test_visible_text_reads_cdata():
    assert "用" in _fonts._visible_text("<svg><text><![CDATA[用户]]></text></svg>")
