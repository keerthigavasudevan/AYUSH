document.getElementById("loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const role = document.getElementById("role").value;
    const username = document.getElementById("userId").value.trim();
    const password = document.getElementById("password").value;

    try {
        const response = await fetch("http://127.0.0.1:5001/api/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role, username, password }),
        });
        const data = await response.json();

        if (!response.ok) {
            alert(data.message);
            return;
        }

        sessionStorage.setItem("ayush_role", data.role);
        sessionStorage.setItem("ayush_username", username);
        sessionStorage.setItem("ayush_token", data.token);

        if (data.role === "patient") {
            sessionStorage.setItem("ayushPatientProfile", JSON.stringify({
                fullName: data.full_name,
                mobile: username,
            }));
        }

        window.location.href = `${data.role}-dashboard.html`;
    } catch (error) {
        alert("Cannot connect to the server. Check that Flask is running.");
    }
});
