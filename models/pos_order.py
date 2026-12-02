# -*- coding: utf-8 -*-
import json
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

KITCHEN_STATES = [
    ("none", "Not Sent"),
    ("new", "Received"),
    ("preparing", "Preparing"),
    ("ready", "Ready"),
    ("done", "Served / Picked Up"),
    ("cancel", "Cancelled"),
]
# Fields whose modification may change what the kitchen must cook.
_KITCHEN_TRIGGER_FIELDS = {"state", "lines", "last_order_preparation_change"}
_ACTIVE_STATES = ("new", "preparing", "ready")


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    kitchen_done = fields.Boolean(
        string="Prepared", copy=False,
        help="Ticked by the kitchen when this item is prepared.")

    def kitchen_toggle_done(self):
        """Called from the kitchen display to tick / untick an item."""
        for line in self:
            line.kitchen_done = not line.kitchen_done
        for order in self.order_id:
            order._kitchen_push(kitchen=True, customer=False)
        return True


class PosOrder(models.Model):
    _inherit = "pos.order"

    kitchen_state = fields.Selection(
        KITCHEN_STATES, string="Kitchen Status", default="none",
        copy=False, index=True, tracking=True)
    kitchen_received_at = fields.Datetime("Received by Kitchen", copy=False, readonly=True)
    kitchen_started_at = fields.Datetime("Preparation Started", copy=False, readonly=True)
    kitchen_ready_at = fields.Datetime("Ready At", copy=False, readonly=True)
    kitchen_done_at = fields.Datetime("Served / Picked Up At", copy=False, readonly=True)
    kitchen_updated = fields.Boolean(
        "Updated After Sending", copy=False, readonly=True,
        help="Items were added or changed after the kitchen received the order.")
    kitchen_signature = fields.Char(copy=False, readonly=True)
    kitchen_prep_minutes = fields.Integer(
        "Preparation Time (min)", compute="_compute_kitchen_prep_minutes", store=True)
    kitchen_tracking_url = fields.Char("Tracking Link", compute="_compute_kitchen_tracking_url")

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends("kitchen_received_at", "kitchen_ready_at")
    def _compute_kitchen_prep_minutes(self):
        for order in self:
            if order.kitchen_received_at and order.kitchen_ready_at:
                delta = order.kitchen_ready_at - order.kitchen_received_at
                order.kitchen_prep_minutes = int(delta.total_seconds() // 60)
            else:
                order.kitchen_prep_minutes = 0

    @api.depends("access_token")
    def _compute_kitchen_tracking_url(self):
        base_url = self.env["ir.config_parameter"].sudo().get_param("web.base.url")
        for order in self:
            token = order.sudo().access_token
            order.kitchen_tracking_url = f"{base_url}/pos-kitchen/track/{token}" if token else False

    # ------------------------------------------------------------------
    # Hooks: detect when an order must go to (or change in) the kitchen
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)                              # Save order to Database
        if not self.env.context.get("kitchen_skip_eval"):
            orders._kitchen_evaluate()
            orders._kitchen_notify_new_self_order()
        return orders

    def _kitchen_notify_new_self_order(self):
        """Tell the cashier POS that a customer just ordered by QR code, so an
        order waiting for payment is never missed."""
        for order in self.sudo():
            config = order.config_id
            if order.source != "mobile" or not config.kitchen_tracking_enabled:
                continue
            try:
                config._notify("KITCHEN_NEW_SELF_ORDER", {
                    "uuid": order.uuid,
                    "tracking_number": order.tracking_number,
                    "table": order._kitchen_table_name(),
                    "in_kitchen": (order.kitchen_state or "none") != "none",
                })
            except Exception:  # never block a sale because of a notification
                _logger.exception("New self-order notification failed for order %s", order.id)

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get("kitchen_skip_eval") and _KITCHEN_TRIGGER_FIELDS & set(vals):
            self._kitchen_evaluate()
        return res

    @api.model
    def sync_from_ui(self, orders):
        # The POS app loads every pos.order field and sends them all back on
        # each save. The kitchen fields belong to the server: without this, a
        # new POS order arrives with an empty kitchen status (and is never sent
        # to the kitchen) and later saves overwrite what the kitchen did.
        for order in orders:
            for key in [k for k in order if k.startswith("kitchen_")]:
                del order[key]
        return super().sync_from_ui(orders)

    def init(self):
        super().init()

        self.env.cr.execute(
            "UPDATE pos_order SET kitchen_state = 'none', kitchen_updated = FALSE, kitchen_signature = NULL "
            "WHERE kitchen_state IS NULL")

    def _send_order(self):
        # Called by odoo core after a successful self-order / kiosk payment.
        res = super()._send_order()
        self._kitchen_evaluate()
        return res

    def _load_pos_self_data_fields(self, config):
        fields_list = super()._load_pos_self_data_fields(config)
        return fields_list + ["kitchen_state"]

    # ------------------------------------------------------------------
    # Core logic
    # ------------------------------------------------------------------
    def _kitchen_sent_quantities(self):
        """Quantities the cashier explicitly sent to preparation ('Order' button),
        keyed by order line uuid. Empty dict when nothing was sent."""
        self.ensure_one()
        if not self.last_order_preparation_change:
            return {}
        try:
            change = json.loads(self.last_order_preparation_change)
        except (TypeError, ValueError):
            return {}
        result = {}
        for item in (change.get("lines") or {}).values():
            if isinstance(item, dict) and item.get("uuid"):
                result[item["uuid"]] = result.get(item["uuid"], 0) + (item.get("quantity") or 0)
        return result

    def _kitchen_lines_with_qty(self):
        """Return [(line, qty)] the kitchen must prepare."""
        self.ensure_one()
        sent = self._kitchen_sent_quantities()
        use_sent = self.state == "draft" and self.source == "pos" and bool(sent)
        result = []
        for line in self.lines:
            qty = sent.get(line.uuid, 0) if use_sent else line.qty
            if qty > 0:
                result.append((line, qty))
        return result

    def _kitchen_should_send(self):
        self.ensure_one()
        config = self.config_id

        if not config.kitchen_tracking_enabled or self.state == "cancel" or self.is_refund: return False
        if self.state in ("paid", "done")                                                 : return True
        if config.kitchen_send_on == "paid"                                               : return False
        if self.source == "kiosk"                                                         : return False  # paid on the kiosk itself: wait for the payment
        if self.source == "mobile"                                                        : return True

        return bool(self._kitchen_sent_quantities())                                                      # Cashier orders: as soon as items were sent with the 'Order' button.

    def _kitchen_compute_signature(self):
        self.ensure_one()

        # Signature from line and quantity
        return json.dumps(sorted([line.uuid or str(line.id), qty] for line, qty in self._kitchen_lines_with_qty()))

    def _kitchen_evaluate(self):
        for order in self.sudo():
            try:
                order._kitchen_evaluate_one()
            except Exception:  # never block a sale because of the kitchen display
                _logger.exception("Kitchen tracking evaluation failed for order %s", order.id)

    def _kitchen_evaluate_one(self):
        self.ensure_one()
        order = self.with_context(kitchen_skip_eval=True)

        # Cancelled order: tell the kitchen to stop.
        if order.state == "cancel":
            if order.kitchen_state in _ACTIVE_STATES:
                order.write({"kitchen_state": "cancel"})
                order._kitchen_push()
            return

        # Skip: not ready to send (not paid / 'Order' not pressed) or nothing to cook (no qty > 0).
        if not order._kitchen_should_send() or not order._kitchen_lines_with_qty():
            return

        signature = order._kitchen_compute_signature()
        now = fields.Datetime.now()
        if (order.kitchen_state or "none") in ("none", "cancel"):
            order.write({
                "kitchen_state": "new",
                "kitchen_received_at": now,
                "kitchen_started_at": False,
                "kitchen_ready_at": False,
                "kitchen_done_at": False,
                "kitchen_updated": False,
                "kitchen_signature": signature,
            })
            order._kitchen_push(event="new")

        # Already in kitchen, items changed
        elif signature != order.kitchen_signature:
            vals = {"kitchen_signature": signature, "kitchen_updated": True}
            if order.kitchen_state in ("ready", "done"):
                # New items after the order was ready: back to the kitchen.
                vals.update({"kitchen_state": "new", "kitchen_ready_at": False, "kitchen_done_at": False})
            order.write(vals)
            order._kitchen_push(event="updated")

    # ------------------------------------------------------------------
    # Kitchen actions (buttons on the kitchen display / backend form)
    # ------------------------------------------------------------------
    def _kitchen_set_state(self, new_state):
        now = fields.Datetime.now()
        for order in self:
            if (order.kitchen_state or "none") in ("none", "cancel"):
                raise UserError(_("Order %s is not in the kitchen.", order.tracking_number or order.name))
            vals = {"kitchen_state": new_state}
            if new_state == "new":
                vals.update({"kitchen_started_at": False, "kitchen_ready_at": False, "kitchen_done_at": False})
            elif new_state == "preparing":
                vals.update({"kitchen_started_at": order.kitchen_started_at or now,
                            "kitchen_ready_at": False, "kitchen_done_at": False})
            elif new_state == "ready":
                vals.update({"kitchen_started_at": order.kitchen_started_at or now,
                            "kitchen_ready_at": now, "kitchen_done_at": False, "kitchen_updated": False})
                order.lines.filtered(lambda l: not l.kitchen_done).write({"kitchen_done": True})
            elif new_state == "done":
                vals.update({"kitchen_ready_at": order.kitchen_ready_at or now, "kitchen_done_at": now})
            order.with_context(kitchen_skip_eval=True).write(vals)
            if new_state == "done":
                self.env["pos.kitchen.push.subscription"].sudo().search([("order_id", "=", order.id)]).unlink()
            order._kitchen_push(event=new_state)
            if new_state == "ready":
                order._kitchen_notify_customer_ready()
        return True

    # Kitchen display / backend buttons: change kitchen_state
    def action_kitchen_start(self):
        return self._kitchen_set_state("preparing")

    def action_kitchen_ready(self):
        return self._kitchen_set_state("ready")

    def action_kitchen_done(self) :
        return self._kitchen_set_state("done")

    def action_kitchen_recall(self):
        """Move one step back (e.g. ready -> preparing, served -> ready)."""
        previous = {"preparing": "new", "ready": "preparing", "done": "ready"}
        for order in self:
            if order.kitchen_state in previous:
                order._kitchen_set_state(previous[order.kitchen_state])
        return True

    def action_kitchen_resend(self):
        """Backend button: send an order to the kitchen manually."""
        """When "Only when paid" is selected and a staff member sends the order manually."""
        for order in self:
            order.with_context(kitchen_skip_eval=True).write({
                "kitchen_state": "new",
                "kitchen_received_at": fields.Datetime.now(),
                "kitchen_ready_at": False, "kitchen_done_at": False, "kitchen_started_at": False,
                "kitchen_signature": order._kitchen_compute_signature(),
            })
            order._kitchen_push(event="new")
        return True

    def action_open_kitchen_tracking(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": self.kitchen_tracking_url, "target": "new"}

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------
    def _kitchen_table_name(self):
        self.ensure_one()
        table = self.table_id or self.self_ordering_table_id
        if table:
            return table.display_name
        if self.table_stand_number:
            return _("Stand %s", self.table_stand_number)
        return ""

    def _kitchen_push(self, event="update", kitchen=True, customer=True):
        """Broadcast the order state to the kitchen display, the cashier POS
        and the customer's self-order app."""
        for order in self.sudo():
            config = order.config_id
            if kitchen:
                payload = order._kitchen_serialize()
                payload["event"] = event
                config._kitchen_send(payload)
            if customer:
                # Sent on the POS config channel: received by the cashier POS
                # and the QR self-order apps. Only non-sensitive data here.
                config._notify("KITCHEN_STATUS", {
                    "uuid": order.uuid,
                    "kitchen_state": order.kitchen_state,
                    "tracking_number": order.tracking_number,
                    "table": order._kitchen_table_name(),
                    "event": event,
                })

    def _kitchen_notify_customer_ready(self):
        self.ensure_one()
        order = self.sudo()
        if order.config_id.kitchen_web_push:
            order._kitchen_web_push_ready()

    def _kitchen_web_push_ready(self):
        self.ensure_one()
        lang = self.partner_id.lang or self.company_id.partner_id.lang or self.env.lang
        order = self.with_context(lang=lang)
        env_t = order.env._
        title = env_t("Order #%s is ready!", self.tracking_number)
        if self._kitchen_table_name():
            body = env_t("We are bringing it to your table (%s).", self._kitchen_table_name())
        else:
            body = env_t("Please pick it up at the counter. %s", self.config_id.name)
        return self.env["pos.kitchen.push.subscription"]._send_to_order(
            self, title, body,
            url=f"/pos-kitchen/track/{self.access_token}",
            tag=f"pos-order-{self.id}",
        )

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------
    def _kitchen_serialize(self):                                       # From Order to Kitchen
        self.ensure_one()
        to_str = fields.Datetime.to_string
        items = []
        for line, qty in self._kitchen_lines_with_qty():
            items.append({
                "id": line.id,
                "name": line.full_product_name or line.product_id.display_name,
                "qty": qty,
                "attributes": ", ".join(line.attribute_value_ids.mapped("name")),
                "note": line.note or "",
                "customer_note": line.customer_note or "",
                "is_combo_child": bool(line.combo_parent_id),
                "done": line.kitchen_done,
            })
        source_labels = {"mobile": _("QR Order"), "kiosk": _("Kiosk")}
        return {
            "id": self.id,
            "uuid": self.uuid,
            "name": self.pos_reference or self.name,
            "tracking_number": self.tracking_number,
            "kitchen_state": self.kitchen_state,
            "source": self.source,
            "source_label": source_labels.get(self.source, _("Counter")),
            "table": self._kitchen_table_name(),
            "preset": self.preset_id.name or "",
            "pickup_time": to_str(self.preset_time) if self.preset_time else False,
            "customer": self.partner_id.name or self.floating_order_name or "",
            "customer_note": self.general_customer_note or "",
            "internal_note": self.internal_note or "",
            "is_paid": self.state in ("paid", "done"),
            "updated": self.kitchen_updated,
            "received_at": to_str(self.kitchen_received_at) if self.kitchen_received_at else False,
            "started_at": to_str(self.kitchen_started_at) if self.kitchen_started_at else False,
            "ready_at": to_str(self.kitchen_ready_at) if self.kitchen_ready_at else False,
            "done_at": to_str(self.kitchen_done_at) if self.kitchen_done_at else False,
            "items": items,
        }

    def _kitchen_public_status(self):
        """Data shown on the customer tracking page (no prices, no private notes)."""
        self.ensure_one()
        labels = dict(KITCHEN_STATES)
        to_str = fields.Datetime.to_string
        return {
            "tracking_number": self.tracking_number,
            "reference": self.pos_reference or "",
            "kitchen_state": self.kitchen_state,
            "kitchen_state_label": labels.get(self.kitchen_state, ""),
            "order_state": self.state,
            "shop": self.config_id.name,
            "table": self._kitchen_table_name(),
            "preset": self.preset_id.name or "",
            "received_at": to_str(self.kitchen_received_at) if self.kitchen_received_at else False,
            "ready_at": to_str(self.kitchen_ready_at) if self.kitchen_ready_at else False,
            "items": [
                {"name": line.full_product_name or line.product_id.display_name, "qty": line.qty}
                for line in self.lines if line.qty > 0 and not line.combo_parent_id
            ],
        }
