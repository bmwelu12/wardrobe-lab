"""Where a garment sits on the body, read from its recorded category.

Only the words of the owner's own category are used: nothing is guessed from a
photograph. A garment whose category names none of these words has no role, and the
rules that need one do not apply to it.

Roles:

- ``one-piece``: dresses and jumpsuits, a whole outfit's base on their own.
- ``outer``: jackets and coats, worn over something; never a top by themselves.
- ``bottom``: trousers, jeans, skirts, shorts.
- ``knit``: knitwear, which can layer over a shirt or a dress.
- ``top``: every other top (shirts, blouses, T-shirts, bodysuits).

When a category has words of two roles ("knit dress", "shirt jacket"), the first role in
the order above wins.
"""

from __future__ import annotations

from typing import Literal

Role = Literal["one-piece", "outer", "bottom", "knit", "top"]
ROLES: tuple[Role, ...] = ("one-piece", "outer", "bottom", "knit", "top")

WORDS: dict[Role, frozenset[str]] = {
    "one-piece": frozenset({"dress", "jumpsuit", "playsuit", "romper", "gown"}),
    "outer": frozenset(
        {"jacket", "jackets", "coat", "coats", "blazer", "trench", "parka", "puffer"}
        | {"bomber", "overcoat", "gilet"}
    ),
    "bottom": frozenset(
        {"trousers", "pants", "jeans", "skirt", "shorts", "leggings", "culottes", "joggers"}
    ),
    "knit": frozenset(
        {"knitwear", "knit", "sweater", "jumper", "cardigan", "pullover", "turtleneck"}
        | {"sweatshirt"}
    ),
    "top": frozenset(
        {"top", "tops", "shirt", "blouse", "tee", "tank", "camisole", "cami", "bodysuit"}
        | {"hoodie", "polo", "corset"}
    ),
}


def category_words(category: str | None) -> list[str]:
    """The words of a recorded category, lowercased, with hyphens read as spaces."""
    return (category or "").lower().replace("-", " ").split()


def role(type_: str | None, category: str | None) -> Role | None:
    """A garment's role from its recorded category; None for other types or unknown words."""
    if type_ != "garment":
        return None
    words = set(category_words(category))
    return next((r for r in ROLES if words & WORDS[r]), None)
