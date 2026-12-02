# -*- coding: utf-8 -*-
import uuid
from datetime import timedelta

from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = "pos.config"

    kitchen_tracking_enabled = fields.Boolean(
        string="Kitchen Display & Order Tracking",
        default=True,
        help="Send orders of this point of sale to the kitchen display and let customers track them.",
    )
    kitchen_send_on = fields.Selection(
        [
            ("auto", "As soon as ordered (before payment)"),
            ("paid", "Only when paid"),
        ],
        string="Send Orders to Kitchen",
        default="auto",
        required=True,
        help="As soon as ordered: cashier orders appear as soon as the cashier presses 'Order'; "
            "QR orders appear immediately when customers pay after the meal, or once paid otherwise.\n"
            "Only when paid: an order reaches the kitchen only after its payment.",
    )

    kitchen_warning_minutes = fields.Integer(
        string="Warn After (min)", default=10,
        help="Order cards turn orange after this many minutes.")
    kitchen_late_minutes = fields.Integer(
        string="Late After (min)", default=20,
        help="Order cards turn red after this many minutes.")
    kitchen_done_display_minutes = fields.Integer(
        string="Keep Served Orders (min)", default=15,
        help="How long served / picked-up orders stay visible (and can be recalled) on the kitchen display.")
    kitchen_web_push = fields.Boolean(
        string="Push Notification When Ready", default=True,
        help="Free browser push notification (Web Push) to customers who allowed it, "
            "even if they closed the page. No external provider needed.")
    kitchen_channel = fields.Char(
        string="Kitchen Bus Channel", copy=False, readonly=True,
        groups="point_of_sale.group_pos_user",
        help="Secret channel used to push live updates to the kitchen display.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _kitchen_ensure_channel(self):                                  # Return the kitchen bus channel, create it on first use
        self.ensure_one()
        config = self.sudo()
        if not config.kitchen_channel:
            config.kitchen_channel = "pos_kitchen_%s" % uuid.uuid4().hex
        return config.kitchen_channel

    def _kitchen_send(self, payload):                                   # From pos_order.py
        """Push an order update to the kitchen display(s) of this config."""
        self.ensure_one()
        channel = self._kitchen_ensure_channel()
        self.env["bus.bus"]._sendone(channel, "pos_kitchen/order_update", payload)

    def _kitchen_order_domain(self):                                    # Search domain: orders to show on the kitchen display
        self.ensure_one()
        done_since = fields.Datetime.now() - timedelta(minutes=max(self.kitchen_done_display_minutes, 0))
        return [
            ("config_id", "=", self.id),
            "|",
            ("kitchen_state", "in", ("new", "preparing", "ready")),
            "&", ("kitchen_state", "=", "done"), ("kitchen_done_at", ">=", done_since),
        ]

    # ------------------------------------------------------------------
    # RPC used by the kitchen display (backend client action)
    # ------------------------------------------------------------------
    @api.model
    def kitchen_get_configs(self):                                      # kitchen_display.js -> Get config
        configs = self.search([("kitchen_tracking_enabled", "=", True)])
        return [{
            "id": c.id,
            "name": c.name,
            "has_session": bool(c.current_session_id),
        } for c in configs]

    def kitchen_get_display_data(self):                                 # kitchen_display.js -> Load display data
        self.ensure_one()
        self.check_access("read")

        # SQL format "ORDER BY kitchen_received_at ASC, id ASC"
        orders = self.env["pos.order"].search(self._kitchen_order_domain(), order="kitchen_received_at asc, id asc")
        return {
            "config": {
                "id": self.id,
                "name": self.name,
                "channel": self._kitchen_ensure_channel(),
                "warning_minutes": self.kitchen_warning_minutes,
                "late_minutes": self.kitchen_late_minutes,
                "done_display_minutes": self.kitchen_done_display_minutes,
            },
            "orders": [o._kitchen_serialize() for o in orders],
            "server_time": fields.Datetime.to_string(fields.Datetime.now()),
        }

    def action_open_kitchen_display(self):                              # From res_config_stiitngs.py
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "pos_kitchen_display",
            "name": self.env._("Kitchen Display - %s", self.name),
            "params": {"config_id": self.id},
            "target": "fullscreen",
        }

    def _load_pos_self_data_fields(self, pos_config_id):
        fields_list = super()._load_pos_self_data_fields(pos_config_id)
        return fields_list + ["kitchen_tracking_enabled", "kitchen_web_push"]
