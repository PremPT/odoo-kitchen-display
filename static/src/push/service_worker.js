/* eslint-env serviceworker */
/* eslint-disable no-restricted-globals */
/**
 * Service worker for POS order "ready" notifications (Web Push).
 * Scope: /pos-kitchen/ — it never interferes with Odoo's own service worker.
 */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
    let data = {};
    try {
        data = event.data ? event.data.json() : {};
    } catch {
        data = { title: event.data ? event.data.text() : "" };
    }
    const options = Object.assign({ requireInteraction: true }, data.options || {});
    event.waitUntil(self.registration.showNotification(data.title || "Order update", options));
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const url = (event.notification.data && event.notification.data.url) || "/";
    event.waitUntil(
        self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
            for (const client of windows) {
                if (client.url.includes(url) && "focus" in client) {
                    return client.focus();
                }
            }
            return self.clients.openWindow(url);
        })
    );
});
