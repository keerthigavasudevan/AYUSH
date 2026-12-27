
document.getElementById("loginForm").addEventListener("submit", function(event) {

    event.preventDefault();

    const role = document.getElementById("role").value;
    const name = document.getElementById("name").value.trim();
    const userId = document.getElementById("userId").value.trim();
    const password = document.getElementById("password").value;

    if (!role || !name || !userId || !password) {
        alert("Please fill all the required fields.");
        return;
    }

    // Navigate according to selected role
    if (role === "patient") {

        window.location.href = "patient-profile.html";

    } 
    else if (role === "doctor") {

        window.location.href = "doctor-dashboard.html";

    } 
    else if (role === "staff") {

        window.location.href = "staff-dashboard.html";

    }

});
