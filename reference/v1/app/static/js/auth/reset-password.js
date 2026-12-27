const resetRequestForm = document.getElementById("reset-request-form");
const resetForm = document.getElementById("reset-password-form");
const resetStatus = document.getElementById("reset-status");
const requestedEmail = new URLSearchParams(location.search).get("email") || "";
resetRequestForm.elements.email.value = requestedEmail;
resetForm.elements.email.value = requestedEmail;

if (new URLSearchParams(location.search).has("sent")) {
  resetStatus.textContent = "If the account exists, a reset code has been sent. Check your email or the local server terminal.";
}

resetRequestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = resetRequestForm.elements.email.value.trim();
  resetForm.elements.email.value = email;
  resetStatus.textContent = "Requesting a reset code…";
  try {
    const response = await fetch("/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || "Could not request a reset code.");
    history.replaceState({}, "", `/reset-password?email=${encodeURIComponent(email)}&sent=1`);
    resetStatus.textContent = "If the account exists, a reset code has been sent. Check your email or the local server terminal.";
  } catch (error) {
    resetStatus.textContent = error.message;
  }
});

resetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = Object.fromEntries(new FormData(resetForm));
  resetStatus.textContent = "Updating your password…";
  try {
    const response = await fetch("/auth/reset-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || "Could not reset the password.");
    resetStatus.textContent = `${result.message} You can now sign in.`;
    resetForm.reset();
  } catch (error) {
    resetStatus.textContent = error.message;
  }
});
