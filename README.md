# POS Kitchen Preparation & Order Tracking (Odoo 19)

Adds a live kitchen workflow to Point of Sale, for cashier orders and QR (mobile) / kiosk self-orders.

## What it does

| Who | What they get |
|---|---|
| **Kitchen** | *Point of Sale › Orders › Kitchen Display*: live board (New → Preparing → Ready), arrives instantly over the bus, sound alerts, per-item tick-off, timers that turn orange/red, notes, recall of served orders. |
| **Cashier / waiter** | A sticky alert + bell in the POS when an order is ready ("Order #12 is ready – Terrace, 7"). |
| **QR customer** | Live status on the self-order confirmation page and "My orders", a toast + vibration when ready, and a public tracking page `/pos-kitchen/track/<order token>` (auto-refresh, optional browser notification/sound). Optional "Your order is ready" email. |

## Free push notifications (Web Push)

QR customers tap **"Notify me when it's ready"** (confirmation page or tracking page). When the kitchen
presses **Ready**, their phone shows a system notification even if the page is closed; tapping it opens the
tracking page.

* Free: uses the browser's standard Web Push with Odoo's own VAPID keys (the ones the `mail` module
  generates). No provider, account or extra Python package.
* Needs **HTTPS** (except on `localhost` for testing).
* Android / desktop Chrome, Edge, Firefox: works directly.
* iPhone / iPad (iOS 16.4+): only after the customer adds the page to the Home Screen and opens it from
  there; otherwise they keep the in-page alert.
* Private / incognito windows can't receive push; the page then falls back to in-page alerts.
* Subscriptions are deleted when the order is served, when a browser unsubscribes, and after 2 days.
* Toggle: POS Settings › *Push notification when ready*.

## When does an order reach the kitchen?

Setting *Send to kitchen* (POS Settings › Kitchen Display & Order Tracking):

* **When sent to the kitchen** (default)
  * Cashier orders: when the cashier presses **Send** (only the quantities sent are shown), or when paid.
    The Send button appears without any kitchen printer; products need a POS category to be counted on it.
  * QR mobile orders with *Pay after: meal*: immediately.
  * QR orders paid at the counter (*pay after each order*) and kiosk orders: once paid.
    Tick **Send QR orders to the kitchen before payment** to send unpaid QR orders immediately.
* **Only when paid**: every order waits for its payment.

The cashier POS also shows an alert for every new QR order ("waiting for payment" when it is not in the
kitchen yet). If items are added after an order was marked Ready, it goes back to *New* with an
"Order updated" flag.

## No alert when an order comes in?

1. The alert (pop-up, sound, pulsing card) is on the **Kitchen Display** screen. Keep it open on the kitchen
   device, on the right point of sale (its name is at the top left).
2. Sound: browsers only play sound after one tap on the page. An orange bar asks for it when needed. The
   *Sound on/off* button must show "Sound on".
3. A badge **Live updates off – auto-refreshing** means the websocket is not reaching Odoo (typically
   `workers > 0` without a reverse-proxy route `/websocket` to the gevent port). The board then refreshes
   itself every 8 seconds and still alerts; fix the proxy to make it instant.
4. Check the rules above: an unpaid order the cashier has not sent, or an unpaid QR order, is not in the
   kitchen yet.

## Install

1. Copy `pos_kitchen_order_tracking` into your addons path.
2. Update the apps list, install **POS Kitchen Preparation & Order Tracking**
   (depends on `pos_self_order`, which installs `pos_restaurant`).
3. POS › Configuration › Settings › *Kitchen Display & Order Tracking*: tune the options, click **Open Kitchen Display**.
4. Open the display on the kitchen screen/tablet, click **Sound off** once to enable sound (browsers need a click).

## Notes

* Built for Odoo 19.0 Community; works alongside Enterprise but is independent of Odoo's own Preparation Display.
* The kitchen channel is a secret per-POS token; the QR channel only carries order uuid, status, number and table name.
* Tests: `odoo-bin -d <db> -i pos_kitchen_order_tracking --test-tags=/pos_kitchen_order_tracking --stop-after-init`
