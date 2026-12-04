// Offline reading and the installable app. The logic is in src/lib/sw.ts.
import { version } from '$app/env';
import { assets, immutable } from '$app/manifest';
import { self } from '$app/service-worker';
import { createWorker } from '../lib/sw';

const worker = createWorker({
  caches: self.caches,
  fetch: (request) => self.fetch(request),
  version,
  origin: self.location.origin,
  immutable: immutable.map((file) => file.path),
  assets: assets.map((file) => file.path),
  now: () => Date.now(),
});

self.addEventListener('install', (event) => {
  // A new version takes over at once. Pages of the previous one keep finding their files, because
  // the previous version's copy is kept (see cachesToDelete), and nothing reloads by itself.
  event.waitUntil(worker.install().then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(worker.activate().then(() => self.clients.claim()));
});

self.addEventListener('fetch', (event) => {
  const answer = worker.handle(event.request, (promise) => event.waitUntil(promise));
  if (answer) event.respondWith(answer);
});
