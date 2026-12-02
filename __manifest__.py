{
    "name": "POS Kitchen Preparation & Order Tracking",
    "version": "0.0.3",
    "summary": "Kitchen display, ready-for-pickup notifications and live order tracking for QR self-ordering",
    "description": """
POS Kitchen Preparation & Order Tracking
========================================
* New orders (cashier, QR mobile self-order, kiosk) are pushed live to a Kitchen Display.
* The kitchen moves orders through New -> Preparing -> Ready -> Served / Picked up.
* When an order is Ready, the cashier POS gets an alert, and the customer is notified in the QR self-order app, on the live tracking page.
* Customers who order by QR code can follow their order status live.
""",
    "category": "Sales/Point of Sale",
    "author": "Prem Tosasuka",
    "license": "LGPL-3",
    "depends": ["pos_self_order"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "views/pos_order_views.xml",
        "views/kitchen_display_action.xml",
        "views/tracking_templates.xml",
    ],
    "assets": {
        # Backend: kitchen display screen
        "web.assets_backend": [
            "pos_kitchen_order_tracking/static/src/kitchen_display/**/*",
        ],
        # Cashier POS: "order is ready" alerts
        "point_of_sale._assets_pos": [
            "pos_kitchen_order_tracking/static/src/pos/**/*",
        ],
        # QR self-order / kiosk app: live status on confirmation + "My orders"
        "pos_self_order.assets": [
            "pos_kitchen_order_tracking/static/src/push/push_client.js",
            "pos_kitchen_order_tracking/static/src/self_order/**/*",
        ],
    },
    "installable": True,
    "application": False,
}
