/* HTML always goes to the network first so the app's existing version check
 * can safely reload into the newest build. The worker owns no asset cache. */
self.addEventListener("install", (event) =>
  event.waitUntil(self.skipWaiting()),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(self.clients.claim()),
);

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || request.mode !== "navigate") return;
  const url = new URL(request.url);
  if (
    url.origin !== self.location.origin ||
    !["/", "/index.html"].includes(url.pathname)
  )
    return;

  // Media ranges, catalog data and version.json bypass the worker.
  event.respondWith(
    fetch(request, { cache: "no-cache" }).catch(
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
});
