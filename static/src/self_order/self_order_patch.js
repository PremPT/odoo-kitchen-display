import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { SelfOrder } from "@pos_self_order/app/services/self_order_service";

const KITCHEN_LABELS = {
    none: _t("Order sent"),
    new: _t("Received"),
    preparing: _t("Preparing"),
    ready: _t("Ready"),
    done: _t("Served"),
    cancel: _t("Cancelled"),
};

/**
 * QR self-order app: live kitchen status for the customer's own orders.
 */
patch(SelfOrder.prototype, {
    async setup() {
        this.kitchenStatus = {};
        this.kitchenPush = {}; // order uuid -> "on" | "denied" | "ios_home_screen" | "error" | "busy"
        await super.setup(...arguments);
        this.data.connectWebSocket("KITCHEN_STATUS", (payload) => this.onKitchenStatus(payload));
    },

    onKitchenStatus(payload) {
        // Only orders created on this device are known locally.
        const order = this.models["pos.order"].find((o) => o.uuid === payload?.uuid);
        if (!order) {
            return;
        }
        const previous = this.getKitchenState(order);
        this.kitchenStatus[order.uuid] = payload.kitchen_state;
        if (
            payload.kitchen_state === "ready" &&
            previous !== "ready" &&
            this.config.self_ordering_mode === "mobile"
        ) {
            navigator.vibrate?.([300, 150, 300, 150, 300]);
            const message = payload.table
                ? _t("Your order #%s is ready, we are bringing it to your table.", order.tracking_number)
                : _t("Your order #%s is ready! Please pick it up at the counter.", order.tracking_number);
            this.notification.add(message, { type: "success", sticky: true });
        }
    },

    getKitchenState(order) {
        return (order && (this.kitchenStatus?.[order.uuid] || order.kitchen_state)) || "none";
    },

    getKitchenLabel(order) {
        return KITCHEN_LABELS[this.getKitchenState(order)] || "";
    },

    getKitchenStep(order) {
        return ["new", "preparing", "ready", "done"].indexOf(this.getKitchenState(order));
    },

    canKitchenPush(order) {
        return Boolean(
            order?.access_token &&
                this.config.self_ordering_mode === "mobile" &&
                this.config.kitchen_web_push &&
                window.posKitchenPush &&
                !["ready", "done", "cancel"].includes(this.getKitchenState(order))
        );
    },

    getKitchenPushState(order) {
        return this.kitchenPush[order?.uuid] || "";
    },

    async enableKitchenPush(order) {
        if (!this.canKitchenPush(order) || this.kitchenPush[order.uuid] === "busy") {
            return;
        }
        this.kitchenPush[order.uuid] = "busy";
        const result = await window.posKitchenPush.subscribe(order.access_token);
        this.kitchenPush[order.uuid] = result.ok ? "on" : result.reason;
        if (result.ok) {
            this.notification.add(_t("We'll notify you when your order is ready."), { type: "success" });
        }
    },

    getTrackingUrl(order) {
        return order?.access_token ? `/pos-kitchen/track/${order.access_token}` : false;
    },
});
