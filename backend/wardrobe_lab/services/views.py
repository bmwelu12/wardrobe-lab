"""Which photographs of a specimen each kind of measurement comes from (M14).

Stated rule, by the kind the owner recorded for each photograph:

- colour: the full views, every `front` and `back` photograph (if the specimen has
  neither, its primary photograph);
- print structure and texture: the first `detail` photograph (a close view shows the print
  at a finer scale); with no detail, the primary photograph if it is a front, else the first
  front, else the primary.

Photographs are chosen by kind alone, never by whether their measurement succeeded: a
failed or pending measurement on a chosen photograph makes the aggregate fail or wait,
rather than silently falling back to another view.
"""

from __future__ import annotations

from wardrobe_lab.storage.models import Item, Photo

FULL_VIEWS = ("front", "back")


def colour_photos(item: Item) -> list[Photo]:
    full = [p for p in item.photos if p.kind in FULL_VIEWS]
    return full or [item.primary_photo]


def structure_photo(item: Item) -> Photo:
    detail = next((p for p in item.photos if p.kind == "detail"), None)
    if detail is not None:
        return detail
    primary = item.primary_photo
    if primary.kind == "front":
        return primary
    return next((p for p in item.photos if p.kind == "front"), primary)


RULE = (
    "Colour from the full views (front and back photographs, weighted by isolated area); "
    "print structure and texture from the detail photograph when there is one, otherwise "
    "the front."
)


def photo_query(photo: Photo) -> str:
    """The `?photo=` part of an item route for this photograph ("" for the primary)."""
    return "" if photo.is_primary else f"?photo={photo.id}"


def cutout_url(photo: Photo, version: int | None = None) -> str | None:
    """URL of a photograph's cutout: the given mask version, else its current mask."""
    if version is None:
        mask = photo.current_mask
        if mask is None or mask.status != "ok":
            return None
        version = mask.version
    return f"/api/items/{photo.item_id}/masks/{version}/files/cutout{photo_query(photo)}"
