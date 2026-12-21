import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  coloured,
  isolated,
  makeColour,
  makeItem,
  makeMask,
  mockApi,
  vocabulary,
} from "../../test/mockApi";
import { ArchivePage } from "./ArchivePage";

const coat = makeItem(1, {
  name: "Long coat",
  type: "garment",
  category: "coat",
  print_family: "leopard",
});
const boots = makeItem(2, { type: "shoe", category: "boots", print_family: "zebra" });

function Where() {
  return <span data-testid="search">{useLocation().search}</span>;
}

function renderArchive(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          path="/"
          element={
            <>
              <ArchivePage />
              <Where />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
}

describe("ArchivePage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists specimens as plates with catalogue numbers and recorded fields", async () => {
    mockApi({ "GET /api/items": [coat, boots], "GET /api/vocabulary": vocabulary });
    renderArchive();
    const coatLink = await screen.findByRole("link", { name: /No\. 001.*Long coat/ });
    expect(coatLink).toHaveAttribute("href", "/specimens/1");
    expect(within(coatLink).getByText("Leopard")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /No\. 002.*Untitled specimen/ })).toBeInTheDocument();
    expect(screen.getByText("n = 2 specimens")).toBeInTheDocument();
    expect(within(coatLink).getByRole("img")).toHaveAttribute("src", "/api/items/1/files/thumb");
  });

  it("shows the isolated cutout once isolation succeeds, and flags problems", async () => {
    const ok = isolated(coat, makeMask(1, 1));
    const failed = isolated(
      boots,
      makeMask(2, 1, { status: "failed", quality: null, files: null }),
    );
    mockApi({ "GET /api/items": [ok, failed], "GET /api/vocabulary": vocabulary });
    renderArchive();
    const coatLink = await screen.findByRole("link", { name: /No\. 001.*Long coat/ });
    expect(within(coatLink).getByRole("img")).toHaveAttribute(
      "src",
      "/api/items/1/masks/1/files/cutout_thumb",
    );
    const bootsLink = screen.getByRole("link", { name: /No\. 002.*Untitled specimen/ });
    expect(within(bootsLink).getByRole("img")).toHaveAttribute("src", "/api/items/2/files/thumb");
    expect(within(bootsLink).getByText("Isolation failed")).toBeInTheDocument();
  });

  it("shows the measured palette under each analysed plate", async () => {
    const item = coloured(isolated(coat, makeMask(1, 1)), makeColour(1, 5));
    mockApi({ "GET /api/items": [item, boots], "GET /api/vocabulary": vocabulary });
    renderArchive();
    const link = await screen.findByRole("link", { name: /No\. 001.*Long coat/ });
    const strip = within(link).getByRole("img", {
      name: /Measured palette: #C49A6C, #1C1410, #78502F/,
    });
    expect(within(strip).getAllByTestId("palette-segment")).toHaveLength(3);
    const other = screen.getByRole("link", { name: /No\. 002.*Untitled specimen/ });
    expect(within(other).queryByRole("img", { name: /Measured palette/ })).toBeNull();
  });

  it("explains an empty archive", async () => {
    mockApi({ "GET /api/items": [], "GET /api/vocabulary": vocabulary });
    renderArchive();
    expect(await screen.findByText(/The archive is empty/)).toBeInTheDocument();
  });

  it("puts filters in the URL and sends them to the API", async () => {
    const { calls } = mockApi({
      "GET /api/items": [coat, boots],
      "GET /api/items?print_family=zebra": [boots],
      "GET /api/vocabulary": vocabulary,
    });
    renderArchive();
    await screen.findByText("n = 2 specimens");
    fireEvent.change(screen.getByLabelText("Print family"), { target: { value: "zebra" } });
    await waitFor(() =>
      expect(screen.getByTestId("search")).toHaveTextContent("?print_family=zebra"),
    );
    await waitFor(() =>
      expect(screen.queryByRole("link", { name: /Long coat/ })).not.toBeInTheDocument(),
    );
    expect(calls.some((c) => c.path === "/api/items?print_family=zebra")).toBe(true);
    expect(screen.getByText(/1 shown/)).toBeInTheDocument();
  });

  it("offers categories that exist in the archive", async () => {
    mockApi({ "GET /api/items": [coat, boots], "GET /api/vocabulary": vocabulary });
    renderArchive();
    await screen.findByText("n = 2 specimens");
    const options = within(screen.getByLabelText("Category")).getAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual(["All categories", "Boots", "Coat"]);
  });

  it("uploads files and reports added, duplicate and rejected files", async () => {
    const { calls } = mockApi({
      "GET /api/items": [coat],
      "GET /api/vocabulary": vocabulary,
      "POST /api/items": {
        created: [makeItem(3)],
        duplicates: [{ filename: "again.jpg", existing_id: 1, catalogue_number: 1 }],
        rejected: [{ filename: "notes.txt", reason: "not an image file" }],
      },
    });
    renderArchive();
    await screen.findByText("n = 1 specimen");
    const files = [new File(["a"], "a.jpg", { type: "image/jpeg" }), new File(["b"], "again.jpg")];
    fireEvent.change(screen.getByLabelText("Choose photographs to upload"), { target: { files } });
    const report = await screen.findByRole("status", { name: "Upload report" });
    expect(report).toHaveTextContent("1 added · 1 already in the archive · 1 rejected");
    expect(within(report).getByRole("link", { name: "No. 001" })).toHaveAttribute(
      "href",
      "/specimens/1",
    );
    expect(report).toHaveTextContent("notes.txt: not an image file");
    const post = calls.find((c) => c.method === "POST");
    expect((post?.body as FormData).getAll("files")).toHaveLength(2);
  });

  it("switches to the index table", async () => {
    mockApi({ "GET /api/items": [coat, boots], "GET /api/vocabulary": vocabulary });
    renderArchive();
    await screen.findByText("n = 2 specimens");
    fireEvent.click(screen.getByRole("button", { name: "Index" }));
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getAllByText("768 × 1024")).toHaveLength(2);
    expect(within(table).getByRole("link", { name: "No. 002" })).toHaveAttribute(
      "href",
      "/specimens/2",
    );
  });
});
