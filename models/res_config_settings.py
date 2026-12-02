# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # ------------------------------------------------------------------
    # ----- res_config_settings_views.xml
    # ------------------------------------------------------------------
    pos_kitchen_tracking_enabled = fields.Boolean(                                # Kitchen Display & Order Tracking -> kitchen_tracking_enabled
        related="pos_config_id.kitchen_tracking_enabled", readonly=False)
    pos_kitchen_send_on = fields.Selection(                                       # Send to kitchen -> kitchen_send_on
        related="pos_config_id.kitchen_send_on", readonly=False)
    pos_kitchen_warning_minutes = fields.Integer(                                 # Warning after (min) -> kitchen_warning_minutes
        related="pos_config_id.kitchen_warning_minutes", readonly=False)
    pos_kitchen_late_minutes = fields.Integer(                                    # Late after (min) -> kitchen_late_minutes
        related="pos_config_id.kitchen_late_minutes", readonly=False)
    pos_kitchen_done_display_minutes = fields.Integer(                            # Keep served orders (min) -> kitchen_done_display_minutes
        related="pos_config_id.kitchen_done_display_minutes", readonly=False)
    pos_kitchen_web_push = fields.Boolean(                                        # Push notification when ready -> kitchen_web_push
        related="pos_config_id.kitchen_web_push", readonly=False)

    def action_open_kitchen_display(self):                                        # Open Kitchen Display link -> pos.config
        self.ensure_one()
        return self.pos_config_id.action_open_kitchen_display()
