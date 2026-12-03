# POS Kitchen Preparation & Order Tracking

User Manual  
Configuration and daily use  
Odoo 19.0 (Point of Sale)  
Module: pos_kitchen_order_tracking  
Audience: restaurant owners, managers, kitchen staff and cashiers  
November 2026  

## Contents

- [1. Introduction](#1-introduction)
  - [1.1 Who uses what](#11-who-uses-what)
  - [1.2 How an order travel](#12-how-an-order-travel)
- [2. Requirements](#2-requirements)
- [3. Configuration](#3-configuration)
  - [3.1 Settings reference](#31-settings-reference)
  - [3.2 When does an order reach the kitchen?](#32-when-does-an-order-reach-the-kitchen)
- [4. Kitchen Display](#4-kitchen-display)
  - [4.1 Opening the Kitchen Display](#41-opening-the-kitchen-display)
  - [4.2 Choosing the point of sale](#42-choosing-the-point-of-sale)
  - [4.3 The board](#43-the-board)
  - [4.4 Reading an order card](#44-reading-an-order-card)
  - [4.5 Buttons on a card](#45-buttons-on-a-card)
  - [4.6 Ticking items](#46-ticking-items)
  - [4.7 Served orders and recall](#47-served-orders-and-recall)
  - [4.8 Sound alerts](#48-sound-alerts)
- [5. Customer: QR self-ordering](#5-customer-qr-self-ordering)
  - [5.1 Order confirmation page](#51-order-confirmation-page)
  - [5.2 Ready message](#52-ready-message)
  - [5.3 My orders](#53-my-orders)
  - [5.4 Order tracking page](#54-order-tracking-page)
  - [5.5 "Alert me when it's ready"](#55-alert-me-when-its-ready)

## 1. Introduction

POS Kitchen Display & Order Tracking adds a live kitchen workflow to Odoo Point of Sale. Every order taken by a cashier, by a customer on their phone (QR self-ordering) or on a kiosk appears on a kitchen screen. The kitchen moves each order through **Received → Preparing → Ready → Served**, and the customer is told the moment the food is ready.

No kitchen printer, external service or extra subscription is needed. Everything runs inside your Odoo database.

### 1.1 Who uses what

| **Who** | **Where** | **What they get** |
|---|---|---|
| Kitchen staff | Kitchen Display (tablet or screen in the kitchen) | Live board of orders in three columns, sound alerts, timers that turn orange and red, notes, tick-off of each item, recall of served orders. |
| Cashier / waiter | Odoo POS app | A **Send** button that sends the order to the kitchen without a kitchen printer, a sticky alert when an order is ready, and an alert for every new QR order. |
| Customer (QR order) | Their own phone | Live status on the order confirmation page and in My orders, a message when the order is ready, a public tracking page and an optional push notification. |
| Manager | Odoo back office | Settings per point of sale, the kitchen status and preparation time of every order, filters and buttons to act on an order manually. |

*Table 1. Users and the features they see*

### 1.2 How an order travel

1. The customer places a QR order or the cashier presses **Send** (or takes the payment),
2. The order appears on the Kitchen Display in the **New** column.
3. The cook presses **Start**: the card moves to **Preparing** and its timer keeps running.
4. The cook presses **Ready**: the card moves to **Ready**, the cashier gets an alert and the customer is notified.
5. The waiter serves the food, or the customer picks it up, and the kitchen presses **Served / Picked up**.

## 2. Requirements

| **Item** | **Requirement** |
|---|---|
| Odoo | Odoo 19.0 Community or Enterprise. The module is independent of the Enterprise Preparation Display. |
| Apps | Point of Sale and POS Self Order. They are installed automatically with the module; POS Self Order also installs POS Restaurant. |
| Kitchen device | Any tablet, PC or TV with a modern browser (Chrome, Edge, Firefox, Safari), logged in to Odoo with a Point of Sale user. |
| Live updates | The browser must reach the Odoo websocket. When Odoo runs with workers behind a reverse proxy, the /websocket route must be forwarded to the gevent (longpolling) port. Without it the board still works and refreshes itself every 8 seconds. |
| Push notifications | The site must use HTTPS. Customers need a browser that supports Web Push. |

*Table 2. System requirements*

## 3. Configuration

All options are set per point of sale in **Point of Sale › Configuration › Settings**. Choose the point of sale in the **Point of Sale** field at the top of the page; the options below then apply to that point of sale only. Typing *Kitchen* in the search box shows only the related settings.

![Figure 1](POS_Kitchen_User_Manual_images/image1.png)

*Figure 1. Point of Sale settings, block Kitchen Display & Order Tracking (search: Kitchen). The numbers are explained in Table 3*

### 3.1 Settings reference

| **No.** | **Setting** | **Default** | **What it does** |
|---|---|---|---|
| **1** | Point of Sale | — | Choose the point of sale to set up. All options below apply to this point of sale only. |
| **2** | Kitchen Display & Order Tracking | On | Main switch for this point of sale. When it is off, no order is sent to the kitchen, the point of sale is not offered on the Kitchen Display, and customers see no kitchen status. The other options are hidden while it is off. |
| **3** | Send to kitchen | As soon as ordered (before payment) | When an order appears in the kitchen. See section 3.2 for the exact rules. |
| **4** | → Open Kitchen Display | — | Link that opens the Kitchen Display of this point of sale in full screen. |
| **5** | Warning after (min) | 10 | An order card turns **orange** after this many minutes in the kitchen. 0 disables the warning colour. |
| **6** | Late after (min) | 20 | An order card turns **red** after this many minutes. 0 disables the late colour. |
| **7** | Keep served orders (min) | 15 | How long served or picked-up orders stay available on the Kitchen Display, so they can be recalled. |
| **8** | Push notification when ready | On | Lets QR customers subscribe to a free browser notification that arrives when the order is ready. |
| **9** | Save | — | Applies the changes. |

*Table 3. Kitchen settings of a point of sale (numbers in Figure 1)*

Click **Save** at the top of the page to apply the changes.

### 3.2 When does an order reach the kitchen?

| **Order type** | **As soon as ordered (before payment)** | **Only when paid** |
|---|---|---|
| Cashier order (POS) | When the cashier presses **Send**. Only the quantities sent are shown. Also, when the order is paid. | When the order is paid. |
| QR order on the customer's phone | Immediately when the customer places the order. | When the order is paid. |
| Kiosk order | When the order is paid on the kiosk. | When the order is paid. |
| Refund | Never sent. | Never sent. |

*Table 4. Rules of the Send to kitchen setting*

- If items are added or changed after the kitchen received the order, the card shows **Order updated**. If it was already Ready or Served, it goes back to the New column.
- If an order already in the kitchen is cancelled in the POS, its card shows **CANCELLED – do not prepare** until the kitchen dismisses it.
- With **Only when paid**, a staff can still send an unpaid order manually with the **Send to Kitchen** button on the order form in the back office.

## 4. Kitchen Display

The Kitchen Display is a full-screen page of the Odoo back office. Open it on the device in the kitchen and leave it open during service.

### 4.1 Opening the Kitchen Display

There are two ways to open it:

- **Menu:** Point of Sale › Orders › **Kitchen Display**. Use this on the kitchen device every day.
- **Settings:** the **→ Open Kitchen Display** link in the settings (Figure 1) opens the display of the selected point of sale directly.

![Figure 2](POS_Kitchen_User_Manual_images/image2.png)

*Figure 2. Menu Point of Sale › Orders › Kitchen Display*

### 4.2 Choosing the point of sale

The first time the display is opened on a device, it asks which point of sale this kitchen screen serves. Only points of sale with the kitchen feature switched on are listed; *No open session* means no POS session is open yet. The choice is remembered on this device, so the board opens directly next time. Use the ⇄ button in the header to choose another point of sale.

![Figure 3](POS_Kitchen_User_Manual_images/image3.png)

*Figure 3. Choosing the point of sale served by this screen*

### 4.3 The board

Orders are shown in three columns, oldest first: **New**, **Preparing** and **Ready**. Each column shows its number of orders.

![Figure 4](POS_Kitchen_User_Manual_images/image4.png)

*Figure 4. Kitchen Display. The numbers are explained in Table 5*

| **No.** | **Part of the screen** | **Meaning** |
|---|---|---|
| **1** | **Point of sale name and N active** | The point of sale this screen serves, and the number of orders in New, Preparing and Ready. |
| **2** | **Clock and header buttons** | Clock: current time.<br>Sound on / Sound off: turns the sound alerts on or off on this device.<br>Served (N): shows or hides the strip of recently served orders (4.7).<br>Full-screen button: switches the browser to full screen.<br>⇄: choose another point of sale.  ×: close the display and return to the Point of Sale dashboard. |
| **3** | **Sound bar** | Browsers only allow sound after someone touches the page. Tap anywhere once to turn the sound alerts on (4.8). |
| **4** | **Served strip** | Orders served in the last Keep served orders (min) minutes. Click Recall to bring an order back to the Ready column (4.7). |
| **5** | **New column** | Orders just received, oldest first. The badge on the right is the number of orders. Start moves an order to Preparing; Ready skips Preparing. |
| **6** | **Preparing column** | Orders being prepared. ↺ moves an order back to New; Ready moves it to Ready. A red timer means the order is late. |
| **7** | **Ready column** | Orders waiting to be served or picked up. ↺ moves an order back to Preparing; Served / Picked up removes it from the board. |

*Table 5. Parts of the Kitchen Display (numbers in Figure 4)*

When the live connection is down, the badge Live updates off – auto-refreshing appears next to N active. The board then refreshes itself every 8 seconds and still alerts.

### 4.4 Reading an order card

![Figure 5](POS_Kitchen_User_Manual_images/image5.png)

*Figure 5. Order card of a QR order in the New column*

| **Part of the card** | **Meaning** |
|---|---|
| #10 | Order number, the same number the customer sees. |
| Counter / QR Order / Kiosk | Where the order comes from. |
| Dine In, Takeout … | Order type (preset) chosen by the cashier or the customer. |
| Unpaid | The order has not been paid yet. |
| Timer (mm:ss) | Time since the kitchen received the order. It stops when the order is Ready. |
| Pickup hh:mm | Requested pickup time, when the order type has one. |
| Table / customer | Table name (for example *Main Floor, 4*) and customer name. |
| Order updated | Items were added or changed after the kitchen received the order. |
| Notes | Yellow boxes: the customer's note and the internal note of the cashier. |
| Item lines | Quantity, product, options (attributes) and the note of each line. Combo items are indented. |
| Check box | Tap a line to tick it when it is prepared (4.6). |

*Table 6. Information on an order card*

| **Colour of the card's top bar** | **Meaning** |
|---|---|
| Blue | On time. |
| Orange | Waiting longer than *Warning after (min)*. |
| Red (timer red) | Waiting longer than *Late after (min)*. |
| Green | Ready. |
| Red card, CANCELLED | The order was cancelled. Do not prepare it. |

*Table 7. Card colors*

A new card pulses for 20 seconds so the kitchen notices it.

### 4.5 Buttons on a card

| **Column** | **Buttons** | **Result** |
|---|---|---|
| New | **Start** · **Ready** | Start moves the order to Preparing. Ready skips Preparing. |
| Preparing | **↺** · **Ready** | ↺ moves it back to New. Ready moves it to Ready. |
| Ready | **↺** · **Served / Picked up** | ↺ moves it back to Preparing. Served removes it from the board (it stays in the Served strip). |
| Cancelled card | **Dismiss** | Removes the card from this screen. |

*Table 8. Card buttons by status*

When an order becomes **Ready**, all its items are ticked, the cashier POS shows an alert, and the customer's phone shows the ready message (and a push notification if they subscribed).

### 4.6 Ticking items

Tap an item line to tick it when it is prepared; tap again to untick it. Ticks are saved and appear on every screen showing the same order. Ticking does not change the order status.

### 4.7 Served orders and recall

Click **Served (N)** to show the orders served in the last *Keep served orders (min)* minutes. Click **Recall** on an order to bring it back to the Ready column, for example when it was marked served by mistake.

![Figure 6](POS_Kitchen_User_Manual_images/image6.png)

*Figure 6. Strip of recently served orders with the Recall button*

### 4.8 Sound alerts

The display beeps for a new order, an updated order and a cancelled order, and shows a message in the corner. Browsers only allow sound after someone has touched the page: if an orange bar asks you to *tap anywhere on this screen*, tap once. The Sound on / off choice is remembered on the device.

## 5. Customer: QR self-ordering

These features appear when the point of sale uses QR self-ordering on the customer's phone (Self Ordering mode *QR menu + Ordering*).

### 5.1 Order confirmation page

After ordering, the confirmation page shows three steps, **Received**, **Preparing** and **Ready**, that update live while the page is open. The **Track my order** button opens the tracking page (5.4) in a new tab.

![Confirmation page](POS_Kitchen_User_Manual_images/image7.png)

**Confirmation page**

![Ready message](POS_Kitchen_User_Manual_images/image8.png)

**Ready message**

*Figure 7. QR app: live kitchen status on the confirmation page, and the message shown when the order is ready*

### 5.2 Ready message

When the kitchen presses Ready, the customer's phone vibrates and shows a message that stays on screen: *Your order #N is ready, we are bringing it to your table.* (table service) or *Your order #N is ready! Please pick it up at the counter.*

### 5.3 My orders

On the **My orders** page of the QR app, each order shows a colored kitchen status badge (Received, Preparing, Ready, Served, Cancelled) and a map-pin link to its tracking page.

### 5.4 Order tracking page

Each order has its own tracking page at https://&lt;your-odoo&gt;/pos-kitchen/track/&lt;order token&gt;. It needs no login and only shows that order. It contains the shop name, the order number, a status message, four steps with times, the items, the table, the order type and the receipt reference. Prices and internal notes are never shown.

![Received](POS_Kitchen_User_Manual_images/image9.png)

**Received**

![Being prepared](POS_Kitchen_User_Manual_images/image10.png)

**Being prepared**

![Ready](POS_Kitchen_User_Manual_images/image11.png)

**Ready**

*Figure 8. Tracking page in its three main states*

The page updates itself every 5 seconds (every 15 seconds when it is in the background). When the order becomes ready the page turns green, and if alerts were switched on the phone vibrates and plays a chime.

### 5.5 "Alert me when it's ready"

The button asks the browser for permission to show notifications. When *Push notification when ready* is on and the site uses HTTPS, the customer then receives a system notification when the order is ready, even if the page or the browser was closed. Tapping the notification opens the tracking page.

| **Situation** | **What happens** |
|---|---|
| Android, Windows, macOS (Chrome, Edge, Firefox) | Push notification works directly. |
| iPhone / iPad (iOS 16.4 or later) | Only after the customer adds the page to the Home Screen and opens it from there. Otherwise, the page explains this and keeps in-page alerts. |
| Private / incognito window | No push. The page keeps in-page alerts (vibration, chime) while it is open. |
| Notifications blocked | The page asks the customer to keep it open instead. |

*Table 9. Push notification support*

Subscriptions are deleted when the order is served, and in any case after 2 days.
