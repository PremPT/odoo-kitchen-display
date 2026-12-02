/** @odoo-module ignore **/
/**
 * Subscribe this browser to the free Web Push "order ready" notification.
 * Plain script (no module) so it works both on the public tracking page and
 * inside the QR self-order app. Exposes window.posKitchenPush.
 */
(function () {
    "use strict";
    if (window.posKitchenPush) {
        return;
    }
    var SW_URL = "/pos-kitchen/sw.js";
    var SW_SCOPE = "/pos-kitchen/";

    function rpc(url, params) {
        return fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", id: Date.now(), params: params || {} }),
        })
            .then(function (r) { return r.json(); })
            .then(function (res) {
                if (res.error) { throw new Error(res.error.data ? res.error.data.message : res.error.message); }
                return res.result;
            });
    }

    function b64ToBytes(b64) {
        var padded = (b64 + "===".slice((b64.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/");
        var raw = atob(padded);
        var out = new Uint8Array(raw.length);
        for (var i = 0; i < raw.length; i++) { out[i] = raw.charCodeAt(i); }
        return out;
    }

    function sameKey(buffer, bytes) {
        if (!buffer) { return false; }
        var a = new Uint8Array(buffer);
        if (a.length !== bytes.length) { return false; }
        for (var i = 0; i < a.length; i++) { if (a[i] !== bytes[i]) { return false; } }
        return true;
    }

    function waitActive(reg) {
        if (reg.active) { return Promise.resolve(reg); }
        var worker = reg.installing || reg.waiting;
        return new Promise(function (resolve) {
            worker.addEventListener("statechange", function () {
                if (worker.state === "activated") { resolve(reg); }
            });
        });
    }

    function isSupported() {
        return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window &&
            window.isSecureContext;
    }

    function isIosWithoutHomeScreen() {
        var ios = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
            (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
        var standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone;
        return ios && !standalone;
    }

    /**
     * @returns {Promise<{ok: boolean, reason?: string}>}
     *   reason: "unsupported" | "ios_home_screen" | "denied" | "error"
     */
    function subscribe(orderToken) {
        if (!isSupported()) {
            return Promise.resolve({ ok: false, reason: isIosWithoutHomeScreen() ? "ios_home_screen" : "unsupported" });
        }
        // Must be called from a click: browsers only show the permission prompt on a user gesture.
        return Notification.requestPermission().then(function (permission) {
            if (permission !== "granted") { return { ok: false, reason: "denied" }; }
            return Promise.all([
                navigator.serviceWorker.register(SW_URL, { scope: SW_SCOPE }).then(waitActive),
                rpc("/pos-kitchen/push/public-key"),
            ]).then(function (res) {
                var reg = res[0];
                var key = b64ToBytes(res[1]);
                return reg.pushManager.getSubscription().then(function (sub) {
                    if (sub && !sameKey(sub.options && sub.options.applicationServerKey, key)) {
                        return sub.unsubscribe().then(function () { return null; });
                    }
                    return sub;
                }).then(function (sub) {
                    return sub || reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
                });
            }).then(function (sub) {
                return rpc("/pos-kitchen/push/subscribe", { order_token: orderToken, subscription: sub.toJSON() });
            }).then(function (ok) {
                return ok ? { ok: true } : { ok: false, reason: "unsupported" };
            });
        }).catch(function (err) {
            console.warn("Order push subscription failed", err);
            return { ok: false, reason: "error" };
        });
    }

    window.posKitchenPush = {
        isSupported: isSupported,
        isIosWithoutHomeScreen: isIosWithoutHomeScreen,
        subscribe: subscribe,
    };
})();
