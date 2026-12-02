# -*- coding: utf-8 -*-
import json
import logging
from datetime import timedelta
from urllib.parse import urlsplit

from requests import Session

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.mail.tools.web_push import DeviceUnreachableError, push_to_end_point

_logger = logging.getLogger(__name__)

MAX_SUBSCRIPTIONS_PER_ORDER = 5


class PosKitchenPushSubscription(models.Model):
    """Browser Web Push subscription of an (anonymous) customer for one order.

    Uses the free Web Push protocol with Odoo's own VAPID keys (the same ones
    the mail module generates), so no external provider or account is needed.
    """
    _name = "pos.kitchen.push.subscription"
    _description = "POS Order Web Push Subscription"

    order_id = fields.Many2one("pos.order", required=True, index=True, ondelete="cascade")
    endpoint = fields.Char(required=True)
    keys = fields.Char(required=True, help="JSON with the browser keys p256dh and auth")

    _order_endpoint_unique = models.Constraint(
        "unique(order_id, endpoint)",
        "This browser is already subscribed to this order.",
    )

    # ------------------------------------------------------------------
    # ----- main.py
    # ------------------------------------------------------------------
    @api.model
    def _get_vapid_public_key(self):
        # Generates the VAPID key pair on first use (shared with mail module).
        return self.env["mail.push.device"].sudo().get_web_push_vapid_public_key()

    @api.model
    def _subscribe(self, order, subscription):
        """Register ``subscription`` (PushSubscription.toJSON()) for ``order``."""
        endpoint = (subscription or {}).get("endpoint") or ""
        keys = (subscription or {}).get("keys") or {}
        url = urlsplit(endpoint)
        if url.scheme != "https" or not url.netloc or not keys.get("p256dh") or not keys.get("auth"):
            return False
        existing = self.sudo().search([("order_id", "=", order.id)])
        same = existing.filtered(lambda s: s.endpoint == endpoint)
        if same:
            same.keys = json.dumps({"p256dh": keys["p256dh"], "auth": keys["auth"]})
            return True
        if len(existing) >= MAX_SUBSCRIPTIONS_PER_ORDER:
            existing.sorted("id")[0].unlink()
        self.sudo().create({
            "order_id": order.id,
            "endpoint": endpoint,
            "keys": json.dumps({"p256dh": keys["p256dh"], "auth": keys["auth"]}),
        })

        return True

    # ------------------------------------------------------------------
    # ----- pos_order.py
    # ------------------------------------------------------------------
    @api.model
    def _send_to_order(self, order, title, body, url, tag):
        """Queue a push for every browser subscribed to ``order``."""
        subs = self.sudo().search([("order_id", "=", order.id)])
        if not subs:
            return 0
        public_key = self._get_vapid_public_key()  # ensures the key pair exists
        params = self.env["ir.config_parameter"].sudo()
        private_key = params.get_param("mail.web_push_vapid_private_key")
        if not private_key or not public_key:
            return 0
        payload = json.dumps({
            "title": title,
            "options": {
                "body": body,
                "tag": tag,
                "icon": "/web/image/res.company/%s/logo/192x192" % order.company_id.id,
                "requireInteraction": True,
                "vibrate": [300, 150, 300, 150, 300],
                "data": {"url": url},
            },
        })
        devices = [{"id": s.id, "endpoint": s.endpoint, "keys": s.keys} for s in subs]
        base_url = self.get_base_url()
        dbname = self.env.cr.dbname
        registry = self.env.registry

        def send():
            dead = self._push_devices(base_url, devices, payload, private_key, public_key)
            if dead:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    env[self._name].browse(dead).exists().unlink()
            _logger.info("Web push sent for order %s to %s device(s) on %s", order.id, len(devices), dbname)

        self.env.cr.postcommit.add(send)

    # ------------------------------------------------------------------
    # ----- Internal
    # ------------------------------------------------------------------
    @api.model
    def _push_devices(self, base_url, devices, payload, private_key, public_key):
        """Send ``payload`` to ``devices``; return ids of expired subscriptions."""
        session = Session()
        dead = []
        for device in devices:
            try:
                push_to_end_point(
                    base_url=base_url, device=device, payload=payload,
                    vapid_private_key=private_key, vapid_public_key=public_key,
                    session=session,
                )
            except DeviceUnreachableError:
                dead.append(device["id"])
            except Exception as e:  # noqa: BLE001 - never break the kitchen flow
                _logger.warning("Web push failed for %s: %s", device["endpoint"][:60], e)

        return dead

    # ------------------------------------------------------------------
    # ----- Clean
    # ------------------------------------------------------------------
    @api.autovacuum
    def _gc_old_subscriptions(self):
        limit = fields.Datetime.now() - timedelta(days=2)
        self.sudo().search([("create_date", "<", limit)]).unlink()
