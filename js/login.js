
const API_BASE_URL = "http://127.0.0.1:5000/api/v1";

document.getElementById("loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const role = document.getElementById("role").value;
    const username = document.getElementById("userId").value.trim();
    const password = document.getElementById("password").value;
    if (!["patient", "doctor", "staff"].includes(role)) {
        alert("Please select a supported account role.");
        return;
    }

    const loginPath = role === "patient" ? "/auth/patient/login" : "/auth/login";

    if (!role || !username || !password) {
        alert("Please enter your role, username, and password.");
        return;
    }

    let response;
    try {
        response = await fetch(API_BASE_URL + loginPath, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
    } catch {
        alert("Cannot reach the backend. Check that it is running and CORS is configured.");
        return;
    }

    let result;
    try {
        result = await response.json();
    } catch {
        alert("The backend returned an invalid response.");
        return;
    }

    if (!response.ok) {
        if (response.status === 503 && result.error === "database_unavailable") {
            alert("Database unavailable. Check that MySQL is running and the backend database settings are correct.");
            return;
        }
        alert(result.error || "Login failed. Check your username and password.");
        return;
    }

    const accountRole = role === "patient" ? "patient" : result.role;
    const dashboard = {
        patient: "patient-dashboard.html",
        doctor: "doctor-dashboard.html",
        admin: "staff-dashboard.html",
        receptionist: "staff-dashboard.html",
        pharmacy: "staff-dashboard.html",
    }[accountRole];
    if (!dashboard) {
        alert("The backend returned an unsupported account role.");
        return;
    }

    sessionStorage.setItem("ayush_access_token", result.access_token);
    sessionStorage.setItem("ayush_role", accountRole);
    window.location.href = dashboard;
});
