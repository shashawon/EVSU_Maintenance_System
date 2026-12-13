import { initializeAuth } from "./auth.js";

let previousAuthFocus = null;
const authModal = document.getElementById("error-modal");

function showAuthError(title, message) {
  if (authModal.classList.contains("hidden")) previousAuthFocus = document.activeElement;
  document.getElementById("error-title").textContent = title || "Something went wrong";
  document.getElementById("error-message").textContent = message || "Please try again.";
  authModal.classList.remove("hidden");
  document.getElementById("error-ok").focus();
}

function closeAuthError() {
  authModal.classList.add("hidden");
  if (previousAuthFocus?.isConnected) previousAuthFocus.focus();
}

document.getElementById("error-close").addEventListener("click", closeAuthError);
document.getElementById("error-ok").addEventListener("click", closeAuthError);
authModal.addEventListener("click", (event) => {
  if (event.target === authModal) closeAuthError();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !authModal.classList.contains("hidden")) closeAuthError();
});

initializeAuth({ showError: showAuthError });
