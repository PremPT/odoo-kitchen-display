# -*- coding: utf-8 -*-
import json

import odoo.tests
from odoo.addons.pos_self_order.tests.self_order_common_test import SelfOrderCommonTest


@odoo.tests.tagged("post_install", "-at_install")
class TestKitchenTracking(SelfOrderCommonTest):

    def setUp(self):
        super().setUp()
        self.pos_config.write({"kitchen_tracking_enabled": True, "kitchen_send_on": "auto"})

    def make_order(self, paid=True, lines=None):
        # create an order on table 1, default: 2 x Coca-Cola
        if not self.pos_config.current_session_id:
            self.pos_config.with_user(self.pos_user).open_ui()
            self.pos_config.current_session_id.set_opening_control(0, "")
        lines = lines or [(self.cola, 2)]
        payments = [{"payment_method_id": self.bank_payment_method.id}] if paid else []
        order, _ = self.create_backend_pos_order({
            "order_data": {"table_id": self.pos_table_1.id},
            "line_data": [{"qty": qty, "price_unit": p.lst_price, "product_id": p.id} for p, qty in lines],
            "payment_data": payments,
        })
        return order

    def press_order_button(self, order, qty):
        # the POS saves what was sent to the kitchen in this field
        change = {"lines": {"k1": {"uuid": order.lines[0].uuid, "quantity": qty}}, "metadata": {}}
        order.write({"last_order_preparation_change": json.dumps(change)})

    def kitchen_screen(self):
        # same data the kitchen display loads
        return self.pos_config.kitchen_get_display_data()["orders"]

    def kitchen_items(self, order):
        # items of one order on the kitchen screen: [(product name, qty)]
        data = next(o for o in self.kitchen_screen() if o["id"] == order.id)
        Line = self.env["pos.order.line"]
        return sorted((Line.browse(i["id"]).product_id.name, i["qty"]) for i in data["items"])

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    def test_paid_order_flow(self):
        order = self.make_order(paid=True)
        self.assertEqual(order.kitchen_state, "new")

        order.action_kitchen_start()
        self.assertEqual(order.kitchen_state, "preparing")

        order.action_kitchen_ready()
        self.assertEqual(order.kitchen_state, "ready")

        order.action_kitchen_recall()
        self.assertEqual(order.kitchen_state, "preparing")

        order.action_kitchen_ready()
        self.assertEqual(order.kitchen_state, "ready")

        order.action_kitchen_done()
        self.assertEqual(order.kitchen_state, "done")

    # -----
    def test_order_waits_send(self):
        order = self.make_order(paid=False)
        self.assertEqual(order.kitchen_state, "none")

        self.press_order_button(order, qty=1)
        self.assertEqual(order.kitchen_state, "new")
        self.assertEqual(order._kitchen_serialize()["items"][0]["qty"], 1)

    # -----
    def test_paid_only_mode(self):
        self.pos_config.kitchen_send_on = "paid"

        order = self.make_order(paid=False)
        self.assertEqual(order.kitchen_state, "none")

        self.press_order_button(order, qty=2)
        self.assertEqual(order.kitchen_state, "none")

    # -----
    def test_cancel_order(self):
        order = self.make_order(paid=False)
        self.press_order_button(order, qty=2)
        order.write({"state": "cancel"})
        self.assertEqual(order.kitchen_state, "cancel")

    # -----
    def test_tracking_page(self):
        order = self.make_order(paid=True)
        url = "/pos-kitchen/track/" + order.access_token

        self.assertEqual(self.url_open(url).status_code, 200)
        self.assertEqual(self.url_open(url + "/status").json()["kitchen_state"], "new")

        order.action_kitchen_start()
        self.assertEqual(self.url_open(url + "/status").json()["kitchen_state"], "preparing")

        order.action_kitchen_ready()
        self.assertEqual(self.url_open(url + "/status").json()["kitchen_state"], "ready")

        order.action_kitchen_recall()
        self.assertEqual(self.url_open(url + "/status").json()["kitchen_state"], "preparing")

        order.action_kitchen_done()
        self.assertEqual(self.url_open(url + "/status").json()["kitchen_state"], "done")

        self.assertEqual(self.url_open("/pos-kitchen/track/wrong-token").status_code, 404)

    # ----- Disable module
    def test_tracking_disabled(self):
        self.pos_config.kitchen_tracking_enabled = False
        order = self.make_order(paid=True)
        self.assertEqual(order.kitchen_state, "none")

    # ----- Kitchen receives correct items and qty (multiple items)
    def test_kitchen_items_and_qty(self):
        order = self.make_order(lines=[(self.cola, 2), (self.fanta, 3), (self.ketchup, 1)])
        self.assertEqual(self.kitchen_items(order), [("Coca-Cola", 2), ("Fanta", 3), ("Ketchup", 1)])

    # ----- Queue has more orders than the kitchen screen
    def test_queue_more_than_screen(self):
        orders = [self.make_order(lines=[(self.cola, n)]) for n in range(1, 16)]  # 15 orders

        # all 15 on the screen, first in first out
        self.assertEqual([o["id"] for o in self.kitchen_screen()], [o.id for o in orders])
        # each order keeps its own qty
        for n, order in enumerate(orders, start=1):
            self.assertEqual(self.kitchen_items(order), [("Coca-Cola", n)])

    # ----- Only the clicked order changes state
    def test_state_on_clicked_order(self):
        a, b, c = self.make_order(), self.make_order(), self.make_order()

        b.action_kitchen_start()
        self.assertEqual([a.kitchen_state, b.kitchen_state, c.kitchen_state], ["new", "preparing", "new"])

        c.action_kitchen_start()
        c.action_kitchen_ready()
        self.assertEqual([a.kitchen_state, b.kitchen_state, c.kitchen_state], ["new", "preparing", "ready"])

        c.action_kitchen_done()
        b.action_kitchen_recall()
        self.assertEqual([a.kitchen_state, b.kitchen_state, c.kitchen_state], ["new", "new", "done"])
