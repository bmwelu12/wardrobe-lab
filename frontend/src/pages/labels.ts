import type { Item, ItemType, PrintFamily } from "../api/client";

export const typeLabel: Record<ItemType, string> = {
  garment: "Garment",
  accessory: "Accessory",
  shoe: "Shoe",
  bag: "Bag",
};

export const printLabel: Record<PrintFamily, string> = {
  leopard: "Leopard",
  cheetah: "Cheetah",
  jaguar: "Jaguar",
  zebra: "Zebra",
  tiger: "Tiger",
  snake: "Snake",
  giraffe: "Giraffe",
  cow: "Cow",
  fawn: "Fawn",
  other: "Other print",
  none: "No print (partner piece)",
};

export const displayName = (item: Item) => item.record.name ?? "Untitled specimen";

export const catalogueLabel = (n: number) => `No. ${String(n).padStart(3, "0")}`;

export const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Recorded fields shown on a specimen plate. */
export function plateRecords(item: Item): Array<[string, string]> {
  const r = item.record;
  return [
    ["Type", r.type ? typeLabel[r.type] : "—"],
    ["Category", r.category ? capitalise(r.category) : "—"],
    ["Print", r.print_family ? printLabel[r.print_family] : "—"],
  ];
}
