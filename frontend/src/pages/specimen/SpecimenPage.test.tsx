import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { makeItem, mockApi, vocabulary } from "../../test/mockApi";
import { changedFields } from "./RecordForm";
import { SpecimenPage } from "./SpecimenPage";

function renderSpecimen(id = 7) {
  return render(
    <MemoryRouter initialEntries={[`/specimens/${id}`]}>
      <Routes>
        <Route path="/specimens/:id" element={<SpecimenPage />} />
        <Route path="/archive" element={<p>archive page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("changedFields", () => {
  const record = makeItem(1, { name: "Coat", times_worn: 3 }).record;
  const draft = {
    name: "Coat",
    type: "",
    category: "",
    print_family: "",
    brand: "",
    acquired_on: "",
    price: "",
    times_worn: "3",
    notes: "",
  };

  it("sends nothing when nothing changed", () => {
    expect(changedFields(record, draft)).toEqual({});
  });

  it("sends only changed fields, typed, and null for cleared ones", () => {
    expect(changedFields(record, { ...draft, name: "", times_worn: "4", price: "89.90" })).toEqual({
      name: null,
      times_worn: 4,
      price: "89.90",
    });
  });
});

describe("SpecimenPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows the photograph, catalogue number, record and provenance", async () => {
    mockApi({
      "GET /api/items/7": makeItem(7, { name: "Leopard coat", print_family: "leopard" }),
      "GET /api/vocabulary": vocabulary,
    });
    renderSpecimen();
    expect(await screen.findByRole("heading", { name: "Leopard coat" })).toBeInTheDocument();
    expect(screen.getByText("No. 007")).toBeInTheDocument();
    expect(screen.getByAltText("Leopard coat, working image")).toHaveAttribute(
      "src",
      "/api/items/7/files/working",
    );
    expect(screen.getByRole("form", { name: "Owner's record" })).toBeInTheDocument();
    expect(screen.getByText("EXIF 6, corrected")).toBeInTheDocument();
    expect(screen.getByText(/location data removed/)).toBeInTheDocument();
    expect(screen.getAllByText(/Not measured yet/)).toHaveLength(3); // colour § 3, print § 4, neighbours § 5
  });

  it("saves only the changed fields", async () => {
    const { calls } = mockApi({
      "GET /api/items/7": makeItem(7, { name: "Coat" }),
      "GET /api/vocabulary": vocabulary,
      "PATCH /api/items/7": ({ body }: { body: unknown }) =>
        makeItem(7, { name: "Coat", ...(body as object), updated_at: "2026-12-20T08:00:00Z" }),
    });
    renderSpecimen();
    await screen.findByRole("heading", { name: "Coat" });
    const save = screen.getByRole("button", { name: "Save record" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Print family"), { target: { value: "leopard" } });
    fireEvent.change(screen.getByLabelText("Times worn"), { target: { value: "12" } });
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    fireEvent.click(save);
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      print_family: "leopard",
      times_worn: 12,
    });
    // The confirmation stays visible and the form is clean again.
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save record" })).toBeDisabled();
  });

  it("shows validation errors from the API", async () => {
    mockApi({
      "GET /api/items/7": makeItem(7),
      "GET /api/vocabulary": vocabulary,
      "PATCH /api/items/7": new Response(
        JSON.stringify({
          detail: [
            { loc: ["body", "acquired_on"], msg: "Value error, acquisition date is in the future" },
          ],
        }),
        { status: 422 },
      ),
    });
    renderSpecimen();
    await screen.findByRole("heading", { name: "Untitled specimen" });
    fireEvent.change(screen.getByLabelText("Acquired on"), { target: { value: "2999-01-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));
    expect(
      await screen.findByText("acquired_on: acquisition date is in the future"),
    ).toBeInTheDocument();
  });

  it("deletes only after confirmation, then returns to the archive", async () => {
    const { calls } = mockApi({
      "GET /api/items/7": makeItem(7),
      "GET /api/vocabulary": vocabulary,
      "DELETE /api/items/7": undefined,
    });
    renderSpecimen();
    await screen.findByRole("heading", { name: "Untitled specimen" });
    fireEvent.click(screen.getByRole("button", { name: "Delete specimen" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    expect(screen.getByRole("alertdialog")).toHaveTextContent(/cannot be undone/);
    fireEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    expect(await screen.findByText("archive page")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE" && c.path === "/api/items/7")).toBe(true);
  });

  it("handles a missing specimen", async () => {
    mockApi({
      "GET /api/items/7": new Response(JSON.stringify({ detail: "no specimen with id 7" }), {
        status: 404,
      }),
      "GET /api/vocabulary": vocabulary,
    });
    renderSpecimen();
    expect(await screen.findByText("No such specimen.")).toBeInTheDocument();
  });
});
