document.addEventListener("DOMContentLoaded", async function () {
    const logoutLink = document.querySelector(".sidebar-bottom a");
    if (logoutLink) {
        logoutLink.addEventListener("click", function () {
            sessionStorage.removeItem("ayush_token");
            sessionStorage.removeItem("ayush_role");
            sessionStorage.removeItem("ayushPatientProfile");
        });
    }

    let patient = null;
    const savedProfile = sessionStorage.getItem("ayushPatientProfile");
    if (savedProfile) {
        patient = JSON.parse(savedProfile);
    }

    // Check that the user has logged in as a patient
    const token = sessionStorage.getItem("ayush_token");
    const role = sessionStorage.getItem("ayush_role");

    if (!token || role !== "patient") {
        window.location.href = "login.html";
        return;
    }

    // Start with an empty profile if none is saved
    patient = patient || {};

// Generate a temporary demo QR token
let qrToken = sessionStorage.getItem("ayushDemoQrToken");

if (!qrToken) {
    qrToken = crypto.randomUUID();
    sessionStorage.setItem("ayushDemoQrToken", qrToken);
}

// Generate QR code
const qrContainer = document.getElementById("patientQRCode");

if (qrContainer && typeof QRCode !== "undefined") {

    qrContainer.innerHTML = "";

    new QRCode(qrContainer, {
        text: "AYUSH-DEMO:" + qrToken,
        width: 180,
        height: 180,
        colorDark: "#17324D",
        colorLight: "#FFFFFF",
        correctLevel: QRCode.CorrectLevel.H
    });

} else {
    console.error("QR Code library or QR container not found.");
}
// Download QR Code
const downloadButton = document.getElementById("downloadQR");

if (downloadButton) {
    downloadButton.addEventListener("click", function () {

        const qrCanvas = qrContainer.querySelector("canvas");
        const qrImage = qrContainer.querySelector("img");

        const imageURL = qrCanvas
            ? qrCanvas.toDataURL("image/png")
            : qrImage?.src;

        if (!imageURL) {
            alert("QR Code is not ready yet.");
            return;
        }

        const link = document.createElement("a");
        link.href = imageURL;
        link.download = "AYUSH-Patient-QR.png";
        link.click();
    });
}

    // Calculate age
    function calculateAge(dob) {
        if (!dob) return "Not added";

        const birthDate = new Date(dob + "T00:00:00");
        const today = new Date();

        let age = today.getFullYear() - birthDate.getFullYear();

        const birthdayNotReached =
            today.getMonth() < birthDate.getMonth() ||
            (today.getMonth() === birthDate.getMonth() &&
             today.getDate() < birthDate.getDate());

        if (birthdayNotReached) {
            age--;
        }

        return age + " years";
    }

    // Display helper
    function display(id, value) {
        const element = document.getElementById(id);

        if (element) {
            element.textContent = value || "Not added";
        }
    }

    // Patient name
    display("welcomeName", "Hello, " + patient.fullName + "! 👋");
    display("topPatientName", patient.fullName);

    // Profile initial
    const initial = document.getElementById("profileInitial");

    if (initial && patient.fullName) {
        initial.textContent = patient.fullName.charAt(0).toUpperCase();
    }

    // Personal information
    display("displayName", patient.fullName);
    display("displayPatientId", patient.patientId);
    display("displayAge", calculateAge(patient.dob));
    display("displayGender", patient.gender);
    display("displayBloodGroup", patient.bloodGroup);
    display("displayMobile", patient.mobile);

    // Medical information
    display("displayConditions", patient.conditions);
    display("displayAllergies", patient.allergies);
    display("displaySurgeries", patient.surgeries);
    display("displayMedications", patient.medications);
    display("displayAddress", patient.address);

    // Emergency contact
    const emergencyDetails =
        patient.emergencyName || patient.emergencyMobile
            ? [patient.emergencyName, patient.emergencyMobile]
                .filter(Boolean).join(" - ")
            : "Not added";

    display("displayEmergency", emergencyDetails);

});
