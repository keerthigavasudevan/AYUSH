const API = "http://127.0.0.1:5001/api/staff/alerts";
const headers = { "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") };

const panel = document.createElement("div");
panel.style.cssText = "position:fixed;top:10px;right:10px;width:360px;max-height:90vh;overflow:auto;" +
    "z-index:9999;background:#fff;color:#111;border:3px solid #c62828;border-radius:12px;padding:12px";
document.body.append(panel);

function add(parent, tag, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    parent.append(element);
    return element;
}

async function loadAlerts() {
    try {
        const response = await fetch(API, { headers });
        const data = await response.json();
        panel.textContent = "";
        if (!response.ok) return add(panel, "b", data.message);

        const count = data.alerts.length;
        add(panel, "h3", count ? "🚨 Emergency patients: " + count : "No emergency alerts");
        document.title = count ? "🚨 (" + count + ") Emergency" : "AYUSH | Staff";

        data.alerts.forEach((alert) => {
            add(panel, "h4", alert.full_name + " - " + alert.username);
            add(panel, "small", new Date(alert.created_at).toLocaleString());
            const list = add(panel, "ul", "");
            alert.answers.forEach((a) => add(list, "li", a.question + " : " + a.answer));
            add(panel, "button", "✅ Attended").onclick = async () => {
                await fetch(API + "/" + alert.id + "/seen", { method: "POST", headers });
                loadAlerts();
            };
        });
    } catch (error) {
        panel.textContent = "⚠️ Alerts not loading. Check Flask.";
    }
}

loadAlerts();
setInterval(loadAlerts, 5000);
