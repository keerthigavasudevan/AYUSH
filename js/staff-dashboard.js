
let qrScanner = null;

// Scanner elements
const startButton = document.getElementById("startScanner");
const stopButton = document.getElementById("stopScanner");
const scanStatus = document.getElementById("scanStatus");

let scannerRunning = false;

// Start QR Scanner
startButton.addEventListener("click", async function () {

    if (scannerRunning) {
        scanStatus.textContent = "Scanner is already running.";
        return;
    }

    try {
        qrScanner = new Html5Qrcode("reader");

        await qrScanner.start(
            { facingMode: "environment" },
            {
                fps: 10,
                qrbox: { width: 220, height: 220 }
            },

            function (decodedText) {

                // Stop scanner after successful scan
                qrScanner.stop().then(function () {

                    scannerRunning = false;

                    scanStatus.textContent = "QR Code scanned successfully!";

                    // Read scanned token
                    if (decodedText.startsWith("AYUSH-DEMO:")) {

                        const token = decodedText.replace("AYUSH-DEMO:", "");

                        document.getElementById("patientId").value = token;

                        alert("AYUSH QR Code detected successfully!");

                    } else {
                        alert("Invalid AYUSH QR Code.");
                    }

                }).catch(function (error) {
                    console.error(error);
                });

            },

            function () {
                // Ignore continuous scanning errors
            }
        );

        scannerRunning = true;
        scanStatus.textContent = "Scanner is active. Scan patient's QR code.";

    } catch (error) {

        scanStatus.textContent = "Unable to access camera. Please allow camera permission.";
        console.error("Camera error:", error);

    }

});


// Stop QR Scanner
stopButton.addEventListener("click", async function () {

    if (qrScanner && scannerRunning) {

        try {
            await qrScanner.stop();
            scannerRunning = false;
            scanStatus.textContent = "Scanner stopped.";

        } catch (error) {
            console.error("Scanner stop error:", error);
        }

    } else {
        scanStatus.textContent = "Scanner is not running.";
    }

});


// Patient Verification

const verifyButton = document.getElementById("verifyPatientBtn");

if (verifyButton) {

    verifyButton.addEventListener("click", function () {

        const patientId = document.getElementById("patientId").value.trim();
        const message = document.getElementById("verificationMessage");

        if (!patientId) {
            message.textContent = "Please scan a patient QR code first.";
            message.style.color = "#E87955";
            return;
        }

        document.getElementById("verifyPatientId").textContent = patientId;
        document.getElementById("checkinPatientId").value = patientId;

        document.getElementById("verifyPatientName").textContent =
            "Pending backend verification";

        document.getElementById("verifyMobile").textContent =
            "Pending backend verification";

        document.getElementById("verifyConsent").textContent =
            "Not verified";

        message.textContent =
            "QR token received successfully. Patient identity verification is pending.";

        message.style.color = "#20A89A";

    });

}
