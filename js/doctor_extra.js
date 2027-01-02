(async () => {
  const box = document.createElement("section");
  box.className = "section";
  const add = (tag, text) => { const e = document.createElement(tag); e.textContent = text; box.append(e); return e; };
  try {
    const response = await fetch("http://127.0.0.1:5001/api/doctor/extra",
      { headers: { "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") } });
    const data = await response.json();
    if (!response.ok) return;
    add("h2", "Voice Intake (English)");
    (data.voice.length ? data.voice : ["No voice intake"]).forEach((line) => add("p", line));
    add("small", "Labels auto-translated. Spoken free text is in the original language. Please verify.");
    add("h2", "Medicines");
    data.medicines.forEach((m) => add("p", m.name + " at " + m.time + (m.delivery ? " (delivery requested)" : "")));
    add("h2", "Reports / X-rays");
    data.reports.forEach((url, i) => {
      const a = add("a", "Open report " + (i + 1));
      a.href = url; a.target = "_blank"; a.style.display = "block";
    });
  } catch (error) { add("p", "Could not load extra details."); }
  document.querySelector("#summary").after(box);
})();
