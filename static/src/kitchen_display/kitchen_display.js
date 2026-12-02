import { Component, onMounted, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const STORAGE_KEY = "pos_kitchen_display.config_id";
const UPDATE_TYPE = "pos_kitchen/order_update";
const ACTIVE_STATES = ["new", "preparing", "ready"];
const POLL_MS_LIVE = 60000; // safety net while live updates work
const POLL_MS_OFFLINE = 8000; // live updates down: keep the board fresh by polling
const FRESH_SECONDS = 20; // new cards pulse for this long

function parseUtc(value) {
    return value ? new Date(value.replace(" ", "T") + "Z") : null;
}

/**
 * Kitchen Display: live board of the orders the kitchen must prepare.
 * Orders arrive through the bus in real time (with a polling safety net).
 */
export class PosKitchenDisplay extends Component {
    static template = "pos_kitchen_order_tracking.KitchenDisplay";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.busService = useService("bus_service");
        this.notification = useService("notification");
        this.actionService = useService("action");

        this.state = useState({
            loading: true,
            configs: [],
            config: null,
            orders: {}, // id -> order
            now: Date.now(),
            // Sound is on unless the kitchen turned it off on this screen.
            soundEnabled: browser.localStorage.getItem("pos_kitchen_display.sound") !== "0",
            audioReady: false, // browsers only allow sound after a first tap/click
            connected: true, // live updates (websocket) currently working
            showDone: false,
            busy: {}, // order id -> true while an action is running
        });
        this.clockOffset = 0;
        this.audioCtx = null;
        this.channel = null;

        this.lastReload = Date.now();
        this.reloading = false;

        this.onBusUpdate = this.onBusUpdate.bind(this);
        this.onFirstGesture = () => {
            if (this.state.soundEnabled) {
                this.unlockAudio();
            }
        };

        onWillStart(async () => {
            const configId =
                this.props.action?.params?.config_id ||
                parseInt(browser.localStorage.getItem(STORAGE_KEY) || "0");
            if (configId) {
                try {
                    await this.loadConfig(configId);
                } catch {
                    browser.localStorage.removeItem(STORAGE_KEY);
                }
            }
            if (!this.state.config) {
                this.state.configs = await this.orm.call("pos.config", "kitchen_get_configs", []);
                if (this.state.configs.length === 1) {
                    await this.loadConfig(this.state.configs[0].id);
                }
            }
            this.state.loading = false;
        });

        onMounted(() => {
            this.busService.subscribe(UPDATE_TYPE, this.onBusUpdate);
            this.busService.start();
            this.tickInterval = setInterval(() => this.tick(), 1000);
            // Browsers block sound until the first tap/click on the page.
            document.addEventListener("pointerdown", this.onFirstGesture, true);
            document.addEventListener("keydown", this.onFirstGesture, true);
            if (this.state.soundEnabled) {
                this.unlockAudio();
            }
        });

        onWillUnmount(() => {
            this.busService.unsubscribe(UPDATE_TYPE, this.onBusUpdate);
            document.removeEventListener("pointerdown", this.onFirstGesture, true);
            document.removeEventListener("keydown", this.onFirstGesture, true);
            if (this.channel) {
                this.busService.deleteChannel(this.channel);
            }
            clearInterval(this.tickInterval);
        });
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------
    async loadConfig(configId) {
        const data = await this.orm.call("pos.config", "kitchen_get_display_data", [[configId]]);
        this.applyData(data);
        if (this.channel && this.channel !== data.config.channel) {
            this.busService.deleteChannel(this.channel);
        }
        this.channel = data.config.channel;
        this.busService.addChannel(this.channel);
        browser.localStorage.setItem(STORAGE_KEY, String(configId));
    }

    /**
     * @param {Object} data result of kitchen_get_display_data
     * @param {Object} [options]
     * @param {boolean} [options.announce] alert for orders that were not on the
     *   board yet (used when refreshing, so nothing arrives silently even if
     *   the live notification was missed)
     */
    applyData(data, { announce = false } = {}) {
        const previous = this.state.orders;
        this.clockOffset = parseUtc(data.server_time).getTime() - Date.now();
        this.state.config = data.config;
        const orders = {};
        const alerts = [];
        for (const order of data.orders) {
            orders[order.id] = order;
            const before = previous[order.id];
            if (!announce) {
                continue;
            }
            if (!before && order.kitchen_state === "new") {
                alerts.push([_t("New order #%s", order.tracking_number), "info"]);
            } else if (before && order.updated && !before.updated) {
                alerts.push([_t("Order #%s was updated", order.tracking_number), "warning"]);
            }
        }
        // Keep cancelled cards until the kitchen dismisses them.
        for (const order of Object.values(previous)) {
            if (order.kitchen_state === "cancel" && !orders[order.id]) {
                orders[order.id] = order;
            }
        }
        this.state.orders = orders;
        this.state.now = Date.now() + this.clockOffset;
        this.lastReload = Date.now();
        if (alerts.length) {
            this.beep();
            for (const [message, type] of alerts.slice(0, 5)) {
                this.notification.add(message, { type, sticky: false });
            }
        }
    }

    async reload() {
        if (!this.state.config || this.reloading) {
            return;
        }
        this.reloading = true;
        this.lastReload = Date.now();
        try {
            // "silent": no loading indicator flashing on every background refresh
            const data = await this.orm.silent.call("pos.config", "kitchen_get_display_data", [
                [this.state.config.id],
            ]);
            this.applyData(data, { announce: true });
        } catch {
            // server unreachable: keep the current board, retry on next poll
        } finally {
            this.reloading = false;
        }
    }

    onBusUpdate(payload) {
        if (!this.state.config) {
            return;
        }
        const previous = this.state.orders[payload.id];
        this.state.orders[payload.id] = payload;
        if (payload.event === "new" && !previous) {
            this.alert(_t("New order #%s", payload.tracking_number), "info");
        } else if (payload.event === "updated") {
            this.alert(_t("Order #%s was updated", payload.tracking_number), "warning");
        } else if (payload.kitchen_state === "cancel") {
            this.alert(_t("Order #%s was cancelled", payload.tracking_number), "danger");
        }
    }

    tick() {
        this.state.now = Date.now() + this.clockOffset;
        // Live updates state. When the websocket is down (very common behind a
        // reverse proxy without the /websocket route) fall back to fast polling.
        const connected = this.busService.workerState === "CONNECTED";
        const justConnected = connected && !this.state.connected;
        this.state.connected = connected;
        const pollEvery = connected ? POLL_MS_LIVE : POLL_MS_OFFLINE;
        if (justConnected || Date.now() - this.lastReload >= pollEvery) {
            this.reload();
        }
        // Drop served orders past their display time, and dismissed cancelled ones.
        const keepMs = (this.state.config?.done_display_minutes ?? 15) * 60000;
        for (const order of Object.values(this.state.orders)) {
            const doneAt = parseUtc(order.done_at);
            if (order.kitchen_state === "done" && doneAt && this.state.now - doneAt > keepMs) {
                delete this.state.orders[order.id];
            }
        }
    }

    // ------------------------------------------------------------------
    // Getters used by the template
    // ------------------------------------------------------------------
    get columns() {
        const sorted = Object.values(this.state.orders).sort(
            (a, b) => (parseUtc(a.received_at) || 0) - (parseUtc(b.received_at) || 0)
        );
        return [
            {
                key: "new",
                title: _t("New"),
                orders: sorted.filter((o) => o.kitchen_state === "new" || o.kitchen_state === "cancel"),
            },
            {
                key: "preparing",
                title: _t("Preparing"),
                orders: sorted.filter((o) => o.kitchen_state === "preparing"),
            },
            {
                key: "ready",
                title: _t("Ready"),
                orders: sorted.filter((o) => o.kitchen_state === "ready"),
            },
        ];
    }

    get doneOrders() {
        return Object.values(this.state.orders)
            .filter((o) => o.kitchen_state === "done")
            .sort((a, b) => (parseUtc(b.done_at) || 0) - (parseUtc(a.done_at) || 0));
    }

    get activeCount() {
        return Object.values(this.state.orders).filter((o) => ACTIVE_STATES.includes(o.kitchen_state))
            .length;
    }

    get clock() {
        return new Date(this.state.now).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    elapsedMinutes(order) {
        const start = parseUtc(order.received_at);
        const end = order.kitchen_state === "ready" ? parseUtc(order.ready_at) : null;
        if (!start) {
            return 0;
        }
        return Math.max(0, ((end || this.state.now) - start) / 60000);
    }

    elapsedLabel(order) {
        const totalSeconds = Math.floor(this.elapsedMinutes(order) * 60);
        const m = Math.floor(totalSeconds / 60);
        const s = String(totalSeconds % 60).padStart(2, "0");
        return `${m}:${s}`;
    }

    isFresh(order) {
        const start = parseUtc(order.received_at);
        return (
            order.kitchen_state === "new" && start && this.state.now - start < FRESH_SECONDS * 1000
        );
    }

    urgencyClass(order) {
        if (order.kitchen_state === "cancel") {
            return "o_kd_cancel";
        }
        if (order.kitchen_state === "ready") {
            return "o_kd_ready";
        }
        const minutes = this.elapsedMinutes(order);
        const cfg = this.state.config;
        if (cfg.late_minutes && minutes >= cfg.late_minutes) {
            return "o_kd_late";
        }
        if (cfg.warning_minutes && minutes >= cfg.warning_minutes) {
            return "o_kd_warning";
        }
        return "o_kd_ontime";
    }

    pickupTime(order) {
        const d = parseUtc(order.pickup_time);
        return d ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------
    async run(order, method) {
        if (this.state.busy[order.id]) {
            return;
        }
        this.state.busy[order.id] = true;
        try {
            await this.orm.call("pos.order", method, [[order.id]]);
            // The live notification refreshes the card; without it, reload now.
            if (!this.state.connected) {
                await this.reload();
            }
        } catch (error) {
            await this.reload();
            throw error;
        } finally {
            delete this.state.busy[order.id];
        }
    }

    start(order) {
        return this.run(order, "action_kitchen_start");
    }
    ready(order) {
        return this.run(order, "action_kitchen_ready");
    }
    served(order) {
        return this.run(order, "action_kitchen_done");
    }
    recall(order) {
        return this.run(order, "action_kitchen_recall");
    }
    dismiss(order) {
        delete this.state.orders[order.id];
    }

    async toggleItem(order, item) {
        if (order.kitchen_state === "cancel") {
            return;
        }
        item.done = !item.done; // optimistic
        try {
            await this.orm.call("pos.order.line", "kitchen_toggle_done", [[item.id]]);
        } catch (error) {
            item.done = !item.done;
            throw error;
        }
    }

    async selectConfig(configId) {
        this.state.loading = true;
        try {
            await this.loadConfig(configId);
        } finally {
            this.state.loading = false;
        }
    }

    async switchConfig() {
        browser.localStorage.removeItem(STORAGE_KEY);
        if (this.channel) {
            this.busService.deleteChannel(this.channel);
            this.channel = null;
        }
        this.state.config = null;
        this.state.orders = {};
        this.state.configs = await this.orm.call("pos.config", "kitchen_get_configs", []);
    }

    toggleFullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen?.();
        } else {
            document.documentElement.requestFullscreen?.();
        }
    }

    exit() {
        if (document.fullscreenElement) {
            document.exitFullscreen?.();
        }
        this.actionService.doAction("point_of_sale.action_pos_config_kanban");
    }

    // ------------------------------------------------------------------
    // Sound & alerts
    // ------------------------------------------------------------------
    async unlockAudio() {
        try {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (Ctx && !this.audioCtx) {
                this.audioCtx = new Ctx();
            }
            if (this.audioCtx?.state === "suspended") {
                await this.audioCtx.resume();
            }
        } catch {
            // resume() is refused until the user has touched the page
        }
        this.state.audioReady = this.audioCtx?.state === "running";
    }

    async toggleSound() {
        this.state.soundEnabled = !this.state.soundEnabled;
        browser.localStorage.setItem("pos_kitchen_display.sound", this.state.soundEnabled ? "1" : "0");
        if (this.state.soundEnabled) {
            await this.unlockAudio();
            this.beep();
        }
    }

    beep() {
        if (!this.state.soundEnabled || this.audioCtx?.state !== "running") {
            return;
        }
        try {
            const ctx = this.audioCtx;
            [0, 0.18].forEach((offset, i) => {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "square";
                osc.frequency.value = i ? 1046 : 784;
                gain.gain.setValueAtTime(0.0001, ctx.currentTime + offset);
                gain.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + offset + 0.02);
                gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + offset + 0.16);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(ctx.currentTime + offset);
                osc.stop(ctx.currentTime + offset + 0.18);
            });
        } catch {
            // ignore audio errors
        }
    }

    alert(message, type) {
        this.beep();
        this.notification.add(message, { type, sticky: false });
    }
}

registry.category("actions").add("pos_kitchen_display", PosKitchenDisplay);
