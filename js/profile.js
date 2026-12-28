
document.getElementById("patientProfileForm").addEventListener("submit", function (event) {
    event.preventDefault();

    // Get patient details
    const patient = {
        fullName: document.getElementById("fullName").value.trim(),
        patientId: document.getElementById("patientId").value.trim(),
        dob: document.getElementById("dob").value,
        gender: document.getElementById("gender").value,
        mobile: document.getElementById("mobile").value.trim(),
        bloodGroup: document.getElementById("bloodGroup").value,
        address: document.getElementById("address").value.trim(),

        conditions: document.getElementById("conditions").value.trim(),
        allergies: document.getElementById("allergies").value.trim(),
        surgeries: document.getElementById("surgeries").value.trim(),
        medications: document.getElementById("medications").value.trim(),

        emergencyName: document.getElementById("emergencyName").value.trim(),
        emergencyMobile: document.getElementById("emergencyMobile").value.trim()
    };

    // Check date of birth
    const today = new Date().toISOString().split("T")[0];

    if (patient.dob > today) {
        alert("Date of birth cannot be in the future.");
        return;
    }

    // Temporary frontend demo storage
    sessionStorage.setItem("ayushPatientProfile", JSON.stringify(patient));

    alert("Your profile has been saved successfully!");

    // Navigate to patient dashboard
    window.location.href = "patient-dashboard.html";
});
