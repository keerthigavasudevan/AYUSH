(() => {
  const API = "http://127.0.0.1:5001/api/";
  const auth = { "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") };
  const records = document.querySelector("#records");
  const reminders = document.querySelector("#reminders");
  records.querySelector(".empty-state").remove();
  reminders.querySelector(".empty-state").remove();

  reminders.insertAdjacentHTML("beforeend",
    '<input id="medName" placeholder="Medicine name"> <input id="medTime" type="time"> ' +
    '<input id="medCount" type="number" min="1" placeholder="Tablets you have"> ' +
    '<input id="medPerDay" type="number" min="1" placeholder="Per day"> ' +
    '<label><input id="medDelivery" type="checkbox"> 🚚 Home delivery</label> ' +
    '<button id="medAdd">➕ Add</button> <button id="alarmOn">🔔 Alarm ON</button><ul id="medList"></ul>');
  records.insertAdjacentHTML("beforeend",
    '<input id="repFile" type="file" accept="image/jpeg,image/png,application/pdf"> ' +
    '<button id="repUpload">📤 Upload report</button><div id="repList"></div>');

  const $ = (id) => document.getElementById(id);
  const add = (parent, tag, text) => {
    const e = document.createElement(tag); e.textContent = text; parent.append(e); return e;
  };
  let medicines = [], audio = null, rung = "";

  async function call(path, options = {}) {
    try {
      const response = await fetch(API + path, { ...options, headers: { ...auth, ...options.headers } });
      const data = await response.json();
      if (!response.ok) return alert(data.message);
      return data;
    } catch (error) { alert("Server error. Check Flask window."); }
  }
  function showMedicines(data) {
    if (!data) return;
    medicines = data.medicines;
    $("medList").textContent = "";
    medicines.forEach((m) => {
      const counted = m.tablets !== null;
      const low = counted && m.tablets <= m.per_day * 3;
      const li = add($("medList"), "li", m.time + " - " + m.name +
        (counted ? " | " + m.tablets + " tablets left " : " ") +
        (low ? "⚠️ தீர போகுது" + (m.delivery ? " - 🚚 delivery list-ல இருக்கு " : " ") : ""));
      if (low) li.style.color = "#c62828";
      if (!counted || m.tablets === 0) return;
      add(li, "button", "✅ சாப்பிட்டேன்").onclick = async () => {
        if (confirm(m.name + ": ஒரு மாத்திரை சாப்பிட்டீங்களா?"))
          showMedicines(await call("medicines/" + m.id + "/taken", { method: "POST" }));
      };
    });
  }
  function showReports(data) {
    if (!data) return;
    $("repList").textContent = "";
    data.reports.forEach((r) => {
      const p = add($("repList"), "p", r.summary);
      p.style.whiteSpace = "pre-line";
      const a = add($("repList"), "a", "Open file");
      a.href = r.url; a.target = "_blank";
    });
  }
  function beep() {
    [0, 0.6, 1.2, 1.8, 2.4].forEach((delay) => {
      const tone = audio.createOscillator();
      tone.frequency.value = 880;
      tone.connect(audio.destination);
      tone.start(audio.currentTime + delay);
      tone.stop(audio.currentTime + delay + 0.4);
    });
  }

  $("alarmOn").onclick = () => { audio = new AudioContext(); beep(); $("alarmOn").textContent = "🔔 Alarm ready"; };
  $("medAdd").onclick = async () => showMedicines(await call("medicines", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: $("medName").value.trim(), time: $("medTime").value,
                           delivery: $("medDelivery").checked,
                           tablets: $("medCount").value, perDay: $("medPerDay").value }) }));
  $("repUpload").onclick = async () => {
    const body = new FormData();
    body.append("file", $("repFile").files[0] || "");
    $("repUpload").textContent = "Reading...";
    showReports(await call("my/reports", { method: "POST", body }));
    $("repUpload").textContent = "📤 Upload report";
  };
  setInterval(() => {
    const now = new Date().toTimeString().slice(0, 5);
    const due = medicines.filter((m) => m.time === now);
    if (!due.length || rung === now) return;
    rung = now;
    if (audio) beep();
    setTimeout(() => alert("⏰ Medicine time: " + due.map((m) => m.name).join(", ")), 3000);
  }, 5000);

  call("medicines").then(showMedicines);
  call("my/reports").then(showReports);
})();
