"""A small hand-made wardrobe for the outfit engine: recorded fields plus measured colours
(CIELAB, largest cluster first) and Print Intensity Index values chosen for known answers."""

from wardrobe_lab.styling.engine import Piece

CAMEL = (60.0, 10.0, 35.0)
CAMEL_LIGHT = (62.0, 9.0, 33.0)
CAMEL_KNIT = (61.0, 9.0, 30.0)
BLACK = (15.0, 0.0, 0.0)
WHITE = (95.0, 0.0, 0.0)
OXBLOOD = (25.0, 34.0, 15.0)
SAND = (70.0, 2.0, 15.0)


def _p(
    item_id: int,
    type_: str,
    category: str,
    family: str | None,
    palette: list[tuple[tuple[float, float, float], float]],
    pii: float | None = None,
) -> Piece:
    return Piece(
        item_id=item_id,
        name=f"piece {item_id}",
        type=type_,
        category=category,
        print_family=family,
        palette=tuple(palette),
        metrics={"print_intensity": pii, "edge_density": 0.1 * item_id},
    )


def wardrobe() -> list[Piece]:
    return [
        _p(1, "garment", "coat", "leopard", [(CAMEL, 0.6), (BLACK, 0.4)], 1.5),
        _p(2, "garment", "skirt", "leopard", [(CAMEL_LIGHT, 0.7), (BLACK, 0.3)], -0.2),
        _p(3, "garment", "top", "zebra", [(WHITE, 0.55), (BLACK, 0.45)], 1.0),
        _p(4, "garment", "knitwear", "none", [(CAMEL_KNIT, 1.0)]),
        _p(5, "garment", "trousers", "none", [(BLACK, 1.0)]),
        _p(6, "bag", "tote", "none", [(OXBLOOD, 0.9), (BLACK, 0.1)]),
        _p(7, "shoe", "boots", "none", [(BLACK, 1.0)]),
        _p(8, "garment", "dress", "snake", [(SAND, 0.5), (BLACK, 0.3), (WHITE, 0.2)], 0.0),
    ]
