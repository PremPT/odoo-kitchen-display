(function () {
    "use strict";
    var root = document.getElementById("kt-root");
    var statusUrl = root.dataset.statusUrl;
    var status = JSON.parse(root.dataset.status);
    var texts = {};
    document.querySelectorAll("#kt-texts [data-key]").forEach(function (el) { texts[el.dataset.key] = el.textContent; });
    var ORDER = ["new", "preparing", "ready", "done"];
    var pushOn = false, pushHint = "";
    var alertsOn = false, audioCtx = null, lastState = status.kitchen_state, timer = null;

    function parseUtc(s) { return s ? new Date(s.replace(" ", "T") + "Z") : null; }
    function fmtTime(s) {
        var d = parseUtc(s);
        return d ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
    }

    function render() {
        var st = status.kitchen_state;
        document.body.className = "kt-is-" + st;
        var sub = texts[st + "_sub"] || "";
        if (st === "ready") { sub = status.table ? texts.ready_sub_table : texts.ready_sub; }
        document.getElementById("kt-message").textContent = texts[st] || "";
        document.getElementById("kt-sub").textContent = (pushHint && ["ready", "done", "cancel"].indexOf(st) < 0) ? pushHint : sub;
        var idx = ORDER.indexOf(st);
        document.querySelectorAll("#kt-steps .kt-step").forEach(function (li) {
            var i = ORDER.indexOf(li.dataset.step);
            li.classList.toggle("kt-done", idx >= 0 && (i < idx || (i === idx && st === "done")));
            li.classList.toggle("kt-current", i === idx && st !== "done");
            if (i < idx || (i === idx && st === "done")) { li.querySelector(".kt-dot").textContent = "✓"; }
            else { li.querySelector(".kt-dot").textContent = String(i + 1); }
        });
        document.querySelectorAll("[data-time]").forEach(function (el) { el.textContent = fmtTime(status[el.dataset.time]); });
        var btn = document.getElementById("kt-alert-btn");
        btn.hidden = ["ready", "done", "cancel"].indexOf(st) >= 0;
        if (pushOn) { btn.textContent = texts.push_on; btn.disabled = true; }
        else if (alertsOn) { btn.textContent = texts.alerts_on; }
    }

    function chime() {
        try {
            if (!audioCtx) { return; }
            [0, 0.25, 0.5].forEach(function (t, i) {
                var o = audioCtx.createOscillator(), g = audioCtx.createGain();
                o.frequency.value = [660, 880, 1100][i];
                g.gain.setValueAtTime(0.0001, audioCtx.currentTime + t);
                g.gain.exponentialRampToValueAtTime(0.4, audioCtx.currentTime + t + 0.02);
                g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + t + 0.35);
                o.connect(g); g.connect(audioCtx.destination);
                o.start(audioCtx.currentTime + t); o.stop(audioCtx.currentTime + t + 0.4);
            });
        } catch (e) { /* ignore */ }
    }

    function notifyReady() {
        if (navigator.vibrate) { navigator.vibrate([300, 150, 300, 150, 300]); }
        chime();
        if (!pushOn && "Notification" in window && Notification.permission === "granted") {
            try {
                new Notification(texts.notif_title, {
                    body: "#" + status.tracking_number + " — " + (status.table ? texts.ready_sub_table : texts.ready_sub),
                    tag: "pos-order-" + status.tracking_number,
                });
            } catch (e) { /* some mobile browsers only allow service-worker notifications */ }
        }
        document.title = "✅ " + texts.notif_title;
    }

    function schedule() {
        clearTimeout(timer);
        var st = status.kitchen_state;
        if (st === "done" || st === "cancel") { return; }
        timer = setTimeout(poll, document.hidden ? 15000 : 5000);
    }

    function poll() {
        fetch(statusUrl, { headers: { Accept: "application/json" }, cache: "no-store" })
            .then(function (r) { if (!r.ok) { throw new Error(r.status); } return r.json(); })
            .then(function (data) {
                status = data;
                document.getElementById("kt-foot").textContent = texts.updated;
                document.getElementById("kt-foot").classList.remove("kt-offline");
                if (data.kitchen_state === "ready" && lastState !== "ready") { notifyReady(); }
                lastState = data.kitchen_state;
                render();
            })
            .catch(function () {
                var f = document.getElementById("kt-foot");
                f.textContent = texts.offline; f.classList.add("kt-offline");
            })
            .finally(schedule);
    }

    document.getElementById("kt-alert-btn").addEventListener("click", function () {
        alertsOn = true;
        try {
            var Ctx = window.AudioContext || window.webkitAudioContext;
            if (Ctx && !audioCtx) { audioCtx = new Ctx(); }
            if (audioCtx && audioCtx.state === "suspended") { audioCtx.resume(); }
        } catch (e) { /* ignore */ }
        var push = window.posKitchenPush;
        if (root.dataset.push === "1" && push) {
            push.subscribe(root.dataset.orderToken).then(function (res) {
                pushOn = res.ok;
                if (!res.ok) {
                    var hint = { denied: texts.push_denied, ios_home_screen: texts.push_ios, error: texts.push_error, unsupported: texts.push_error }[res.reason];
                    pushHint = hint || "";
                }
                render();
            });
        } else if ("Notification" in window && Notification.permission === "default") {
            Notification.requestPermission().finally(render);
        }
        render();
    });
    document.addEventListener("visibilitychange", function () { if (!document.hidden) { poll(); } });

    render();
    schedule();
})();
