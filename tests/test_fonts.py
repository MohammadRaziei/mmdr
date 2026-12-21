import warnings

import mmdr
from mmdr import _fonts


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
    assert first != second or caught
