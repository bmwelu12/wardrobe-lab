"""Colour names in words, for people: the nearest CSS named colour to a measured colour.

The same nearest-name rule (CIEDE2000) the colour analysis reports, written as words
("Dark olive green" for "darkolivegreen"). Names are approximate labels, never a
measurement; the HEX code and the distance stay in the analysis results.
"""

from __future__ import annotations

import numpy as np

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.analysis.colour_space import lab_from_srgb, srgb_from_hex

# Words of the CSS colour names, to write "darkolivegreen" as "Dark olive green".
_WORDS = (
    "alice antique aqua aquamarine azure beige bisque black blanched almond blue violet "
    "brown burly wood cadet chartreuse chocolate coral cornflower cornsilk crimson cyan "
    "dark goldenrod green grey khaki magenta olive orange orchid red salmon sea slate "
    "turquoise deep pink sky dim dodger firebrick floral forest gainsboro ghost gold "
    "honeydew hot indian indigo ivory lavender blush lawn lemon chiffon light yellow lime "
    "linen maroon medium purple spring midnight mint cream misty rose moccasin navajo navy "
    "old lace drab pale papaya whip peach puff peru plum powder rebecca rosy royal saddle "
    "sandy seashell sienna silver snow steel tan teal thistle tomato wheat smoke white "
    "fuchsia gray"
)
_NAME_WORDS = frozenset(_WORDS.split())


def _spaced(css: str) -> str:
    """Splits a CSS colour name into words, fewest words first; unknown names stay whole."""
    best: list[list[str] | None] = [[]] + [None] * len(css)
    for j in range(1, len(css) + 1):
        for i in range(j):
            prev = best[i]
            fewer = best[j] is None or len(prev or []) + 1 < len(best[j] or [])
            if prev is not None and css[i:j] in _NAME_WORDS and fewer:
                best[j] = [*prev, css[i:j]]
    words = best[-1] or [css]
    return " ".join(words).capitalize()


def colour_name(hx: str) -> str:
    """The nearest CSS named colour (CIEDE2000) to an extracted colour, as words. Approximate:
    the same nearest-name rule the colour analysis reports, applied to the swatch's colour."""
    name, _, _ = nearest_name(lab_from_srgb(np.array(srgb_from_hex(hx), dtype=np.float64)))
    return _spaced(name)


# Names read as neutrals in a sentence ("the black trousers keep it calm"). A list of
# words, not a measurement: it never decides whether a rule passes.
NEUTRALS = frozenset(
    {
        "black",
        "white",
        "snow",
        "ivory",
        "linen",
        "seashell",
        "whitesmoke",
        "gainsboro",
        "silver",
        "darkgrey",
        "grey",
        "dimgrey",
        "lightgrey",
        "slategrey",
        "lightslategrey",
        "darkslategrey",
        "beige",
        "oldlace",
        "floralwhite",
        "antiquewhite",
        "navy",
        "midnightblue",
        "tan",
        "wheat",
        "burlywood",
        "bisque",
        "cornsilk",
        "lavenderblush",
    }
)


def css_name(hx: str) -> str:
    name, _, _ = nearest_name(lab_from_srgb(np.array(srgb_from_hex(hx), dtype=np.float64)))
    return name


def is_neutral(hx: str) -> bool:
    return css_name(hx) in NEUTRALS


# Plain colour words for a stylist's sentence ("the shared black tones"), grouped from the
# CSS names. Discover shows the CSS name itself; sentences use these simpler words. Names
# not listed here are used as they are.
_FAMILY: dict[str, tuple[str, ...]] = {
    "white": (
        "white",
        "snow",
        "ghostwhite",
        "whitesmoke",
        "azure",
        "aliceblue",
        "mintcream",
        "honeydew",
    ),
    "cream": (
        "ivory",
        "linen",
        "seashell",
        "floralwhite",
        "oldlace",
        "antiquewhite",
        "cornsilk",
        "beige",
        "lemonchiffon",
        "lavenderblush",
        "papayawhip",
        "blanchedalmond",
        "bisque",
    ),
    "grey": (
        "gainsboro",
        "lightgrey",
        "silver",
        "darkgrey",
        "grey",
        "dimgrey",
        "slategrey",
        "lightslategrey",
    ),
    "charcoal": ("darkslategrey",),
    "black": ("black",),
    "sand": ("navajowhite", "moccasin", "peachpuff", "wheat"),
    "tan": ("tan", "burlywood", "peru", "sandybrown", "darkgoldenrod", "goldenrod"),
    "brown": ("saddlebrown", "sienna", "chocolate", "rosybrown"),
    "deep red": ("brown", "maroon", "darkred"),
    "red": ("firebrick", "crimson", "red", "indianred"),
    "navy": ("navy", "midnightblue", "darkblue"),
    "olive": ("olive", "darkolivegreen", "olivedrab"),
}
FAMILY = {css: word for word, names in _FAMILY.items() for css in names}

# Words that already name a colour, so "camel trousers" needs no "in tan" after it.
COLOUR_WORDS = frozenset(
    {w.lower() for name in (*_FAMILY, *FAMILY) for w in name.split()}
    | {w.lower() for w in _WORDS.split()}
    | {"camel", "cream", "burgundy", "oxblood", "nude", "charcoal", "ecru", "denim"}
    | {"leopard", "zebra", "cheetah", "snake", "tiger", "fawn", "cow", "giraffe", "jaguar"}
)


def colour_word(hx: str) -> str:
    """A plain colour word for a sentence: 'black', 'cream', 'tan', 'deep red'…"""
    css = css_name(hx)
    return FAMILY.get(css, _spaced(css).lower())
