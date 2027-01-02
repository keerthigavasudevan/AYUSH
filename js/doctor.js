const token = sessionStorage.getItem("ayush_token");

document.querySelector(".logout").addEventListener("click", () => sessionStorage.clear());

async function loadPatient() {
    if (!token || sessionStorage.getItem("ayush_role") !== "doctor") {
        window.location.href = "login.html";
        return;
    }

    try {
        const response = await fetch("http://127.0.0.1:5001/api/doctor/patient", {
            headers: { "Authorization": "Bearer " + token },
        });
        const data = await response.json();
        if (!response.ok) {
            alert(data.message);
            window.location.href = "login.html";
            return;
        }

        const p = data.patient;
        const name = document.querySelector(".patient-info h3");
        if (!p) {
            name.textContent = "No patient records yet";
            return;
        }

        const age = p.dob ? Math.floor((Date.now() - new Date(p.dob)) / 31557600000) + " Years" : "Not added";
        name.textContent = p.full_name;

        const details = document.querySelectorAll(".patient-info p");
        details[0].textContent = "Mobile: " + p.username;
        details[1].textContent = "Age: " + age;
        details[2].textContent = "Gender: " + (p.gender || "Not added");
        details[3].textContent = "Blood Group: " + (p.blood_group || "Not added");

        const cards = document.querySelectorAll(".info-card p");
        [p.conditions, p.allergies, p.surgeries, p.medications]
            .forEach((value, i) => cards[i].textContent = value || "No information available");

        document.querySelector("#summary h2").textContent = "Health Summary";
        document.querySelector(".summary-card p").textContent = p.summary;
        document.querySelector(".summary-card .note").textContent =
            "Auto-generated from patient answers. Doctor must verify.";
    } catch (error) {
        alert("Cannot load patient. Check that Flask is running.");
    }
}

loadPatient();
