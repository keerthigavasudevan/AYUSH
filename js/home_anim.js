(() => {
  // Respect the "reduce motion" setting
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const style = document.createElement("style");
  style.textContent = `
    img[src*="ayush-logo"] { animation: logo3d 4s ease-in-out infinite; }
    img[src*="hero-image"] { animation: float 5s ease-in-out infinite, slideIn 1.2s ease-out; }
    h1 { animation: slideUp 1s ease-out; }
    h1 span { background: linear-gradient(90deg,#1769aa,#20a89a,#1769aa); background-size: 200%;
              -webkit-background-clip: text; background-clip: text; color: transparent; animation: shine 4s linear infinite; }
    a { transition: scale .25s, translate .25s; }
    a:hover { scale: 1.06; translate: 0 -3px; }
    .reveal { opacity: 0; translate: 0 60px; transition: opacity .8s, translate .8s; }
    .reveal.show { opacity: 1; translate: 0 0; }
    .flyer { position: fixed; bottom: -60px; z-index: 50; pointer-events: none; opacity: .5; animation: fly linear infinite; }
    @keyframes logo3d { 0%,100% { transform: perspective(600px) rotateY(-30deg); translate: 0 0; }
                        50% { transform: perspective(600px) rotateY(30deg); translate: 0 -8px; } }
    @keyframes float { 0%,100% { translate: 0 0; } 50% { translate: 0 -20px; } }
    @keyframes slideIn { from { opacity: 0; scale: .85; } to { opacity: 1; scale: 1; } }
    @keyframes slideUp { from { opacity: 0; translate: 0 40px; } to { opacity: 1; translate: 0 0; } }
    @keyframes shine { to { background-position: 200%; } }
    @keyframes fly { to { transform: translateY(-115vh) rotate(360deg); } }
  `;
  document.head.append(style);

  // Floating medical icons
  ["💊", "🩺", "❤️", "➕", "📋", "🏥", "💉", "🧬"].forEach((icon, i) => {
    const item = document.createElement("span");
    item.className = "flyer";
    item.textContent = icon;
    item.style.cssText = `left:${5 + i * 12}%;font-size:${22 + (i % 3) * 8}px;` +
      `animation-duration:${12 + (i % 4) * 3}s;animation-delay:${i * 1.3}s`;
    document.body.append(item);
  });

  // Sections appear while scrolling
  const watcher = new IntersectionObserver((entries) => entries.forEach((entry) => {
    if (entry.isIntersecting) entry.target.classList.add("show");
  }), { threshold: 0.1 });
  document.querySelectorAll("section").forEach((section, i) => {
    if (i === 0) return;
    section.classList.add("reveal");
    watcher.observe(section);
  });
})();

(() => { // ayushSplash
  const splash = document.createElement("div");
  splash.style.cssText = "position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center";
  const panel = (side) => {
    const p = document.createElement("div");
    p.style.cssText = "position:absolute;top:0;bottom:0;width:50.5%;background:#fff;transition:translate 1s ease-in-out;" + side + ":0";
    splash.append(p);
    return p;
  };
  const left = panel("left"), right = panel("right");
  const logo = document.createElement("img");
  logo.src = "images/ayush-logo.png";
  logo.style.cssText = "position:relative;width:min(70vw,600px);animation:none";
  splash.append(logo);
  document.body.append(splash);
  logo.animate([
    { opacity: 0, transform: "perspective(900px) scale(.2) rotateY(-180deg)" },
    { opacity: 1, transform: "perspective(900px) scale(1.1) rotateY(0deg)", offset: .75 },
    { opacity: 1, transform: "perspective(900px) scale(1) rotateY(0deg)" }], { duration: 2000, fill: "both" });
  setTimeout(() => {
    logo.animate([{ opacity: 1 }, { opacity: 0, transform: "scale(1.6)" }], { duration: 600, fill: "forwards" });
    left.style.translate = "-100% 0";
    right.style.translate = "100% 0";
    setTimeout(() => splash.remove(), 1100);
  }, 2600);
})();

(() => { // ayushHub
  const img = document.querySelector('img[src*="hero-image"]');
  if (!img) return;
  const icon = (code) => String.fromCodePoint(code);
  const nodes = [[300, 70, 0x1F3A4, "Voice", "#7e57c2"], [500, 190, 0x1F4CB, "Reports", "#1769aa"],
    [430, 390, 0x1FA7A, "Doctor", "#20a89a"], [170, 390, 0x1F48A, "Medicine", "#ef6c00"],
    [100, 190, 0x1F3E5, "Hospital", "#c62828"]];
  const text = (x, y, size, value, color) =>
    `<text x="${x}" y="${y}" font-size="${size}" text-anchor="middle" font-weight="bold" fill="${color || "#17324D"}">${value}</text>`;
  let svg = '<svg viewBox="0 0 600 540" style="width:100%;max-width:640px;font-family:sans-serif">';
  nodes.forEach(([x, y, , , color], i) => {
    svg += `<path id="link${i}" d="M${x} ${y} L300 240" stroke="${color}" stroke-width="3" stroke-dasharray="6 8" fill="none">
      <animate attributeName="stroke-dashoffset" from="28" to="0" dur="1s" repeatCount="indefinite"/></path>
      <circle r="8" fill="${color}"><animateMotion dur="2s" begin="${i * 0.4}s" repeatCount="indefinite"><mpath href="#link${i}"/></animateMotion></circle>`;
  });
  for (const delay of [0, 1]) {
    svg += `<circle cx="300" cy="240" r="70" fill="none" stroke="#20a89a" stroke-width="4">
      <animate attributeName="r" values="70;130" dur="2s" begin="${delay}s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values=".8;0" dur="2s" begin="${delay}s" repeatCount="indefinite"/></circle>`;
  }
  svg += '<circle cx="300" cy="240" r="72" fill="#17324D"/>' + text(300, 250, 52, icon(0x1F464), "#fff") +
    text(300, 290, 15, "ONE PATIENT", "#fff");
  nodes.forEach(([x, y, code, label, color], i) => {
    svg += `<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -12;0 0" dur="3s" begin="${i * 0.5}s" repeatCount="indefinite"/>
      <circle cx="${x}" cy="${y}" r="46" fill="#fff" stroke="${color}" stroke-width="5"/>` +
      text(x, y + 13, 36, icon(code)) + text(x, y + 68, 18, label, color) + "</g>";
  });
  svg += `<path d="M20 500 H180 l15 -18 l15 18 H250 l14 -50 l18 74 l16 -24 H390 l15 -18 l15 18 H580"
    fill="none" stroke="#e53935" stroke-width="4" stroke-dasharray="900">
    <animate attributeName="stroke-dashoffset" values="900;0;-900" dur="4s" repeatCount="indefinite"/></path></svg>`;
  const box = document.createElement("div");
  box.style.cssText = "flex:1;text-align:center";
  box.innerHTML = svg;
  img.replaceWith(box);
})();
