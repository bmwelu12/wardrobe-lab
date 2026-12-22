import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Item, Photo } from "../../../api/client";
import { makeItem, mockApi, vocabulary } from "../../../test/mockApi";
import { reviewBacklog } from "../../archive/ArchivePage";
import { SpecimenPage } from "../SpecimenPage";
import { photoView, selectedPhoto } from "./photos";

afterEach(() => vi.unstubAllGlobals());

/** No. 007 with a front (primary, photo 7) and a detail (photo 21) that needs review. */
function twoPhotos(): Item {
  const item = makeItem(7, { name: "Leopard coat" });
  const front = item.photos[0]!;
  const detail: Photo = {
    ...front,
    id: 21,
    kind: "detail",
    is_primary: false,
    files: {
      working: "/api/items/7/files/working?photo=21",
      thumb: "/api/items/7/files/thumb?photo=21",
    },
    provenance: { ...front.provenance, original_filename: "detail.jpg", working_width: 1024 },
    isolation: {
      state: "ok",
      review: "needs_review",
      review_note: "Automatic mask, not reviewed.",
      current: null,
    },
  };
  return {
    ...item,
    photos: [front, detail],
    review: { state: "needs_review", photo_id: 21, photos_to_review: 2 },
    aggregate: {
      ...item.aggregate,
      state: "ok",
      reason: null,
      colour_photo_ids: [7],
      print_photo_id: 21,
      palette: [
        { hex: "#C49A6C", share: 0.8, name: "tan" },
        { hex: "#1C1410", share: 0.2, name: "black" },
      ],
    },
  };
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/specimens/:id" element={<SpecimenPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("photoView and selectedPhoto", () => {
  it("swaps in another photograph's fields and leaves the primary as it is", () => {
    const item = twoPhotos();
    expect(photoView(item, item.photos[0]!)).toBe(item);
    const v = photoView(item, item.photos[1]!);
    expect(v.files.working).toContain("photo=21");
    expect(v.isolation.review).toBe("needs_review");
    expect(v.provenance.original_filename).toBe("detail.jpg");
    expect(v.record).toBe(item.record);
  });

  it("falls back to the primary for an unknown or missing id", () => {
    const item = twoPhotos();
    expect(selectedPhoto(item, 21).id).toBe(21);
    expect(selectedPhoto(item, 999).id).toBe(7);
    expect(selectedPhoto(item, null).id).toBe(7);
  });
});

describe("Specimen page with several photographs", () => {
  it("shows the strip, the aggregate naming its photographs, and the selected photo's sections", async () => {
    const { calls } = mockApi({
      "GET /api/items/7": twoPhotos(),
      "GET /api/vocabulary": vocabulary,
      "GET /api/items/7/masks": [],
      "GET /api/items/7/masks?photo=21": [],
      "GET /api/collection/print": { rows: [], metrics: [] },
    });
    renderAt("/specimens/7");
    const strip = await screen.findByTestId("photo-strip");
    expect(within(strip).getByText("Photographs · 2")).toBeInTheDocument();
    expect(
      within(strip).getByRole("button", { name: /Front\s*· photo 7\s*· primary/ }),
    ).toHaveAttribute("aria-pressed", "true");
    const agg = screen.getByTestId("aggregate");
    expect(within(agg).getByTestId("aggregate-colour")).toHaveTextContent("Front · photo 7");
    expect(within(agg).getByTestId("aggregate-print")).toHaveTextContent("Detail · photo 21");
    expect(within(agg).getByText("tan")).toBeInTheDocument();
    expect(screen.getByTestId("sections-photo")).toHaveTextContent(
      "§ 2–4 show Front · photo 7 (primary)",
    );

    fireEvent.click(within(strip).getByRole("button", { name: /Detail\s*· photo 21/ }));
    await waitFor(() =>
      expect(screen.getByTestId("sections-photo")).toHaveTextContent("Detail · photo 21:"),
    );
    expect(screen.getByAltText("Leopard coat, Detail · photo 21, working image")).toHaveAttribute(
      "src",
      "/api/items/7/files/working?photo=21",
    );
    await waitFor(() =>
      expect(calls.some((c) => c.path === "/api/items/7/masks?photo=21")).toBe(true),
    );
  });

  it("opens the photograph named in the address", async () => {
    mockApi({
      "GET /api/items/7": twoPhotos(),
      "GET /api/vocabulary": vocabulary,
      "GET /api/items/7/masks?photo=21": [],
    });
    renderAt("/specimens/7?photo=21");
    expect(await screen.findByTestId("sections-photo")).toHaveTextContent("Detail · photo 21");
  });

  it("adds a photograph with the kind chosen, and makes another primary", async () => {
    const after = twoPhotos();
    const { calls } = mockApi({
      "GET /api/items/7": makeItem(7, { name: "Leopard coat" }),
      "GET /api/vocabulary": vocabulary,
      "GET /api/items/7/masks": [],
      "POST /api/items/7/photos": after,
      "PATCH /api/photos/21": { ...after, primary_photo_id: 21 },
      "GET /api/items/7/masks?photo=21": [],
    });
    renderAt("/specimens/7");
    const strip = await screen.findByTestId("photo-strip");
    expect(screen.queryByTestId("aggregate")).not.toBeInTheDocument();
    fireEvent.change(within(strip).getByLabelText("Add a photograph of"), {
      target: { value: "back" },
    });
    const file = new File(["x"], "back.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByTestId("add-photo-input"), { target: { files: [file] } });
    await waitFor(() => expect(calls.some((c) => c.path === "/api/items/7/photos")).toBe(true));
    const post = calls.find((c) => c.path === "/api/items/7/photos")!;
    expect((post.body as FormData).get("kind")).toBe("back");
    // The new photograph is selected; make it primary.
    fireEvent.click(await screen.findByText("Make primary"));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ is_primary: true }),
    );
  });
});

describe("reviewBacklog", () => {
  it("counts a specimen whose other photograph still needs review", () => {
    const done = makeItem(1);
    done.isolation = { ...done.isolation, state: "ok", review: "analysis_complete" };
    const item = twoPhotos();
    item.isolation = { ...item.isolation, state: "ok", review: "analysis_complete" };
    expect(reviewBacklog([done])).toBe(0);
    expect(reviewBacklog([done, item])).toBe(1);
  });
});
