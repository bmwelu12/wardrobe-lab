import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Template } from "../../api/client";
import {
  makeBoard,
  makeFootageScene,
  makeItem,
  makeMedia,
  makeScene,
  mockApi,
} from "../../test/mockApi";
import { StudioPage } from "./StudioPage";

const templates: Template[] = [
  {
    name: "title",
    label: "Title card",
    needs_item: false,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    needs_media: false,
    animated: false,
    default_text: {},
  },
  {
    name: "specimen",
    label: "Specimen card",
    needs_item: true,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    needs_media: false,
    animated: false,
    default_text: {},
  },
  {
    name: "colour",
    label: "Colour extraction",
    needs_item: true,
    needs_colour: true,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    needs_media: false,
    animated: true,
    default_text: {},
  },
  {
    name: "footage",
    label: "Your footage",
    needs_item: false,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    needs_media: true,
    animated: false,
    default_text: { caption: "" },
  },
  {
    name: "closing",
    label: "Closing card",
    needs_item: false,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    needs_media: false,
    animated: false,
    default_text: {},
  },
];

describe("StudioPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("starts the Experiment 001 storyboard from the server's default", async () => {
    let boards: unknown[] = [];
    const built = makeBoard([
      makeFootageScene(1, null),
      makeScene(2, "title", { transition: "dissolve" }),
      makeFootageScene(3, null),
      makeScene(4, "closing"),
    ]);
    const { calls } = mockApi({
      "GET /api/studio/storyboards": () => boards,
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
      "POST /api/studio/storyboards/default": () => {
        boards = [built];
        return built;
      },
    });
    render(<StudioPage />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Start the Experiment 001 storyboard" }),
    );
    await screen.findByRole("list", { name: "Scenes" });
    expect(
      calls.some(
        (c) => c.method === "POST" && c.path === "/api/studio/storyboards/default?experiment=e001",
      ),
    ).toBe(true);
    // Placeholders block the video; the reasons are listed.
    expect(screen.getByRole("button", { name: "MP4 · whole board" })).toBeDisabled();
    expect(screen.getByText(/Bundle blocked by scenes 1, 3/)).toBeInTheDocument();
    expect(screen.getByText(/Blocked: Your footage here/)).toBeInTheDocument();
  });

  it("reorders scenes with Alt + arrow keys and keeps focus on the moved scene", async () => {
    const scenes = [makeScene(1, "title"), makeScene(2, "colour"), makeScene(3, "closing")];
    const { calls } = mockApi({
      "GET /api/studio/storyboards": [makeBoard(scenes)],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
      "PUT /api/studio/storyboards/1/order": ({ body }: { body: unknown }) => {
        const ids = (body as { scene_ids: number[] }).scene_ids;
        return makeBoard(ids.map((id) => scenes.find((s) => s.id === id)!));
      },
    });
    render(<StudioPage />);
    const first = await screen.findByRole("button", { name: /01 · Title card/ });
    first.focus();
    fireEvent.keyDown(first, { key: "ArrowDown", altKey: true });
    await screen.findByRole("button", { name: /02 · Title card/ });
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ scene_ids: [2, 1, 3] });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /02 · Title card/ })).toHaveFocus(),
    );
    // Without Alt the arrows do nothing.
    fireEvent.keyDown(screen.getByRole("button", { name: /02 · Title card/ }), {
      key: "ArrowDown",
    });
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1);
  });

  it("shows the board length against the 30–60 s range", async () => {
    mockApi({
      "GET /api/studio/storyboards": [
        makeBoard([makeScene(1, "title"), makeScene(2, "closing", { transition: "dissolve" })]),
      ],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
    });
    render(<StudioPage />);
    const meter = await screen.findByTestId("length-meter");
    // 4 s + 4 s, less a 0.4 s dissolve.
    expect(meter).toHaveTextContent(
      "7.6 s · 228 frames at 30 fps · 22.4 s under the 30–60 s range",
    );
    expect(meter).toHaveAttribute("role", "alert");
  });

  it("puts your clip under a scene, trims it and mutes it", async () => {
    const clip = makeMedia(7, "video");
    let scene = makeScene(1, "title");
    const { calls } = mockApi({
      "GET /api/studio/storyboards": [makeBoard([scene])],
      "GET /api/studio/storyboards/1": () => makeBoard([scene]),
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [clip],
      "PATCH /api/studio/scenes/1": ({ body }: { body: unknown }) => {
        const b = body as Partial<typeof scene>;
        scene = {
          ...scene,
          ...b,
          data: b.media_id
            ? { ...scene.data, media: makeFootageScene(9, clip).data.media }
            : scene.data,
        };
        return scene;
      },
    });
    render(<StudioPage />);
    fireEvent.change(await screen.findByLabelText("Backdrop: your clip or photo"), {
      target: { value: "7" },
    });
    await screen.findByLabelText(/Clip in/);
    fireEvent.blur(screen.getByLabelText(/Clip in/), { target: { value: "0.5" } });
    await waitFor(() =>
      expect(calls.some((c) => (c.body as { trim_in_ms?: number })?.trim_in_ms === 500)).toBe(true),
    );
    fireEvent.click(screen.getByLabelText("Mute the clip’s sound"));
    await waitFor(() =>
      expect(calls.some((c) => (c.body as { mute?: boolean })?.mute === true)).toBe(true),
    );
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ media_id: 7 });
  });

  it("blocks export of a scene whose source is gone, and of the bundle", async () => {
    const broken = makeScene(2, "specimen", {
      status: "broken",
      issues: [{ level: "block", message: "mask v2 of No. 003 no longer exists" }],
    });
    mockApi({
      "GET /api/studio/storyboards": [makeBoard([makeScene(1, "title"), broken])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
    });
    render(<StudioPage />);
    // The title scene is selected first and may be exported on its own.
    expect(await screen.findByRole("button", { name: "PNG" })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Stills bundle/ })).toBeDisabled();
    expect(screen.getByText(/Bundle blocked by scene 2/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /02 · Specimen card/ }));
    expect(screen.getByRole("button", { name: "PNG" })).toBeDisabled();
    expect(screen.getByText("Blocked: mask v2 of No. 003 no longer exists")).toBeInTheDocument();
  });

  it("offers to update a stale scene to the current measurements", async () => {
    const stale = makeScene(1, "specimen", {
      status: "stale",
      issues: [{ level: "warn", message: "mask v3 is newer" }],
    });
    const { calls } = mockApi({
      "GET /api/studio/storyboards": [makeBoard([stale])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
      "POST /api/studio/scenes/1/update-bindings": { ...stale, status: "ok", issues: [] },
    });
    render(<StudioPage />);
    expect(await screen.findByText("Note: mask v3 is newer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Update to the current measurements" }));
    await waitFor(() => expect(screen.queryByText("Note: mask v3 is newer")).toBeNull());
    expect(calls.some((c) => c.path === "/api/studio/scenes/1/update-bindings")).toBe(true);
  });

  it("lets a specimen card show another photograph of the specimen", async () => {
    const base = makeScene(1, "specimen");
    const scene = { ...base, bindings: { ...base.bindings, item: 4, photo: 4 } };
    const item = makeItem(4);
    const detail = { ...item.photos[0]!, id: 30, kind: "detail" as const, is_primary: false };
    const { calls } = mockApi({
      "GET /api/studio/storyboards": [makeBoard([scene])],
      "GET /api/items": [],
      "GET /api/items/4": { ...item, photos: [...item.photos, detail] },
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
      "PUT /api/studio/scenes/1/photo": { ...scene, bindings: { ...scene.bindings, photo: 30 } },
    });
    render(<StudioPage />);
    const picker = await screen.findByLabelText("Photograph shown");
    expect(picker).toHaveValue("4");
    fireEvent.change(picker, { target: { value: "30" } });
    await waitFor(() =>
      expect(calls.find((c) => c.path === "/api/studio/scenes/1/photo")?.body).toEqual({
        photo_id: 30,
      }),
    );
    await waitFor(() => expect(screen.getByLabelText("Photograph shown")).toHaveValue("30"));
  });

  it("flags a number typed into a caption", async () => {
    mockApi({
      "GET /api/studio/storyboards": [makeBoard([makeScene(1, "colour")])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "GET /api/studio/media": [],
    });
    render(<StudioPage />);
    const caption = await screen.findByLabelText("caption");
    fireEvent.change(caption, { target: { value: "About 80% tan." } });
    // Under the field, and repeated in the export panel.
    expect(screen.getByRole("note")).toHaveTextContent("“80%” typed by hand");
    expect(screen.getAllByText(/“80%” typed by hand/)).toHaveLength(2);
  });
});
