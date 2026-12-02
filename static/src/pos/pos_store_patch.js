import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { PosConfig } from "@point_of_sale/app/models/pos_config";

/**
 * Odoo only shows the "Order" (send to kitchen) button when a kitchen printer
 * is configured. With the kitchen display enabled, every POS category counts
 * as a preparation category, so the button appears without any printer.
 */
patch(PosConfig.prototype, {
    get preparationCategories() {
        const categories = super.preparationCategories;
        if (this.kitchen_tracking_enabled && this.kitchen_send_on !== "paid") {
            for (const category of this.models["pos.category"].getAll()) {
                categories.add(category.id);
            }
        }
        return categories;
    },
});

/**
 * Cashier / waiter side: get an alert when the kitchen marks an order as ready,
 * so it can be served to the table or handed over at the counter.
 */
patch(PosStore.prototype, {
    async afterProcessServerData() {
        const result = await super.afterProcessServerData(...arguments);
        this.kitchenStatusByUuid = {};
        this.data.connectWebSocket("KITCHEN_STATUS", (payload) => this.onKitchenStatus(payload));
        this.data.connectWebSocket("KITCHEN_NEW_SELF_ORDER", (payload) =>
            this.onKitchenNewSelfOrder(payload)
        );
        return result;
    },

    /** A customer just ordered by QR code. */
    onKitchenNewSelfOrder(payload) {
        if (!payload?.tracking_number) {
            return;
        }
        const where = payload.table ? ` – ${payload.table}` : "";
        const message = payload.in_kitchen
            ? _t("New QR order #%(number)s%(where)s", { number: payload.tracking_number, where })
            : _t("New QR order #%(number)s%(where)s – waiting for payment", {
                  number: payload.tracking_number,
                  where,
              });
        this.sound?.play("bell");
        this.notification.add(message, { title: _t("QR order"), type: "info", sticky: !payload.in_kitchen });
    },

    onKitchenStatus(payload) {
        if (!payload?.uuid) {
            return;
        }
        this.kitchenStatusByUuid[payload.uuid] = payload.kitchen_state;
        if (payload.kitchen_state !== "ready") {
            return;
        }
        const order = this.models["pos.order"].getBy("uuid", payload.uuid);
        const who = order?.partner_id?.name || order?.floating_order_name || "";
        const where = payload.table || (who ? who : _t("Counter pick-up"));
        this.sound?.play("bell");
        this.notification.add(_t("Order #%(number)s is ready – %(where)s", {
            number: payload.tracking_number,
            where,
        }), {
            title: _t("Kitchen"),
            type: "success",
            sticky: true,
        });
    },

    getKitchenStatus(order) {
        return this.kitchenStatusByUuid?.[order.uuid] || order.kitchen_state || "none";
    },
});
