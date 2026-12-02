# -*- coding: utf-8 -*-
import json

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.tools import consteq, file_open


class PosKitchenTrackingController(http.Controller):

    def _get_order_from_token(self, order_token):
        if not order_token or len(order_token) < 16:
            raise NotFound()
        order = request.env["pos.order"].sudo().search([("access_token", "=", order_token)], limit=1)
        if not order or not consteq(order.access_token, order_token):
            raise NotFound()
        return order

    @http.route("/pos-kitchen/track/<string:order_token>", type="http", auth="public", methods=["GET"], sitemap=False)
    def tracking_page(self, order_token, **kwargs):
        """Public page where a customer follows the status of their order."""
        order = self._get_order_from_token(order_token)
        status = order._kitchen_public_status()
        return request.render("pos_kitchen_order_tracking.tracking_page", {
            "order": order,
            "status": status,
            "status_json": json.dumps(status),
            "status_url": f"/pos-kitchen/track/{order_token}/status",
            "company": order.company_id,
        }, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

    @http.route("/pos-kitchen/track/<string:order_token>/status", type="http", auth="public", methods=["GET"], sitemap=False)
    def tracking_status(self, order_token, **kwargs):
        """Polled by the tracking page every few seconds."""
        order = self._get_order_from_token(order_token)
        return request.make_json_response(
            order._kitchen_public_status(),
            headers={"Cache-Control": "no-store"},
        )

    # ------------------------------------------------------------------
    # Web Push (free, browser-native, uses Odoo's VAPID keys)
    # ------------------------------------------------------------------
    @http.route("/pos-kitchen/sw.js", type="http", auth="public", methods=["GET"], sitemap=False, readonly=True)
    def service_worker(self):
        with file_open("pos_kitchen_order_tracking/static/src/push/service_worker.js") as f:
            body = f.read()
        return request.make_response(body, headers=[
            ("Content-Type", "text/javascript"),
            ("Cache-Control", "no-cache"),
            ("Service-Worker-Allowed", "/pos-kitchen/"),
        ])

    @http.route("/pos-kitchen/push/public-key", type="jsonrpc", auth="public", sitemap=False)
    def push_public_key(self):
        return request.env["pos.kitchen.push.subscription"].sudo()._get_vapid_public_key()

    @http.route("/pos-kitchen/push/subscribe", type="jsonrpc", auth="public", sitemap=False)
    def push_subscribe(self, order_token, subscription):
        order = self._get_order_from_token(order_token)
        if not order.config_id.kitchen_web_push:
            return False
        return request.env["pos.kitchen.push.subscription"].sudo()._subscribe(order, subscription)
