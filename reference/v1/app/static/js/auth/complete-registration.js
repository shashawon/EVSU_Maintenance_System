const registrationForm = document.getElementById("google-registration-form");
const registrationStatus = document.getElementById("google-registration-status");

registrationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = {
    privacy_policy_accepted: registrationForm.elements.privacy_policy_accepted.checked,
    terms_accepted: registrationForm.elements.terms_accepted.checked,
  };
  registrationStatus.textContent = "Creating your account…";
  try {
    const response = await fetch("/auth/google/complete-registration", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || "Registration could not be completed.");
    localStorage.setItem("evsu_token", result.access_token);
    location.replace("/app");
  } catch (error) {
    registrationStatus.textContent = error.message;
  }
});
