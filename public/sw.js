/* Only content-hashed bundles enter Cache Storage. HTTP caching is bypassed
 * for navigation and release checks regardless of the worker's own version. */
const prefix = "invarbeat-assets-";
const assets = prefix + "__INVARBEAT_RELEASE__";

self.addEventListener("install", (event) =>
  event.waitUntil(self.skipWaiting()),
);
self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      try {
        for (const name of await caches.keys()) {
          if (name.startsWith(prefix) && name !== assets)
            await caches.delete(name);
        }
      } finally {
        await self.clients.claim();
      }
    })(),
  );
});

async function hashedAsset(request) {
  const cache = await caches.open(assets).catch(() => null);
  const stored = await cache?.match(request).catch(() => null);
  if (stored) return stored;
  const response = await fetch(request);
  // A deployment rewrite may serve HTML for a missing bundle. Never save it.
  const content = response.headers.get("Content-Type") ?? "";
  if (
    response.status === 200 &&
    !response.redirected &&
    /^(text\/css|(?:application|text)\/(?:javascript|ecmascript)|font\/woff2|application\/font-woff)/i.test(
      content,
    )
  )
    await cache?.put(request, response.clone()).catch(() => {});
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (
    url.pathname === "/version.json" ||
    (/^\/releases\/\d+\.\d+\.\d+\/index\.html$/.test(url.pathname) &&
      request.mode !== "navigate")
  ) {
    event.respondWith(fetch(request, { cache: "no-store" }));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request, { cache: "no-store" }).catch(
        () =>
          new Response(
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InvarBeat</title><h1>InvarBeat</h1><p>Reconnect to the internet and reload to use InvarBeat.</p><p lang="he" dir="rtl">התחברו לאינטרנט ורעננו את העמוד כדי להשתמש ב־InvarBeat.</p></html>',
            {
              status: 503,
              headers: {
                "Content-Type": "text/html; charset=utf-8",
                "Cache-Control": "no-store",
              },
            },
          ),
      ),
    );
    return;
  }
  if (
    !request.headers.has("Range") &&
    /^\/assets\/[^/]+-[\w-]{8}\.(?:js|css|woff2)$/.test(url.pathname)
  )
    event.respondWith(hashedAsset(request));
});
