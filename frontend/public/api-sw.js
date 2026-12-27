// The web app's service worker: it answers the interface's requests to /api/... (fetches
// and image URLs alike) with the local API that runs in this tab's engine worker
// (src/web/boot.tsx forwards them). Nothing is sent to any server: there is none.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith("/api/")) return;
  event.respondWith(forward(event, url));
});

const json = (status, detail) =>
  new Response(JSON.stringify({ detail }), {
    status,
    headers: { "content-type": "application/json" },
  });

async function clientFor(event) {
  if (event.clientId) {
    const client = await self.clients.get(event.clientId);
    if (client) return client;
  }
  const windows = await self.clients.matchAll({ type: "window" });
  return windows[0];
}

async function forward(event, url) {
  const client = await clientFor(event);
  if (!client) return json(503, "The Wardrobe Lab is not open in this tab.");
  const method = event.request.method.toUpperCase();
  const body =
    method === "GET" || method === "HEAD"
      ? new Uint8Array(0)
      : new Uint8Array(await event.request.arrayBuffer());
  const { port1, port2 } = new MessageChannel();
  const reply = new Promise((resolve) => (port1.onmessage = (m) => resolve(m.data)));
  client.postMessage(
    {
      kind: "wardrobe-lab-api",
      request: {
        method,
        path: url.pathname,
        query: url.search.slice(1),
        headers: [...event.request.headers.entries()],
        body,
      },
    },
    [port2, body.buffer],
  );
  const r = await reply;
  if ("error" in r) return json(500, `The engine failed: ${r.error}`);
  const empty = r.status === 204 || r.status === 304 || method === "HEAD";
  return new Response(empty ? null : r.body, { status: r.status, headers: r.headers });
}
