(() => {
  const API = "http://127.0.0.1:5001/api/history";
  const headers = { "Content-Type": "application/json",
                    "Authorization": "Bearer " + sessionStorage.getItem("ayush_token") };
  const questions = [
    ["conditions", "உங்களுக்கு ஏதாவது நோய் இருக்கா? பி.பி, சுகர் மாதிரி?"],
    ["allergies", "எந்த மருந்தாவது, சாப்பாடாவது ஒத்துக்காதா?"],
    ["surgeries", "இதுக்கு முன்னாடி ஆபரேஷன் பண்ணி இருக்கீங்களா?"],
    ["medications", "இப்போ என்ன மாத்திரை சாப்பிடுறீங்க?"],
    ["address", "உங்க வீட்டு விலாசம் சொல்லுங்க"],
    ["emergencyMobile", "அவசரத்துக்கு யாருக்கு போன் பண்ணனும்? நம்பர் சொல்லுங்க"]];
  const ids = { conditions: "displayConditions", allergies: "displayAllergies", surgeries: "displaySurgeries",
                medications: "displayMedications", address: "displayAddress" };
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const $ = (id) => document.getElementById(id);

  document.querySelector("#medicalInfo h2").insertAdjacentHTML("afterend",
    '<button id="vStart" style="font-size:22px;padding:14px">🎤 பேசி சொல்லுங்க</button>' +
    '<div id="vBox" hidden style="text-align:center;font-size:22px"><p id="vQ"></p><p><b id="vA"></b></p>' +
    '<button id="vMic">🎤 பேசுங்க</button> <button id="vOk">✅ சரி</button> ' +
    '<button id="vNone">❌ இல்ல</button></div>');

  let step = 0, heard = "", rec = null;

  function show(history) {
    for (const [field, id] of Object.entries(ids)) if (history[field]) $(id).textContent = history[field];
    if (history.emergencyMobile) $("displayEmergency").textContent = history.emergencyMobile;
  }
  async function call(options) {
    try {
      const response = await fetch(API, { headers, ...options });
      const data = await response.json();
      if (!response.ok) { alert(data.message); return false; }
      show(data.history);
      return true;
    } catch (error) { alert("Server error. Check Flask window."); return false; }
  }
  function listen() {
    if (!Recognition) return alert("Chrome or Edge needed");
    if (rec) rec.abort();
    speechSynthesis.cancel();
    const asked = step;
    rec = new Recognition();
    rec.lang = "ta-IN";
    rec.onstart = () => $("vMic").textContent = "🔴 கேக்குறேன்...";
    rec.onend = () => $("vMic").textContent = "🎤 பேசுங்க";
    rec.onresult = (e) => {
      if (asked !== step) return;
      heard = e.results[0][0].transcript;
      $("vA").textContent = heard;
    };
    rec.start();
  }
  function ask() {
    heard = "";
    $("vA").textContent = "";
    $("vQ").textContent = (step + 1) + "/" + questions.length + "  " + questions[step][1];
    const voice = speechSynthesis.getVoices().find((v) => v.lang.startsWith("ta"));
    if (!voice) return listen();
    speechSynthesis.cancel();
    const speech = new SpeechSynthesisUtterance(questions[step][1]);
    speech.voice = voice;
    speech.lang = voice.lang;
    const asked = step;
    speech.onend = () => { if (asked === step) listen(); };
    speechSynthesis.speak(speech);
  }
  async function next(value) {
    if (rec) rec.abort();
    if (!(await call({ method: "PATCH", body: JSON.stringify({ [questions[step][0]]: value }) }))) return;
    step++;
    if (step < questions.length) return ask();
    $("vBox").hidden = true;
    $("vStart").hidden = false;
    alert("நன்றி! சேமிச்சாச்சு");
  }

  $("vStart").onclick = () => { step = 0; $("vStart").hidden = true; $("vBox").hidden = false; ask(); };
  $("vMic").onclick = listen;
  $("vOk").onclick = () => heard ? next(heard) : listen();
  $("vNone").onclick = () => next("None");
  speechSynthesis.getVoices();
  call({});
})();
