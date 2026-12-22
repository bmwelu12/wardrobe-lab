import type { Item, Photo, PhotoKind } from "../../../api/client";

export const KIND_LABEL: Record<PhotoKind, string> = {
  front: "Front",
  back: "Back",
  detail: "Detail",
};

/** "Front · photo 12": how a photograph is named wherever the specimen has several. */
export function photoLabel(p: Pick<Photo, "id" | "kind">): string {
  return `${KIND_LABEL[p.kind]} · photo ${p.id}`;
}

/**
 * The specimen as one photograph shows it: the item with that photograph's files,
 * provenance, isolation and measurements in place of the primary one's. The sections of
 * the Specimen page read these fields, so each can show any photograph unchanged.
 */
export function photoView(item: Item, photo: Photo): Item {
  // The top-level fields already describe the primary photograph (API contract).
  if (photo.is_primary) return item;
  return {
    ...item,
    files: photo.files,
    provenance: photo.provenance,
    captured_on: photo.captured_on,
    session: photo.session,
    isolation: photo.isolation,
    analysis: photo.analysis,
  };
}

/** The photograph a `?photo=` value names, else the primary one. */
export function selectedPhoto(item: Item, wanted: number | null): Photo {
  const found = item.photos.find((p) => p.id === wanted) ?? item.photos.find((p) => p.is_primary);
  if (found === undefined) throw new Error(`specimen ${item.id} has no photographs`);
  return found;
}
