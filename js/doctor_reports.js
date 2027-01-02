(async () => {
  const response = await fetch("http://127.0.0.1:5001/api/doctor/reports",
    { headers: { "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") } });
  if (!response.ok) return;
  const data = await response.json();
  const box = document.createElement("section");
  box.className = "section";
  const add = (tag, text) => { const e = document.createElement(tag); e.textContent = text; box.append(e); return e; };
  add("h2", "Report Findings (AI read, please verify)");
  if (!data.reports.length) add("p", "No reports uploaded");
  data.reports.forEach((r) => {
    add("p", r.summary).style.whiteSpace = "pre-line";
    const a = add("a", "Open original file");
    a.href = r.url; a.target = "_blank";
  });
  document.querySelector("#summary").after(box);
})();
