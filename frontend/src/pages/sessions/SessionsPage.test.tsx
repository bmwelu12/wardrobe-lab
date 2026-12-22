import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PhotoSession, SessionCard } from "../../api/client";
import { makeItem, mockApi } from "../../test/mockApi";
import { BasisNote } from "./BasisNote";
import { cardLine, SessionsPage } from "./SessionsPage";

afterEach(() => vi.unstubAllGlobals());

const okCard: SessionCard = {
  id: 1,
  version: 1,
  source: "item",
  source_item_id: 2,
  source_photo_id: 2,
  rect: { x: 12, y: 12, w: 72, h: 72 },
  method: "colour.correction",
  method_version: "1.0.0",
  params: {},
  status: "ok",
  refusal_reason: null,
  values: {
    kind: "measured",
    patch: { x: 23, y: 23, w: 50, h: 50 },
    mean_srgb: [140, 108, 83],
    mean_linear: [0.26, 0.15, 0.09],
    mean_lab: [47.2, 8.1, 16.3],
    l_sd: 0.41,
    clipped_share: 0,
    block_spread: 0.004,
    white_balance: [0.62, 1.07, 1.84],
    exposure: 1.21,
    gains: [0.752, 1.296, 2.231],
    target_l_star: 50,
  },
  is_current: true,
  created_at: "2026-12-21T10:00:00Z",
  file: "/api/sessions/1/cards/1/file",
};
const refused: SessionCard = {
  ...okCard,
  id: 2,
  version: 2,
  status: "refused",
  values: null,
  is_current: false,
  refusal_reason: "the patch is not uniform (L* SD 21.3 > 4.0): it is not on the card",
};

function session(over: Partial<PhotoSession> = {}): PhotoSession {
  return {
    id: 1,
    kind: "recorded",
    name: "Hall, evening",
    notes: null,
    created_at: "2026-12-21T09:00:00Z",
    item_ids: [2],
    photos: [{ photo_id: 2, item_id: 2, kind: "front" }],
    current_card: okCard,
    cards: [okCard, refused],
    ...over,
  };
}

const base2 = makeItem(2);
const session2 = { id: 1, name: "Hall, evening", corrected: true };
const item2 = {
  ...base2,
  captured_on: "2026-03-14",
  session: session2,
  photos: base2.photos.map((p) => ({ ...p, captured_on: "2026-03-14", session: session2 })),
};
const item3 = { ...makeItem(3), captured_on: null, session: null };

function routes(sessions: PhotoSession[]) {
  return {
    "GET /api/sessions": sessions,
    "GET /api/sessions/suggestions": {
      groups: [],
      undated: [{ photo_id: 3, item_id: 3, kind: "front" }],
    },
    "GET /api/items": [item2, item3],
  };
}

describe("SessionsPage", () => {
  it("shows the accepted card's measured values and a refusal with its reason", async () => {
    mockApi(routes([session()]));
    render(
      <MemoryRouter>
        <SessionsPage />
      </MemoryRouter>,
    );
    const entry = await screen.findByTestId("session-1");
    expect(within(entry).getByTestId("card-current")).toHaveTextContent(
      "v1 · in No. 002 · card L* 47.2 → 50 · gains R 0.752 G 1.296 B 2.231 · exposure × 1.210",
    );
    expect(within(entry).getByTestId("card-refused")).toHaveTextContent(
      "v2 Refused: the patch is not uniform (L* SD 21.3 > 4.0): it is not on the card · v1 is still in use.",
    );
    expect(within(entry).getByAltText("No. 002 colour-corrected")).toHaveAttribute(
      "src",
      "/api/items/2/corrected?card=1",
    );
    expect(within(entry).getByText("taken 2026-03-14")).toBeInTheDocument();
    // A session with a card cannot be deleted.
    expect(within(entry).queryByText("Delete this session")).not.toBeInTheDocument();
    expect(screen.getByText(/No date in the file: No. 003/)).toBeInTheDocument();
  });

  it("marks a card by dragging a box on a photograph in the session", async () => {
    const { calls } = mockApi({
      ...routes([session({ current_card: null, cards: [] })]),
      "POST /api/sessions/1/card": session(),
    });
    render(
      <MemoryRouter>
        <SessionsPage />
      </MemoryRouter>,
    );
    const entry = await screen.findByTestId("session-1");
    expect(entry).toHaveTextContent("no accepted grey card: measured as photographed");
    fireEvent.change(within(entry).getByLabelText("Mark the card in"), { target: { value: "2" } });
    const stage = await screen.findByTestId("card-stage");
    stage.getBoundingClientRect = () =>
      ({
        left: 0,
        top: 0,
        width: 768,
        height: 1024,
        right: 768,
        bottom: 1024,
        x: 0,
        y: 0,
      }) as DOMRect;
    fireEvent.pointerDown(stage, { clientX: 10, clientY: 20, pointerId: 1 });
    fireEvent.pointerMove(stage, { clientX: 90, clientY: 80, pointerId: 1 });
    fireEvent.pointerUp(stage, { pointerId: 1 });
    expect(screen.getByTestId("card-frame-size")).toHaveTextContent("80 × 60 px at 10, 20");
    fireEvent.click(screen.getByText("Check card"));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        photo_id: 2,
        rect: { x: 10, y: 20, w: 80, h: 60 },
      }),
    );
  });

  it("makes a session from a suggested day", async () => {
    const { calls } = mockApi({
      ...routes([]),
      "GET /api/sessions/suggestions": {
        groups: [
          {
            captured_on: "2026-03-14",
            photos: [
              { photo_id: 2, item_id: 2, kind: "front" },
              { photo_id: 3, item_id: 3, kind: "front" },
            ],
          },
        ],
        undated: [],
      },
      "POST /api/sessions": session(),
    });
    render(
      <MemoryRouter>
        <SessionsPage />
      </MemoryRouter>,
    );
    expect(await screen.findByTestId("no-sessions")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Make a session of these"));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        name: "2026-03-14",
        notes: null,
        photo_ids: [2, 3],
      }),
    );
  });
});

describe("cardLine and BasisNote", () => {
  it("reads a refused card as its reason", () => {
    expect(cardLine(refused)).toMatch(/^Refused: the patch is not uniform/);
  });

  it("shows the note only when bases are mixed", () => {
    const { rerender } = render(
      <MemoryRouter>
        <BasisNote basis={{ corrected: [], as_photographed: [1, 2], mixed: false, note: null }} />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId("basis-note")).not.toBeInTheDocument();
    rerender(
      <MemoryRouter>
        <BasisNote
          basis={{ corrected: [1], as_photographed: [2], mixed: true, note: "Mixed bases: 1 of 2" }}
        />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("basis-note")).toHaveTextContent("Mixed bases: 1 of 2");
  });
});
