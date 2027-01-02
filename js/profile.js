document.getElementById("patientProfileForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const ids = ["fullName", "patientId", "dob", "gender", "mobile", "bloodGroup", "address",
        "conditions", "allergies", "surgeries", "medications", "emergencyName", "emergencyMobile"];
    const patient = {};
    ids.forEach((id) => patient[id] = document.getElementById(id).value.trim());

    try {
        const response = await fetch("http://127.0.0.1:5001/api/history", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + sessionStorage.getItem("ayush_token"),
            },
            body: JSON.stringify(patient),
        });
        const data = await response.json();

        if (!response.ok) {
            alert(data.message);
            return;
        }

        sessionStorage.setItem("ayushPatientProfile", JSON.stringify(patient));
        alert("Your profile has been saved successfully!");
        window.location.href = "patient-dashboard.html";
    } catch (error) {
        alert("Could not save. Check that Flask is running.");
    }
});
