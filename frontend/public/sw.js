// Dawri service worker: shows queue alerts sent by Web Push, even with the page closed.
self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: 'Dawri', body: event.data ? event.data.text() : '' };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || 'Dawri', {
      body: data.body || '',
      tag: data.tag, // a newer alert for the same ticket replaces the older one
      renotify: Boolean(data.tag),
      requireInteraction: data.type === 'called',
      vibrate: data.type === 'called' ? [300, 150, 300, 150, 300] : [200, 100, 200],
      data: { url: data.url || '/' },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || '/', self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((windows) => {
      const open = windows.find((client) => client.url === url);
      return open ? open.focus() : self.clients.openWindow(url);
    }),
  );
});
