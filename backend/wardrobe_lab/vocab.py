"""Controlled vocabularies for recorded fields (REQUIREMENTS.md R1.4).

These are what the owner chooses from. They are records, not detections.
"""

from __future__ import annotations

from enum import StrEnum


class ItemType(StrEnum):
    GARMENT = "garment"
    ACCESSORY = "accessory"
    SHOE = "shoe"
    BAG = "bag"


class PrintFamily(StrEnum):
    LEOPARD = "leopard"
    CHEETAH = "cheetah"
    JAGUAR = "jaguar"
    ZEBRA = "zebra"
    TIGER = "tiger"
    SNAKE = "snake"
    GIRAFFE = "giraffe"
    COW = "cow"
    FAWN = "fawn"
    OTHER = "other"
    NONE = "none"  # solid "partner" pieces for outfits; excluded from print metrics


#: Suggested categories per type. Category itself is free text.
CATEGORY_SUGGESTIONS: dict[ItemType, list[str]] = {
    ItemType.GARMENT: [
        "coat",
        "jacket",
        "blazer",
        "dress",
        "skirt",
        "trousers",
        "shorts",
        "shirt",
        "blouse",
        "top",
        "knitwear",
        "bodysuit",
        "jumpsuit",
    ],
    ItemType.ACCESSORY: ["scarf", "belt", "hat", "gloves", "hair accessory", "jewellery", "tights"],
    ItemType.SHOE: ["boots", "heels", "flats", "loafers", "mules", "sneakers", "sandals"],
    ItemType.BAG: ["shoulder bag", "tote", "clutch", "crossbody", "top handle"],
}
