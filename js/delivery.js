(() => {
  const API = "http://127.0.0.1:5001/api/staff/deliveries";
  const headers = { "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") };
  const panel = document.createElement("div");
  panel.style.cssText = "position:fixed;left:390px;bottom:10px;width:340px;max-height:40vh;overflow:auto;" +
    "z-index:9998;background:#fff;color:#111;border:3px solid #1769aa;border-radius:12px;padding:12px";
  document.body.append(panel);
  const add = (tag, text) => { const e = document.createElement(tag); e.textContent = text; panel.append(e); return e; };

  async function load() {
    try {
      const response = await fetch(API, { headers });
      const data = await response.json();
      panel.textContent = "";
      if (!response.ok) return add("b", data.message);
      add("h3", "🚚 Deliveries due: " + data.deliveries.length);
      data.deliveries.forEach((d) => {
        add("p", d.full_name + " - " + d.username + " | " + d.name + " | " + d.address);
        add("button", "📦 Sent").onclick = async () => {
          const reply = await fetch(API + "/" + d.id + "/sent", { method: "POST", headers });
          alert((await reply.json()).message);
          load();
        };
      });
    } catch (error) { panel.textContent = "Deliveries not loading. Check Flask."; }
  }
  load();
  setInterval(load, 15000);
})();
