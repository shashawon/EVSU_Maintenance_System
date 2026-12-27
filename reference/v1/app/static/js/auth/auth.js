import { api, readableError } from "../shared/api-client.js";

const $ = (id) => document.getElementById(id);

function activateTab(tab) {
  document.querySelectorAll(".tab").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.add("hidden"));
  $(`${tab}-form`)?.classList.remove("hidden");
}

export function initializeAuth({ showError }) {
  const showMessage = (message) => { $("auth-message").textContent = message; };
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => activateTab(button.dataset.tab));
  });

  $("register-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    data.privacy_policy_accepted = form.elements.privacy_policy_accepted.checked;
    data.terms_accepted = form.elements.terms_accepted.checked;
    try {
      const result = await api("/auth/register", { method: "POST", body: data });
      showMessage(result.message);
      activateTab("verify");
      $("verify-form").elements.email.value = data.email;
    } catch (error) {
      showError("Registration failed", error.message);
    }
  });

  $("verify-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    try {
      const result = await api("/auth/verify", { method: "POST", body: data });
      showMessage(result.message);
      activateTab("login");
    } catch (error) {
      showError("Email verification failed", error.message);
    }
  });

  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = new URLSearchParams({
      username: form.get("username"),
      password: form.get("password"),
      privacy_policy_accepted: form.get("privacy_policy_accepted") === "on",
      terms_accepted: form.get("terms_accepted") === "on",
    });
    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });
      const result = await response.json().catch(() => ({ detail: "Unexpected server response" }));
      if (response.status === 428) {
        $("login-policy-consent").classList.remove("hidden");
        showMessage(result.detail);
        return;
      }
      if (!response.ok) throw new Error(readableError(result.detail));
      localStorage.setItem("evsu_token", result.access_token);
      location.assign("/app");
    } catch (error) {
      showError("Sign in failed", error.message);
    }
  });

  $("forgot-button").addEventListener("click", async () => {
    const email = $("login-form").elements.username.value;
    if (!email) {
      showMessage("Enter your email first.");
      return;
    }
    try {
      await api("/auth/forgot-password", { method: "POST", body: { email } });
      location.href = `/reset-password?email=${encodeURIComponent(email)}&sent=1`;
    } catch (error) {
      showError("Password reset request failed", error.message);
    }
  });
}
