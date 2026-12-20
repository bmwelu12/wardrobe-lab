import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Select } from "./Select";
import { TextArea } from "./TextArea";
import { TextInput } from "./TextInput";

describe("form controls", () => {
  it.each([
    ["Select", <Select key="s" label="Type" options={[{ value: "shoe", label: "Shoe" }]} />],
    ["TextInput", <TextInput key="i" label="Name" />],
    ["TextArea", <TextArea key="a" label="Notes" />],
  ])("%s is labelled by a sibling label, not a wrapping one", (_, element) => {
    // A control nested inside its <label> makes browsers fold the control's own
    // text (e.g. every option of a select) into its accessible name. jsdom does
    // not reproduce that, so the structure itself is checked.
    const { container } = render(element);
    const label = container.querySelector("label")!;
    const control = container.querySelector("select, input, textarea")!;
    expect(label.getAttribute("for")).toBe(control.id);
    expect(label.contains(control)).toBe(false);
  });
});
