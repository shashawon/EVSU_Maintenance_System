let token = localStorage.getItem("evsu_token");
let currentUser = null;
let currentRequests = [];
let departmentSecretaryRows = [];
let currentPage = "";
let notificationRows = [];
let notificationFilter = "all";
let undoBannerTimeout = null;
let previousErrorFocus = null;
const $ = (id) => document.getElementById(id);
const formatStatus = (status = "") =>
  String(status)
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
const roleLabels = {
  student: "Student",
  department_secretary: "Department Secretary",
  maintenance_secretary: "Maintenance Secretary",
  maintenance_staff: "Maintenance Staff",
};
async function api(path, options = {}) {
  const headers = options.headers || {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (
    !(options.body instanceof FormData) &&
    options.body &&
    typeof options.body !== "string"
  ) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, { ...options, headers });
  const data = await response
    .json()
    .catch(() => ({ detail: "Unexpected server response" }));
  if (!response.ok) throw new Error(readableError(data.detail));
  return data;
}
function readableError(detail) {
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const field = Array.isArray(item.loc)
          ? item.loc.slice(1).join(" → ")
          : "";
        return `${field ? `${field}: ` : ""}${item.msg || "Invalid value"}`;
      })
      .join("\n");
  }
  if (typeof detail === "string" && detail.trim()) return detail;
  if (detail && typeof detail === "object") {
    return (
      detail.message || detail.msg || "The request could not be completed."
    );
  }
  return "The request could not be completed.";
}
function showError(title, message) {
  const modal = $("error-modal");
  if (modal.classList.contains("hidden"))
    previousErrorFocus = document.activeElement;
  $("error-title").textContent = title || "Something went wrong";
  $("error-message").textContent = message || "Please try again.";
  modal.classList.remove("hidden");
  $("error-ok").focus();
}
function closeError() {
  const modal = $("error-modal");
  if (modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  if (previousErrorFocus?.isConnected && previousErrorFocus.focus) {
    previousErrorFocus.focus();
  }
}
function trapErrorModalFocus(event) {
  const modal = $("error-modal");
  if (modal.classList.contains("hidden")) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeError();
    return;
  }
  if (event.key !== "Tab") return;
  const controls = [...modal.querySelectorAll("button:not([disabled])")];
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (!modal.contains(document.activeElement)) {
    event.preventDefault();
    first.focus();
  } else if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}
document.addEventListener("keydown", trapErrorModalFocus);
$("error-close").addEventListener("click", closeError);
$("error-ok").addEventListener("click", closeError);
$("error-modal").addEventListener("click", (event) => {
  if (event.target === $("error-modal")) closeError();
});
window.addEventListener("unhandledrejection", (event) => {
  showError(
    "Something went wrong",
    event.reason?.message || String(event.reason || "Please try again."),
  );
  event.preventDefault();
});
function toast(message) {
  $("toast").textContent = message;
  $("toast").style.display = "block";
  setTimeout(() => ($("toast").style.display = "none"), 3500);
}
function renderAvatar(element, user) {
  if (!element || !user) return;
  if (user.avatar_url) {
    const image = document.createElement("img");
    image.src = user.avatar_url;
    image.alt = user.name || "Profile photo";
    element.replaceChildren(image);
  } else {
    const initials =
      `${user.first_name?.[0] || ""}${user.last_name?.[0] || ""}`.toUpperCase();
    element.textContent = initials || "U";
  }
}
function showMessage(message) {
  $("auth-message").textContent = message;
}
function activateTab(tab) {
  document
    .querySelectorAll(".tab")
    .forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document
    .querySelectorAll(".tab-panel")
    .forEach((p) => p.classList.add("hidden"));
  $(`${tab}-form`).classList.remove("hidden");
}
document
  .querySelectorAll(".tab")
  .forEach((b) =>
    b.addEventListener("click", () => activateTab(b.dataset.tab)),
  );
$("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  data.privacy_policy_accepted = e.target.elements.privacy_policy_accepted.checked;
  data.terms_accepted = e.target.elements.terms_accepted.checked;
  try {
    const r = await api("/auth/register", { method: "POST", body: data });
    showMessage(r.message);
    activateTab("verify");
    $("verify-form").elements.email.value = data.email;
  } catch (err) {
    showError("Registration failed", err.message);
  }
});
$("verify-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  try {
    const r = await api("/auth/verify", { method: "POST", body: data });
    showMessage(r.message);
    activateTab("login");
  } catch (err) {
    showError("Email verification failed", err.message);
  }
});
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const body = new URLSearchParams({
    username: form.get("username"),
    password: form.get("password"),
  });
  try {
    const r = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    const data = await r
      .json()
      .catch(() => ({ detail: "Unexpected server response" }));
    if (!r.ok) throw new Error(readableError(data.detail));
    token = data.access_token;
    localStorage.setItem("evsu_token", token);
    await loadApp();
  } catch (err) {
    showError("Sign in failed", err.message);
  }
});
$("forgot-button").addEventListener("click", async () => {
  const email = $("login-form").elements.username.value;
  if (!email) {
    showMessage("Enter your email first.");
    return;
  }
  try {
    const r = await api("/auth/forgot-password", {
      method: "POST",
      body: { email },
    });
    showMessage(r.message + " Open the reset-password page to enter your code.");
  } catch (err) {
    showError("Password reset request failed", err.message);
  }
});
$("logout-button").addEventListener("click", () => {
  localStorage.removeItem("evsu_token");
  token = null;
  location.reload();
});
function setSidebarOpen(open) {
  $("app-sidebar").classList.toggle("open", open);
  $("sidebar-backdrop").classList.toggle("open", open);
  $("sidebar-toggle").setAttribute("aria-expanded", String(open));
  $("sidebar-toggle").setAttribute(
    "aria-label",
    open ? "Close navigation menu" : "Open navigation menu",
  );
  document.body.classList.toggle("menu-open", open);
}
$("sidebar-toggle").addEventListener("click", () => {
  setSidebarOpen(!$("app-sidebar").classList.contains("open"));
});
$("sidebar-backdrop").addEventListener("click", () => setSidebarOpen(false));
window.addEventListener("resize", () => {
  if (window.innerWidth > 900) setSidebarOpen(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setSidebarOpen(false);
});
async function loadApp() {
  try {
    currentUser = await api("/users/me");
    $("auth-view").classList.add("hidden");
    $("app-view").classList.remove("hidden");
    $("sidebar-toggle").classList.remove("hidden");
    $("side-name").textContent = currentUser.name;
    renderAvatar($("avatar"), currentUser);
    $("side-role").textContent = roleLabels[currentUser.role];
    const profileShortcut = document.querySelector(".profile-mini");
    profileShortcut.setAttribute("role", "button");
    profileShortcut.setAttribute("tabindex", "0");
    profileShortcut.setAttribute("aria-label", "Open your profile");
    profileShortcut.onclick = () => showPage("Profile");
    profileShortcut.onkeydown = (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        showPage("Profile");
      }
    };
    $("role-pill").textContent = roleLabels[currentUser.role];
    $("user-area").textContent = currentUser.name;
    buildNavigation();
    await updateUnreadCount();
    if (!window.notificationPolling) {
      window.notificationPolling = window.setInterval(pollNotifications, 30000);
    }
    if (
      currentUser.role === "department_secretary" &&
      currentUser.profile?.assignment_status !== "approved"
    ) {
      await showPage("Department Assignment");
    } else {
      await showPage("Dashboard");
    }
  } catch (e) {
    localStorage.removeItem("evsu_token");
    token = null;
    $("auth-view").classList.remove("hidden");
    $("app-view").classList.add("hidden");
    $("sidebar-toggle").classList.add("hidden");
    setSidebarOpen(false);
    showError("Unable to load your account", e.message);
  }
}
function buildNavigation() {
  const common = ["Dashboard", "Requests", "History", "Notifications"];
  const nav = $("navigation");
  if (!nav.dataset.scrollIndicatorBound) {
    nav.addEventListener(
      "scroll",
      () => {
        nav.classList.add("is-scrolling");
        clearTimeout(nav.scrollIndicatorTimeout);
        nav.scrollIndicatorTimeout = setTimeout(
          () => nav.classList.remove("is-scrolling"),
          650,
        );
      },
      { passive: true },
    );
    nav.dataset.scrollIndicatorBound = "true";
  }
  nav.innerHTML = "";
  common.forEach((name) => {
    const b = document.createElement("button");
    b.className = "nav-btn";
    b.dataset.page = name;
    if (name === "Notifications") {
      b.innerHTML =
        'Notifications <span id="notification-badge" class="notification-badge hidden" aria-label="Unread notifications">0</span>';
    } else {
      b.textContent = name;
    }
    b.onclick = () => showPage(name);
    nav.appendChild(b);
  });
  if (currentUser.role === "department_secretary") {
    const b = document.createElement("button");
    b.className = "nav-btn";
    b.dataset.page = "Department Assignment";
    b.textContent = "Department Assignment";
    b.onclick = () => showPage("Department Assignment");
    nav.appendChild(b);
  }
  if (currentUser.role === "maintenance_secretary") {
    [
      "Users",
      "Department Secretaries",
      "Departments",
      "Locations",
      "Triage Queue",
      "Reports",
    ].forEach((name) => {
      const b = document.createElement("button");
      b.className = "nav-btn";
      b.dataset.page = name;
      b.textContent = name;
      b.onclick = () => showPage(name);
      nav.appendChild(b);
    });
  }
  const profileButton = document.createElement("button");
  profileButton.className = "nav-btn";
  profileButton.dataset.page = "Profile";
  profileButton.textContent = "Profile";
  profileButton.onclick = () => showPage("Profile");
  nav.appendChild(profileButton);
}
function setActiveNav(name) {
  document
    .querySelectorAll(".nav-btn")
    .forEach((b) => b.classList.toggle("active", b.dataset.page === name));
}
async function showPage(name) {
  currentPage = name;
  setActiveNav(name);
  setSidebarOpen(false);
  $("page-title").textContent = name;
  $("page-subtitle").textContent = `${roleLabels[currentUser.role]} portal`;
  const main = $("main-content");
  main.innerHTML = "";
  $("dashboard-cards").innerHTML = "";
  if (
    currentUser.role === "department_secretary" &&
    currentUser.profile?.assignment_status !== "approved" &&
    name !== "Department Assignment"
  ) {
    setActiveNav("Department Assignment");
    await departmentAssignmentPage();
    return;
  }
  if (name === "Department Assignment") {
    await departmentAssignmentPage();
    return;
  }
  if (name === "Dashboard") {
    await dashboard();
    return;
  }
  if (name === "Requests") {
    await requestsPage();
    return;
  }
  if (name === "Notifications") {
    await notificationsPage();
    await updateUnreadCount();
    return;
  }
  if (name === "Profile") {
    profilePage();
    return;
  }
  if (name === "Users") {
    await usersPage();
    return;
  }
  if (name === "Department Secretaries") {
    await departmentSecretariesPage();
    return;
  }
  if (name === "Departments") {
    await departmentsPage();
    return;
  }
  if (name === "Locations") {
    await locationsPage();
    return;
  }
  if (name === "Triage Queue") {
    await triageQueuePage();
    return;
  }
  if (name === "Reports") {
    await reportsPage();
    return;
  }
  if (name === "History") {
    await requestsPage(true);
    return;
  }
}
async function dashboard() {
  currentRequests = await api("/requests");
  const counts = {
    total: currentRequests.length,
    pending: currentRequests.filter(
      (r) =>
        !["resolved", "rejected", "cancelled", "in_progress"].includes(
          r.status,
        ),
    ).length,
    in_progress: currentRequests.filter((r) => r.status === "in_progress")
      .length,
    resolved: currentRequests.filter((r) => r.status === "resolved").length,
  };
  $("dashboard-cards").className = "dashboard-summary-shell";
  $("dashboard-cards").innerHTML = `
    <div class="dashboard-summary">
      <article class="dashboard-total-card">
        <strong class="dashboard-total-value">${counts.total}</strong>
        <div class="dashboard-total-meta">
          <span>Total Requests</span>
        </div>
      </article>
      <div class="dashboard-status-list">
        <div class="dashboard-status-card"><span class="dashboard-status-badge pending" aria-hidden="true"></span><strong>${counts.pending}</strong><span>Pending</span></div>
        <div class="dashboard-status-card"><span class="dashboard-status-badge in-progress" aria-hidden="true"></span><strong>${counts.in_progress}</strong><span>In Progress</span></div>
        <div class="dashboard-status-card"><span class="dashboard-status-badge resolved" aria-hidden="true"></span><strong>${counts.resolved}</strong><span>Resolved</span></div>
      </div>
    </div>
`;
  const intro =
    currentUser.role === "student"
      ? "Report campus maintenance issues and track your requests."
      : currentUser.role === "department_secretary"
        ? "Review department concerns and confirm resources."
        : currentUser.role === "maintenance_staff"
          ? "View assigned work and report maintenance progress."
          : "Monitor requests, assign personnel, and verify completed work.";
  $("page-subtitle").textContent = intro;
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Recent Requests</h2>${["student", "department_secretary"].includes(currentUser.role) ? '<button class="primary" id="new-request">+ Submit Request</button>' : ""}</div><div id="request-table" class="${currentUser.role === "maintenance_secretary" ? "dashboard-request-table" : ""}"></div>`;
  if ($("new-request")) $("new-request").onclick = requestForm;
  renderRequestTable(currentRequests.slice(0, 8));
}
async function requestsPage(historyOnly = false) {
  currentRequests = await api("/requests");
  const closedStatuses = ["resolved", "rejected", "cancelled"];
  currentRequests = currentRequests.filter((request) =>
    historyOnly
      ? closedStatuses.includes(request.status)
      : !closedStatuses.includes(request.status),
  );
  $("main-content").innerHTML =
    `<div class="section-head"><h2>${historyOnly ? "Completed Maintenance History" : "Maintenance Requests"}</h2>${["student", "department_secretary"].includes(currentUser.role) ? '<button class="primary" id="new-request">+ Submit Request</button>' : ""}</div><div id="request-table"></div>`;
  if ($("new-request")) $("new-request").onclick = requestForm;
  renderRequestTable(currentRequests);
}
function renderRequestTable(rows) {
  if (!rows.length) {
    $("request-table").innerHTML =
      '<div class="empty card">No maintenance requests found.</div>';
    return;
  }
  $("request-table").innerHTML =
    `<div class="table-wrap"><table><thead><tr><th>Request ID</th><th>Description</th><th>Location</th><th>Submitted by</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows
      .map((r) => {
        const ownRequest =
          r.is_own_request === true || r.submitted_by === currentUser.id;
        const assignedToDepartment =
          currentUser.role === "department_secretary" &&
          r.responsible_department_id === currentUser.profile?.department_id &&
          r.assigned_department_secretary_id === currentUser.profile?.id;
        const canCancel =
          (ownRequest || assignedToDepartment) &&
          !["resolved", "rejected", "cancelled"].includes(r.status);
        return `<tr><td><b>${r.request_code}</b></td><td>${escapeHtml(r.description)}</td><td>${escapeHtml(r.location)}</td><td>${escapeHtml(r.submitter)}</td><td><span class="status ${r.status}">${formatStatus(r.status)}</span></td><td><button class="action" onclick="viewRequest(${r.id})">View</button>${canCancel ? ` <button class="action" onclick="cancelRequest(${r.id})">Cancel</button>` : ""}</td></tr>`;
      })
      .join("")}</tbody></table></div>`;
}
function requestForm() {
  if (
    currentUser.role === "student" &&
    !currentUser.profile?.academic_department_id
  ) {
    confirmStudentDepartment();
    return;
  }
  api("/locations")
    .then((locations) => {
      $("main-content").innerHTML =
        `<div class="section-head"><h2>Submit Maintenance Request</h2></div><form id="request-form" class="inline-form">
  <label>Request type<select name="request_type" required><option value="">Select type</option><option>Electrical</option><option>Plumbing</option><option>Repair and Maintenance</option><option>Cleaning</option><option>Other</option></select></label>
  <label>Campus location<select name="location_id" id="request-location" required><option value="">Select a location</option>${locations.map((item) => `<option value="${item.id}">${escapeHtml(item.building_name ? `${item.building_name} - ${item.name}` : item.name)}</option>`).join("")}<option value="other">Other / unlisted</option></select></label>
  <label class="wide hidden" id="other-location-label">Describe the location<input name="custom_location_description" id="custom-location" maxlength="500" required></label>
  ${currentUser.role === "student" ? '<p class="privacy-reminder wide">Privacy reminder: please do not include your name, student number, or other identifying details in the description or attached photos.</p>' : ""}
  <label class="wide">Description<textarea name="description" rows="4" required></textarea></label>
  <label class="wide">Additional details<textarea name="additional_details" rows="2"></textarea></label>
  <label class="wide">Attach photo (Required)<input type="file" name="photo" accept=".jpg,.jpeg,.png,.webp" required></label>
  <button class="primary">Submit Request</button></form>`;
      const locationSelect = $("request-location");
      $("custom-location").required = false;
      locationSelect.onchange = () => {
        const otherSelected = locationSelect.value === "other";
        $("other-location-label").classList.toggle("hidden", !otherSelected);
        $("custom-location").required = otherSelected;
      };
      $("request-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          const form = new FormData(e.target);
          if (form.get("location_id") === "other") form.delete("location_id");
          if (!e.target.elements.photo.files.length) form.delete("photo");
          await api("/requests", { method: "POST", body: form });
          toast("Request submitted");
          await dashboard();
        } catch (err) {
          showError("Request submission failed", err.message);
        }
      };
    })
    .catch((err) => showError("Unable to load request form", err.message));
}
async function confirmStudentDepartment() {
  try {
    const departments = await api("/departments");
    $("main-content").innerHTML =
      `<div class="detail-card"><h2>Confirm your academic department</h2><p>Select your academic department before submitting your first maintenance request. This is separate from the department responsible for the maintenance location.</p><form id="student-department-form" class="inline-form"><label class="wide">Academic department<select name="department_id" required><option value="">Select department</option>${departments.map((department) => `<option value="${department.id}">${escapeHtml(department.name)}</option>`).join("")}</select></label><button class="primary">Confirm Department</button></form></div>`;
    $("student-department-form").onsubmit = async (event) => {
      event.preventDefault();
      try {
        const departmentId = Number(
          new FormData(event.target).get("department_id"),
        );
        await api("/departments/me/academic", {
          method: "POST",
          body: { department_id: departmentId },
        });
        currentUser = await api("/users/me");
        toast("Academic department confirmed");
        requestForm();
      } catch (err) {
        showError("Unable to confirm department", err.message);
      }
    };
  } catch (err) {
    showError("Unable to load departments", err.message);
  }
}
async function viewRequest(id) {
  const r = await api(`/requests/${id}`);
  const ownRequest =
    r.is_own_request === true || r.submitted_by === currentUser.id;
  const assignedToDepartment =
    currentUser.role === "department_secretary" &&
    r.responsible_department_id === currentUser.profile?.department_id &&
    r.assigned_department_secretary_id === currentUser.profile?.id;
  const canCancel =
    (ownRequest || assignedToDepartment) &&
    !["resolved", "rejected", "cancelled"].includes(r.status);
  const canAssignStaff =
    currentUser.role === "maintenance_secretary" &&
    ["approved", "assigned", "in_progress"].includes(r.status);
  const canUnassignStaff =
    currentUser.role === "maintenance_secretary" &&
    ["assigned", "in_progress"].includes(r.status);
  const assignedStaffMarkup =
    (r.assignments || [])
      .map((a) => {
        const staffNameArgument = escapeHtml(
          JSON.stringify(a.staff_name || ""),
        );
        const removeButton =
          canUnassignStaff && !a.acknowledged
            ? `<button class="action" onclick="unassignStaff(${r.id}, ${a.staff_profile_id}, ${staffNameArgument})">Remove</button>`
            : "";
        return `<span>${escapeHtml(a.staff_name)} (${a.acknowledged ? "acknowledged" : "not acknowledged"}${a.completion_remarks ? " — " + escapeHtml(a.completion_remarks) : ""}) ${removeButton}</span>`;
      })
      .join(" · ") || "None";
  const sections = [];
  if (canCancel)
    sections.push(
      `<div class="section-head"><h3>Request Actions</h3></div><div class="toolbar"><button class="action" onclick="cancelRequest(${r.id})">Cancel Request</button></div>`,
    );
  if (
    currentUser.role === "department_secretary" &&
    r.status === "under_department_review"
  )
    sections.push(
      `<div class="section-head"><h3>Department Review</h3></div><form id="dept-form" class="inline-form"><label>Budget available?<select name="budget_available"><option value="">Not specified</option><option value="true">Yes</option><option value="false">No</option></select></label><label>Materials available?<select name="materials_available"><option value="">Not specified</option><option value="true">Yes</option><option value="false">No</option></select></label><label class="wide">Remarks<textarea name="department_remarks"></textarea></label><button class="primary">Forward to Maintenance</button></form>`,
    );
  if (currentUser.role === "maintenance_secretary") {
    const buttons = [];
    if (
      r.status === "submitted_for_triage" ||
      (r.status === "submitted" && !r.assigned_department_secretary_id)
    ) {
      try {
        const departments = await api("/departments");
        sections.push(
          `<div class="section-head"><h3>Route Request</h3></div><form id="triage-form" class="inline-form"><label class="wide">Responsible department<select name="department_id" required><option value="">Select department</option>${departments.map((department) => `<option value="${department.id}">${escapeHtml(department.name)}</option>`).join("")}</select></label><label class="wide">Routing remarks<textarea name="remarks"></textarea></label><button class="primary">Forward to Department Secretary</button></form>`,
        );
      } catch (err) {
        showError("Unable to load departments", err.message);
      }
    }
    if (r.status === "forwarded")
      buttons.push(
        `<button class="primary" onclick="decision(${r.id},'approve')">Approve</button><button class="action" onclick="decision(${r.id},'reject')">Reject</button>`,
      );
    if (canAssignStaff) {
      try {
        const users = await api("/users");
        const assignedProfileIds = new Set(
          (r.assignments || []).map(
            (assignment) => assignment.staff_profile_id,
          ),
        );
        const availableStaff = users.filter(
          (u) =>
            u.role === "maintenance_staff" &&
            u.staff_profile_id &&
            u.is_active &&
            u.is_verified &&
            !assignedProfileIds.has(u.staff_profile_id),
        );
        const staffOptions = availableStaff
          .map(
            (u) =>
              // `<label class="wide" style="display:flex;align-items:center;gap:8px;"><input type="checkbox" name="staff_profile_ids" value="${u.staff_profile_id}" style="width:auto;padding:0;">${escapeHtml(u.name)} (Profile ID: ${u.staff_profile_id}, User ID: ${u.id})</label>`,
              `<label class="wide" style="display:flex;align-items:center;gap:8px;"><input type="checkbox" name="staff_profile_ids" value="${u.staff_profile_id}" style="width:auto;padding:0;">${escapeHtml(u.name)}</label>`,
          )
          .join("");
        sections.push(
          `<div class="section-head"><h3>Assign Staff</h3></div><form id="assign-staff-form" class="inline-form">${staffOptions || '<p class="wide">No eligible unassigned maintenance staff are available.</p>'}<button class="primary" type="submit"${availableStaff.length ? "" : " disabled"}>Assign selected staff</button></form>`,
        );
      } catch (err) {
        showError("Unable to load maintenance staff", err.message);
      }
    }
    if (r.status === "awaiting_verification")
      buttons.push(
        `<button class="primary" onclick="verifyDone(${r.id},true)">Verify Completion</button><button class="action" onclick="verifyDone(${r.id},false)">Return for Rework</button>`,
      );
    if (buttons.length)
      sections.push(
        `<div class="section-head"><h3>Maintenance Decision</h3></div><div class="toolbar">${buttons.join("")}</div>`,
      );
  }
  if (currentUser.role === "maintenance_staff") {
    const buttons = [];
    const myAssignment = (r.assignments || []).find(
      (assignment) => assignment.staff_profile_id === currentUser.profile?.id,
    );
    if (
      ["assigned", "in_progress"].includes(r.status) &&
      !myAssignment?.acknowledged
    )
      buttons.push(
        `<button class="primary" onclick="staffStatus(${r.id},'in_progress')">Start Work</button>`,
      );
    if (r.status === "in_progress")
      buttons.push(
        `<button class="action" onclick="staffStatus(${r.id},'awaiting_verification')">Submit for Verification</button>`,
      );
    if (buttons.length)
      sections.push(
        `<div class="section-head"><h3>Work Update</h3></div><div class="toolbar">${buttons.join("")}</div>`,
      );
  }
  const actions = sections.join("");
  const attachments = r.attachments || [];
  const attachmentMarkup = attachments.length
    ? attachments
        .map(
          (attachment) =>
            `<article class="attachment-item"><a href="${escapeHtml(attachment.url)}" target="_blank" rel="noopener noreferrer"><img src="${escapeHtml(attachment.url)}" alt="${escapeHtml(attachment.name)}" loading="lazy"></a><div class="attachment-meta"><b><span>${attachment.type === "progress" ? "Progress photo" : "Request photo"}</span></b><small>${attachment.uploaded_at ? new Date(attachment.uploaded_at).toLocaleString() : ""}</small></div></article>`,
        )
        .join("")
    : '<p class="muted">No photos attached yet.</p>';
  const history = [...(r.history || [])].reverse();
  const timelineMarkup = history.length
    ? history
        .map((entry, index) => {
          const routing =
            entry.previous_department || entry.new_department
              ? `<p class="timeline-routing">Routing: ${escapeHtml(entry.previous_department || "Unassigned")} → ${escapeHtml(entry.new_department || "Unassigned")}${entry.previous_secretary || entry.new_secretary ? ` · Secretary: ${escapeHtml(entry.previous_secretary || "Unassigned")} → ${escapeHtml(entry.new_secretary || "Unassigned")}` : ""}</p>`
              : "";
          return `<li class="timeline-item ${index === history.length - 1 ? "active" : "completed"}"><span class="timeline-node" aria-hidden="true"></span><div class="timeline-content"><div class="timeline-heading"><span class="status ${escapeHtml(entry.new_status)}">${formatStatus(entry.new_status)}</span><time>${entry.changed_at ? new Date(entry.changed_at).toLocaleString() : ""}</time></div>${entry.actor ? `<p class="timeline-actor">by ${escapeHtml(entry.actor)}</p>` : ""}${entry.remarks ? `<p class="timeline-remarks">${escapeHtml(entry.remarks)}</p>` : ""}${routing}</div></li>`;
        })
        .join("")
    : '<li class="timeline-empty muted">No status updates recorded.</li>';
  $("main-content").innerHTML =
    `<button class="action" onclick="showPage('Requests')">← Back to Requests</button><div class="detail-card request-detail-grid"><section class="request-info-panel"><h2>${escapeHtml(r.request_code)} <span class="status ${escapeHtml(r.status)}">${formatStatus(r.status)}</span></h2><p><b>Submitted by:</b> <span>${escapeHtml(r.submitter || "Anonymous Student")}</span></p>${r.academic_department ? `<p><b>Academic department:</b> ${escapeHtml(r.academic_department)}</p>` : ""}<p><b>Type:</b> ${escapeHtml(r.request_type)} &nbsp; <b>Location:</b> ${escapeHtml(r.location)}</p>${r.custom_location_description ? `<p><b>Location details:</b> ${escapeHtml(r.custom_location_description)}</p>` : ""}<p><b>Responsible department:</b> ${escapeHtml(r.responsible_department || "Not assigned")}</p><p><b>Department Secretary:</b> ${escapeHtml(r.assigned_department_secretary || "Not assigned")}</p><p><b>Description:</b> ${escapeHtml(r.description)}</p><p><b>Additional details:</b> ${escapeHtml(r.additional_details || "None")}</p><p><b>Budget available:</b> ${r.budget_available == null ? "Not specified" : r.budget_available ? "Yes" : "No"} &nbsp; <b>Materials available:</b> ${r.materials_available == null ? "Not specified" : r.materials_available ? "Yes" : "No"}</p><p><b>Department remarks:</b> ${escapeHtml(r.department_remarks || "None")}</p><p><b>Assigned staff:</b> ${assignedStaffMarkup}</p><p><b>Rejection reason:</b> ${escapeHtml(r.rejection_reason || "None")}</p><form id="progress-upload" class="toolbar"><input type="file" name="photo" accept=".jpg,.jpeg,.png,.webp" required><button class="action">Upload progress photo</button></form></section><aside class="attachment-panel"><h3>Photos &amp; Attachments</h3><div class="attachment-gallery">${attachmentMarkup}</div></aside></div><div class="detail-card"><h3>Progress Timeline</h3><ol class="progress-timeline">${timelineMarkup}</ol></div>${actions ? `<div class="detail-card">${actions}</div>` : ""}`;
  if ($("triage-form"))
    $("triage-form").onsubmit = async (e) => {
      e.preventDefault();
      const form = new FormData(e.target);
      try {
        await api(`/requests/${r.id}/triage`, {
          method: "POST",
          body: {
            department_id: Number(form.get("department_id")),
            remarks: form.get("remarks"),
          },
        });
        toast("Request forwarded to department");
        viewRequest(r.id);
      } catch (err) {
        showError("Unable to forward request", err.message);
      }
    };
  if ($("assign-staff-form"))
    $("assign-staff-form").onsubmit = async (e) => {
      e.preventDefault();
      const staffProfileIds = new FormData(e.target)
        .getAll("staff_profile_ids")
        .map(Number);
      if (!staffProfileIds.length) {
        toast("Select at least one staff member.");
        return;
      }
      await assignStaff(r.id, staffProfileIds);
    };
  $("progress-upload").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api(`/requests/${r.id}/upload`, {
        method: "POST",
        body: new FormData(e.target),
      });
      toast("Photo uploaded");
      viewRequest(r.id);
    } catch (err) {
      showError("Unable to upload photo", err.message);
    }
  };
  if ($("dept-form"))
    $("dept-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const data = {
        budget_available:
          f.get("budget_available") === ""
            ? null
            : f.get("budget_available") === "true",
        materials_available:
          f.get("materials_available") === ""
            ? null
            : f.get("materials_available") === "true",
        department_remarks: f.get("department_remarks"),
      };
      try {
        await api(`/requests/${r.id}/department-review`, {
          method: "POST",
          body: data,
        });
        toast("Request forwarded");
        viewRequest(r.id);
      } catch (err) {
        showError("Unable to submit department review", err.message);
      }
    };
}
async function decision(id, decision) {
  let reason = "";
  if (decision === "reject") {
    reason = prompt("Reason for rejection:") || "";
    if (!reason) return;
  }
  try {
    await api(`/requests/${id}/decision`, {
      method: "POST",
      body: { decision, reason },
    });
    toast("Decision saved");
    viewRequest(id);
  } catch (e) {
    showError("Unable to save decision", e.message);
  }
}
async function cancelRequest(id) {
  if (!confirm("Cancel this request? This cannot be undone.")) return;
  try {
    await api(`/requests/${id}/cancel`, { method: "POST" });
    toast("Request cancelled");
    await showPage("Requests");
  } catch (e) {
    showError("Unable to cancel request", e.message);
  }
}
async function assignStaff(requestId, staffProfileIds) {
  let assignedCount = 0;
  try {
    for (const staffProfileId of staffProfileIds) {
      await api(`/requests/${requestId}/assign`, {
        method: "POST",
        body: { staff_profile_id: staffProfileId },
      });
      assignedCount += 1;
    }
    toast(
      `${assignedCount} staff member${assignedCount === 1 ? "" : "s"} assigned`,
    );
  } catch (e) {
    showError(
      "Unable to assign staff",
      assignedCount
        ? `${assignedCount} staff member${assignedCount === 1 ? "" : "s"} assigned; ${e.message}`
        : e.message || "Failed to assign staff",
    );
  }
  try {
    await viewRequest(requestId);
  } catch (e) {
    showError("Unable to refresh request", e.message);
  }
}
async function unassignStaff(requestId, staffProfileId, staffName) {
  if (!confirm(`Remove ${staffName} from this request?`)) return;
  try {
    await api(`/requests/${requestId}/assign/${staffProfileId}`, {
      method: "DELETE",
    });
    toast("Staff member removed");
    await viewRequest(requestId);
  } catch (e) {
    showError("Unable to remove staff member", e.message);
  }
}
async function staffStatus(id, status) {
  const remarks = prompt("Work remarks (optional):") || "";
  try {
    await api(`/requests/${id}/staff-update`, {
      method: "POST",
      body: { status, remarks },
    });
    toast("Work updated");
    viewRequest(id);
  } catch (e) {
    showError("Unable to update work status", e.message);
  }
}
async function verifyDone(id, approved) {
  const remarks =
    prompt(approved ? "Verification remarks:" : "Reason for returning work:") ||
    "";
  try {
    await api(`/requests/${id}/verify-completion`, {
      method: "POST",
      body: { approved, remarks },
    });
    toast("Verification saved");
    viewRequest(id);
  } catch (e) {
    showError("Unable to save verification", e.message);
  }
}
async function notificationsPage() {
  notificationRows = await api("/notifications");
  notificationFilter = "all";
  renderNotifications();
}

function renderNotifications() {
  const rows =
    notificationFilter === "unread"
      ? notificationRows.filter((notification) => !notification.is_read)
      : notificationRows;
  const readCount = notificationRows.filter(
    (notification) => notification.is_read,
  ).length;
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Notifications</h2><div class="notification-actions"><div class="notification-filters" role="group" aria-label="Filter notifications"><button type="button" class="action ${notificationFilter === "all" ? "selected" : ""}" data-notification-filter="all">All</button><button type="button" class="action ${notificationFilter === "unread" ? "selected" : ""}" data-notification-filter="unread">Unread</button></div><button type="button" class="action" id="clear-read"${readCount ? "" : " disabled"}>Clear read</button><button type="button" class="action" id="read-all"${notificationRows.some((item) => !item.is_read) ? "" : " disabled"}>Mark all as read</button></div></div>${
      rows.length
        ? rows
            .map(
              (notification) =>
                `<article class="detail-card notification-card ${notification.is_read ? "read" : "unread"}" data-notification-id="${notification.id}" tabindex="0" role="button" aria-label="${escapeHtml(notification.title)}${notification.request_id ? ", open related request" : ""}"><div class="notif-title">${escapeHtml(notification.title)}</div><p>${escapeHtml(notification.message)}</p><small class="muted">${notification.created_at ? new Date(notification.created_at).toLocaleString() : ""}</small></article>`,
            )
            .join("")
        : `<div class="empty card">${notificationFilter === "unread" ? "No unread notifications." : "You are all caught up."}</div>`
    }`;
  document.querySelectorAll("[data-notification-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      notificationFilter = button.dataset.notificationFilter;
      renderNotifications();
    });
  });
  document.querySelectorAll(".notification-card").forEach((card) => {
    const activate = () =>
      openNotification(Number(card.dataset.notificationId));
    card.addEventListener("click", activate);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate();
      }
    });
  });
  $("clear-read").addEventListener("click", clearReadNotifications);
  $("read-all").addEventListener("click", markAllNotificationsRead);
}

async function openNotification(id) {
  const notification = notificationRows.find((item) => item.id === id);
  if (!notification) return;
  try {
    if (!notification.is_read) {
      await api(`/notifications/${id}/read`, { method: "POST" });
      notification.is_read = true;
      await updateUnreadCount();
    }
    if (notification.request_id) {
      await showPage("Requests");
      await viewRequest(notification.request_id);
    } else {
      renderNotifications();
    }
  } catch (error) {
    showError("Unable to open notification", error.message);
  }
}

async function markAllNotificationsRead() {
  try {
    await api("/notifications/read-all", { method: "POST" });
    notificationRows = notificationRows.map((item) => ({
      ...item,
      is_read: true,
    }));
    renderNotifications();
    await updateUnreadCount();
  } catch (error) {
    showError("Unable to update notifications", error.message);
  }
}

async function clearReadNotifications() {
  const localRead = notificationRows.filter((item) => item.is_read);
  if (!localRead.length) return;
  const previousRows = notificationRows.slice();
  notificationRows = notificationRows.filter((item) => !item.is_read);
  renderNotifications();
  try {
    const result = await api("/notifications/read", { method: "DELETE" });
    notificationRows = await api("/notifications");
    renderNotifications();
    $("undo-message").textContent =
      `Cleared ${result.cleared_count} read notifications.`;
    $("undo-banner").classList.remove("hidden");
    window.clearTimeout(undoBannerTimeout);
    undoBannerTimeout = window.setTimeout(
      () => $("undo-banner").classList.add("hidden"),
      5000,
    );
    await updateUnreadCount();
  } catch (error) {
    notificationRows = previousRows;
    renderNotifications();
    showError("Unable to clear notifications", error.message);
  }
}

async function undoClearNotifications() {
  try {
    await api("/notifications/restore", { method: "POST" });
    window.clearTimeout(undoBannerTimeout);
    $("undo-banner").classList.add("hidden");
    notificationRows = await api("/notifications");
    renderNotifications();
    await updateUnreadCount();
  } catch (error) {
    showError("Unable to restore notifications", error.message);
  }
}

async function updateUnreadCount({ quiet = false } = {}) {
  if (!token || !$("notification-badge")) return;
  try {
    const result = await api("/notifications/unread-count");
    const badge = $("notification-badge");
    const count = Number(result.unread_count) || 0;
    badge.textContent = String(count);
    badge.classList.toggle("hidden", count === 0);
    badge.setAttribute("aria-label", `${count} unread notifications`);
  } catch (error) {
    if (quiet) {
      console.warn("Unable to refresh notification count:", error);
    } else {
      showError("Unable to refresh notifications", error.message);
    }
  }
}

async function pollNotifications() {
  if (!token) return;
  await updateUnreadCount({ quiet: true });
  if (currentPage !== "Notifications") return;
  try {
    const refreshedRows = await api("/notifications");
    if (JSON.stringify(refreshedRows) !== JSON.stringify(notificationRows)) {
      notificationRows = refreshedRows;
      renderNotifications();
    }
  } catch (error) {
    console.warn("Unable to refresh notification list:", error);
  }
}
$("undo-clear").addEventListener("click", undoClearNotifications);

function profilePage() {
  const profile = currentUser.profile || {};
  const memberSince = currentUser.created_at
    ? new Date(currentUser.created_at).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      })
    : "Not available";

  const profileEntries = Object.entries(profile).filter(
    ([key]) => key !== "id" && key !== "office_name",
  );
  const officeName = Object.entries(profile).find(
    ([key]) => key === "office_name",
  );
  const profileDetails = [
    ["Account Status", currentUser.is_verified ? "Verified" : "Not Verified"],
    ["Role", roleLabels[currentUser.role] || currentUser.role],
    ["Member Since", memberSince],
    ...profileEntries,
    ...(officeName ? [officeName] : []),
  ]
    .map(
      ([key, value]) => `
      <div class="profile-detail-row">
        <span>${escapeHtml(key === "department_name" ? "Department" : key.replaceAll("_", " "))}</span>
        ${
          key === "Account Status"
            ? `<strong class="verified-status ${currentUser.is_verified ? "verified" : "unverified"}">${currentUser.is_verified ? "Verified &#10003;" : "Not Verified"}</strong>`
            : `<strong>${escapeHtml(value ?? "Not provided")}</strong>`
        }
      </div>
    `,
    )
    .join("");

  $("main-content").innerHTML = `
    <div class="profile-layout">

      <div class="profile-identity">
        <div class="profile-avatar-wrapper">
          <div id="profile-avatar" class="profile-large-avatar" role="button" tabindex="0" aria-label="Edit profile photo"></div>
          <button id="profile-avatar-edit" class="profile-avatar-edit" type="button" aria-label="Edit profile photo">Edit Photo</button>
          <input id="profile-avatar-input" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" hidden>
        </div>
        <h2>${escapeHtml(currentUser.name)}</h2>
        <p>${escapeHtml(currentUser.email)}</p>
        <span class="profile-role-badge">
          ${escapeHtml(roleLabels[currentUser.role] || currentUser.role)}
        </span>
        ${
          currentUser.avatar_url
            ? '<button id="remove-avatar" class="link-button profile-remove-avatar" type="button">Remove Photo</button>'
            : ""
        }
      </div>

      <div class="profile-information">

        <h3 class="profile-section-title">Profile Details</h3>

        <div class="profile-info-card profile-details-card">
          ${profileDetails || '<p class="muted">No additional profile information available.</p>'}
        </div>

        <h3 class="profile-section-title">Account Settings</h3>

        <div class="profile-info-card profile-settings">
          <button class="profile-setting-row" type="button" data-profile-setting="password">
            <span><strong aria-hidden="true">♙</strong> Change Password</span><span aria-hidden="true">›</span>
          </button>
          <button class="profile-setting-row" type="button" data-profile-setting="notifications">
            <span><strong aria-hidden="true">♧</strong> Notification Preferences</span><span aria-hidden="true">›</span>
          </button>
          <button class="profile-setting-row profile-setting-danger" type="button" data-profile-setting="delete">
            <span><strong aria-hidden="true">!</strong> Delete Account</span><span aria-hidden="true">›</span>
          </button>
        </div>

      </div>
    </div>
  `;

  renderAvatar($("avatar"), currentUser);
  const profileAvatar = $("profile-avatar");
  renderAvatar(profileAvatar, currentUser);
  profileAvatar.setAttribute(
    "aria-label",
    currentUser.avatar_url
      ? "Change profile photo"
      : "Upload a profile photo",
  );
  const openPhotoPicker = () => $("profile-avatar-input").click();
  profileAvatar.addEventListener("click", openPhotoPicker);
  profileAvatar.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openPhotoPicker();
    }
  });
  $("profile-avatar-edit").addEventListener("click", openPhotoPicker);
  $("profile-avatar-input").addEventListener("change", uploadProfileAvatar);
  $("remove-avatar")?.addEventListener("click", removeProfileAvatar);
  document.querySelectorAll("[data-profile-setting]").forEach((row) => {
    row.addEventListener("click", () => {
      if (row.dataset.profileSetting === "password") openPasswordSettings();
      if (row.dataset.profileSetting === "notifications")
        openNotificationSettings();
      if (row.dataset.profileSetting === "delete") openDeleteAccountSettings();
    });
  });
}

async function uploadProfileAvatar(event) {
  const input = event.currentTarget;
  const photo = input.files?.[0];
  if (!photo) return;
  try {
    const body = new FormData();
    body.append("photo", photo);
    await api("/users/me/avatar", { method: "POST", body });
    currentUser = await api("/users/me");
    renderAvatar($("avatar"), currentUser);
    if (currentPage === "Profile") profilePage();
    toast("Profile photo updated");
  } catch (error) {
    showError("Unable to update profile photo", error.message);
  } finally {
    input.value = "";
  }
}

async function removeProfileAvatar() {
  try {
    await api("/users/me/avatar", { method: "DELETE" });
    currentUser = await api("/users/me");
    renderAvatar($("avatar"), currentUser);
    profilePage();
    toast("Profile photo removed");
  } catch (error) {
    showError("Unable to remove profile photo", error.message);
  }
}

function openProfileModal(title, content, submitLabel, onSubmit) {
  document.querySelector("#profile-modal")?.remove();
  const previousFocus = document.activeElement;
  const backdrop = document.createElement("div");
  backdrop.id = "profile-modal";
  backdrop.className = "profile-modal-backdrop";
  backdrop.innerHTML = `
    <section class="profile-modal" role="dialog" aria-modal="true" aria-labelledby="profile-modal-title">
      <div class="profile-modal-heading">
        <h2 id="profile-modal-title">${escapeHtml(title)}</h2>
        <button class="secretary-modal-close" type="button" aria-label="Close dialog">&times;</button>
      </div>
      <form class="profile-modal-form">
        ${content}
        <div class="profile-modal-actions">
          <button class="action profile-modal-cancel" type="button">Cancel</button>
          <button class="primary profile-modal-submit" type="submit">${escapeHtml(submitLabel)}</button>
        </div>
      </form>
    </section>
  `;
  document.body.appendChild(backdrop);
  const dialog = backdrop.querySelector('[role="dialog"]');
  const form = backdrop.querySelector("form");
  const close = () => {
    document.removeEventListener("keydown", handleKeydown);
    backdrop.remove();
    if (previousFocus?.isConnected) previousFocus.focus();
  };
  const handleKeydown = (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const controls = [...dialog.querySelectorAll(
      "button:not([disabled]), input:not([disabled])",
    )];
    const first = controls[0];
    const last = controls[controls.length - 1];
    if (!dialog.contains(document.activeElement)) {
      event.preventDefault();
      first.focus();
    } else if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  backdrop.querySelector(".secretary-modal-close").addEventListener("click", close);
  backdrop.querySelector(".profile-modal-cancel").addEventListener("click", close);
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) close();
  });
  document.addEventListener("keydown", handleKeydown);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = form.querySelector(".profile-modal-submit");
    submitButton.disabled = true;
    try {
      await onSubmit(new FormData(form), close);
    } finally {
      if (submitButton.isConnected) submitButton.disabled = false;
    }
  });
  (dialog.querySelector("input") || dialog.querySelector("button")).focus();
}

function openPasswordSettings() {
  const hasPassword = Boolean(currentUser.has_password);
  const currentPasswordField = hasPassword
    ? '<label>Current Password<input name="current_password" type="password" autocomplete="current-password" required></label>'
    : "";
  openProfileModal(
    hasPassword ? "Change Password" : "Set Password",
    `${currentPasswordField}
      <label>New Password<input name="new_password" type="password" minlength="8" autocomplete="new-password" required></label>
      <label>Confirm New Password<input name="confirm_password" type="password" minlength="8" autocomplete="new-password" required></label>`,
    hasPassword ? "Update Password" : "Set Password",
    async (form, close) => {
      const currentPassword = form.get("current_password");
      const newPassword = form.get("new_password");
      if (newPassword.length < 8) {
        showError("Unable to change password", "New password must be at least 8 characters.");
        return;
      }
      if (newPassword !== form.get("confirm_password")) {
        showError("Unable to change password", "The new passwords do not match.");
        return;
      }
      if (currentPassword && currentPassword === newPassword) {
        showError("Unable to change password", "New password must differ from the current password.");
        return;
      }
      try {
        await api("/users/me/password", {
          method: "POST",
          body: {
            current_password: currentPassword || null,
            new_password: newPassword,
          },
        });
        currentUser = await api("/users/me");
        close();
        toast("Password updated successfully");
      } catch (error) {
        showError("Unable to change password", error.message);
      }
    },
  );
}

function openNotificationSettings() {
  openProfileModal(
    "Notification Preferences",
    `<label class="profile-toggle-row">
      <input name="email_notifications" type="checkbox" ${currentUser.email_notifications ? "checked" : ""}>
      <span>Email notifications</span>
    </label>
    <p class="muted">Choose whether you want to receive maintenance updates by email.</p>`,
    "Save Preferences",
    async (form, close) => {
      try {
        const result = await api("/users/me/preferences", {
          method: "PATCH",
          body: { email_notifications: form.get("email_notifications") === "on" },
        });
        currentUser.email_notifications = result.email_notifications;
        close();
        toast("Notification preferences saved");
      } catch (error) {
        showError("Unable to save preferences", error.message);
      }
    },
  );
}

function openDeleteAccountSettings() {
  const passwordField = currentUser.has_password
    ? '<label>Password<input name="password" type="password" autocomplete="current-password" required></label>'
    : "";
  openProfileModal(
    "Delete Account",
    `<p class="profile-delete-warning">This will deactivate your account. Existing maintenance requests and audit history will be preserved.</p>
      <label>Type DELETE to confirm<input name="confirmation" autocomplete="off" required></label>
      ${passwordField}`,
    "Delete Account",
    async (form, close) => {
      if (form.get("confirmation") !== "DELETE") {
        showError("Unable to close account", 'Type "DELETE" exactly to confirm.');
        return;
      }
      try {
        await api("/users/me/delete", {
          method: "POST",
          body: {
            confirmation: form.get("confirmation"),
            password: form.get("password") || null,
          },
        });
        localStorage.removeItem("evsu_token");
        token = null;
        location.reload();
      } catch (error) {
        showError("Unable to close account", error.message);
      }
    },
  );
}
async function usersPage() {
  const rows = await api("/users");
  const groupedRoles = [
    "maintenance_secretary",
    "department_secretary",
    "maintenance_staff",
  ];
  const userGroups = groupedRoles
    .map((role) => {
      const users = rows.filter((user) => user.role === role);
      if (!users.length) return "";
      return `<section class="user-role-group"><h3>${escapeHtml(roleLabels[role])}</h3><div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Verified</th><th>Active</th></tr></thead><tbody>${users.map((user, index) => `<tr><td>${index + 1}. ${escapeHtml(user.name)}</td><td>${escapeHtml(user.email)}</td><td>${user.is_verified ? "Verified" : "Unverified"}</td><td>${user.is_active ? "Active" : "Inactive"}</td></tr>`).join("")}</tbody></table></div></section>`;
    })
    .join("");
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Account Management</h2></div><form id="user-form" class="inline-form"><label>First name<input name="first_name" required></label><label>Last name<input name="last_name" required></label><label>Email<input name="email" type="email" required></label><label>Temporary password<input name="password" type="password" minlength="8" required></label><label>Role<select name="role"><option value="department_secretary">Department Secretary</option><option value="maintenance_staff">Maintenance Staff</option></select></label><label>Specialization (staff only)<input name="department_name" placeholder="e.g. Electrical"></label><label>Contact number<input name="contact_number"></label><button class="primary">Create Account</button></form><div class="section-head"><h2>Users</h2></div>${userGroups || '<div class="empty card">No managed accounts found.</div>'}`;
  const departmentField =
    $("user-form").elements.department_name.closest("label");
  const updateDepartmentField = () => {
    departmentField.classList.toggle(
      "hidden",
      $("user-form").elements.role.value !== "maintenance_staff",
    );
  };
  $("user-form").elements.role.onchange = updateDepartmentField;
  updateDepartmentField();
  $("user-form").onsubmit = async (e) => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    try {
      await api("/users/staff", {
        method: "POST",
        body: {
          ...d,
          department_name: null,
          specialization:
            d.role === "maintenance_staff" ? d.department_name : null,
        },
      });
      toast("Account created");
      usersPage();
    } catch (err) {
      showError("Unable to create account", err.message);
    }
  };
}
async function departmentAssignmentPage() {
  $("page-title").textContent = "Department Assignment";
  $("page-subtitle").textContent = "Confirm your department for approval.";
  const profile = currentUser.profile || {};
  const status = profile.assignment_status || "unassigned";
  if (status === "pending") {
    $("main-content").innerHTML =
      '<div class="detail-card"><h2>Assignment Pending Approval</h2><p>Your department selection has been sent to the Maintenance Secretary. Department requests will become available after approval.</p></div>';
    return;
  }
  const departments = await api("/departments");
  $("main-content").innerHTML =
    `<div class="detail-card"><h2>Confirm your assigned department</h2><p>Select the department you serve. Your request will be pending until approved by the Maintenance Secretary.</p><form id="secretary-department-form" class="inline-form"><label class="wide">Department<select name="department_id" required><option value="">Select department</option>${departments.map((department) => `<option value="${department.id}">${escapeHtml(department.name)}</option>`).join("")}</select></label><button class="primary">Submit for Approval</button></form></div>`;
  $("secretary-department-form").onsubmit = async (event) => {
    event.preventDefault();
    try {
      await api("/department-secretaries/assignment", {
        method: "POST",
        body: {
          department_id: Number(
            new FormData(event.target).get("department_id"),
          ),
        },
      });
      currentUser = await api("/users/me");
      toast("Assignment submitted for approval");
      await departmentAssignmentPage();
    } catch (err) {
      showError("Unable to submit department assignment", err.message);
    }
  };
}
async function departmentsPage() {
  const departments = await api("/departments?include_inactive=true");
  $("main-content").innerHTML =
    `<div class="detail-card"><h2>Manage Departments</h2><form id="department-form" class="inline-form"><label>Department name<input name="name" maxlength="150" required></label><label>Description<input name="description"></label><button class="primary">Add Department</button></form></div><div class="table-wrap"><table><thead><tr><th>Department</th><th>Description</th><th>Assigned secretary</th><th>Created</th><th>Status</th><th>Action</th></tr></thead><tbody>${departments.map((department) => `<tr><td>${escapeHtml(department.name)}</td><td>${escapeHtml(department.description || "")}</td><td>${escapeHtml((department.assigned_secretaries || []).join(", ") || "Unassigned")}</td><td>${department.created_at ? new Date(department.created_at).toLocaleDateString() : "—"}</td><td>${department.is_active ? "Active" : "Inactive"}</td><td><button class="action" onclick="editDepartment(${department.id})">Edit</button> <button class="action" onclick="toggleDepartment(${department.id},${!department.is_active})">${department.is_active ? "Deactivate" : "Activate"}</button></td></tr>`).join("")}</tbody></table></div>`;
  $("department-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target));
    try {
      await api("/departments", { method: "POST", body: form });
      toast("Department created");
      departmentsPage();
    } catch (err) {
      showError("Unable to create department", err.message);
    }
    async function editDepartment(id) {
      const departments = await api("/departments?include_inactive=true");
      const department = departments.find((item) => item.id === id);
      if (!department) return;
      const name = prompt("Department name:", department.name);
      if (name === null) return;
      const description = prompt(
        "Department description:",
        department.description || "",
      );
      if (description === null) return;
      try {
        await api(`/departments/${id}`, {
          method: "PATCH",
          body: { name, description },
        });
        departmentsPage();
      } catch (err) {
        showError("Unable to update department", err.message);
      }
    }
  };
}
async function toggleDepartment(id, active) {
  if (!confirm(`${active ? "Activate" : "Deactivate"} this department?`))
    return;
  try {
    await api(`/departments/${id}`, {
      method: "PATCH",
      body: { is_active: active },
    });
    departmentsPage();
  } catch (err) {
    showError("Unable to update department", err.message);
  }
}
async function locationsPage() {
  const [locations, departments] = await Promise.all([
    api("/locations?include_inactive=true"),
    api("/departments?include_inactive=true"),
  ]);
  $("main-content").innerHTML =
    `<div class="detail-card"><h2>Manage Campus Locations</h2><form id="location-form" class="inline-form"><label>Location name<input name="name" maxlength="180" required></label><label>Building name<input name="building_name" maxlength="180"></label><label>Responsible department<select name="department_id"><option value="">Unmapped / triage</option>${departments.map((department) => `<option value="${department.id}">${escapeHtml(department.name)}</option>`).join("")}</select></label><label>Description<input name="description"></label><button class="primary">Add Location</button></form></div><div class="table-wrap"><table><thead><tr><th>Location</th><th>Building</th><th>Responsible department</th><th>Created</th><th>Status</th><th>Action</th></tr></thead><tbody>${locations.map((location) => `<tr><td>${escapeHtml(location.name)}</td><td>${escapeHtml(location.building_name || "")}</td><td>${escapeHtml(location.department_name || "Unmapped")}</td><td>${location.created_at ? new Date(location.created_at).toLocaleDateString() : "—"}</td><td>${location.is_active ? "Active" : "Inactive"}</td><td><button class="action" onclick="editLocation(${location.id})">Edit</button> <button class="action" onclick="toggleLocation(${location.id},${!location.is_active})">${location.is_active ? "Deactivate" : "Activate"}</button></td></tr>`).join("")}</tbody></table></div>`;
  $("location-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    const departmentId = form.get("department_id");
    const body = Object.fromEntries(form);
    body.department_id = departmentId ? Number(departmentId) : null;
    try {
      await api("/locations", { method: "POST", body });
      toast("Location created");
      locationsPage();
    } catch (err) {
      showError("Unable to create location", err.message);
    }
    async function editLocation(id) {
      const [locations, departments] = await Promise.all([
        api("/locations?include_inactive=true"),
        api("/departments?include_inactive=true"),
      ]);
      const location = locations.find((item) => item.id === id);
      if (!location) return;
      const name = prompt("Location name:", location.name);
      if (name === null) return;
      const building = prompt("Building name:", location.building_name || "");
      if (building === null) return;
      const departmentId = prompt(
        `Responsible department ID (blank for unmapped):\n${departments.map((item) => `${item.id}: ${item.name}`).join("\n")}`,
        location.department_id || "",
      );
      if (departmentId === null) return;
      const description = prompt(
        "Location description:",
        location.description || "",
      );
      if (description === null) return;
      try {
        await api(`/locations/${id}`, {
          method: "PATCH",
          body: {
            name,
            building_name: building || null,
            department_id: departmentId ? Number(departmentId) : null,
            description: description || null,
          },
        });
        locationsPage();
      } catch (err) {
        showError("Unable to update location", err.message);
      }
    }
  };
}
async function toggleLocation(id, active) {
  if (!confirm(`${active ? "Activate" : "Deactivate"} this location?`)) return;
  try {
    await api(`/locations/${id}`, {
      method: "PATCH",
      body: { is_active: active },
    });
    locationsPage();
  } catch (err) {
    showError("Unable to update location", err.message);
  }
}
async function departmentSecretariesPage() {
  departmentSecretaryRows = await api("/department-secretaries");
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Department Secretaries</h2></div><div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Department</th><th>Verified</th><th>Account</th><th>Assignment</th><th>Pending requests</th><th>Assigned date</th><th>Actions</th></tr></thead><tbody>${departmentSecretaryRows.map((secretary) => `<tr><td>${escapeHtml(secretary.name)}</td><td>${escapeHtml(secretary.email)}</td><td>${escapeHtml(secretary.department || "Not assigned")}</td><td>${secretary.is_verified ? "Verified" : "Unverified"}</td><td>${secretary.is_active ? "Active" : "Inactive"}</td><td>${escapeHtml(formatStatus(secretary.assignment_status))}</td><td>${secretary.pending_requests}</td><td>${secretary.assigned_at ? new Date(secretary.assigned_at).toLocaleDateString() : "?"}</td><td><button class="action" onclick="secretaryDetails(${secretary.profile_id})">View</button></td></tr>`).join("")}</tbody></table></div>`;
}
async function secretaryDetails(profileId) {
  const secretary = departmentSecretaryRows.find(
    (item) => item.profile_id === profileId,
  );
  if (!secretary) return;
  closeSecretaryDetails();
  const pendingActions =
    secretary.assignment_status === "pending"
      ? `<button class="primary" onclick="decideSecretary(${secretary.profile_id},true)">Approve assignment</button><button class="action" onclick="decideSecretary(${secretary.profile_id},false)">Reject</button>`
      : "";
  document.body.insertAdjacentHTML(
    "beforeend",
    `<div class="secretary-modal-backdrop" id="secretary-modal" onclick="if(event.target===this)closeSecretaryDetails()"><section class="secretary-modal" role="dialog" aria-modal="true" aria-labelledby="secretary-modal-title"><div class="secretary-modal-heading"><div><p class="eyebrow">Department Secretary</p><h2 id="secretary-modal-title">${escapeHtml(secretary.name)}</h2></div><button class="secretary-modal-close" aria-label="Close" onclick="closeSecretaryDetails()">&times;</button></div><div class="secretary-modal-details"><p><b>Email</b><span>${escapeHtml(secretary.email)}</span></p><p><b>Contact</b><span>${escapeHtml(secretary.contact || "Not provided")}</span></p><p><b>Department</b><span>${escapeHtml(secretary.department || "Not assigned")}</span></p><p><b>Email verification</b><span>${secretary.is_verified ? "Verified" : "Unverified"}</span></p><p><b>Account status</b><span>${secretary.is_active ? "Active" : "Inactive"}</span></p><p><b>Assignment</b><span>${escapeHtml(formatStatus(secretary.assignment_status))}</span></p><p><b>Assigned date</b><span>${secretary.assigned_at ? new Date(secretary.assigned_at).toLocaleString() : "Not assigned"}</span></p><p><b>Pending requests</b><span>${secretary.pending_requests}</span></p></div><div class="secretary-modal-actions"><button class="action" onclick="viewSecretaryRequests(${secretary.profile_id})">Requests</button>${pendingActions}<button class="action" onclick="changeSecretaryDepartment(${secretary.profile_id})">Change department</button><button class="action" onclick="toggleSecretary(${secretary.user_id},${!secretary.is_active})">${secretary.is_active ? "Deactivate" : "Activate"}</button></div></section></div>`,
  );
  document.addEventListener("keydown", secretaryModalEscape);
}
function secretaryModalEscape(event) {
  if (event.key === "Escape") closeSecretaryDetails();
}
function closeSecretaryDetails() {
  $("secretary-modal")?.remove();
  document.removeEventListener("keydown", secretaryModalEscape);
}
async function decideSecretary(profileId, approved) {
  closeSecretaryDetails();
  const action = approved ? "approve" : "reject";
  if (!confirm(`${action} this department assignment?`)) return;
  const reason = approved ? "" : prompt("Reason for rejection:") || "";
  try {
    await api(`/department-secretaries/${profileId}/decision`, {
      method: "POST",
      body: { approved, reason },
    });
    toast(`Assignment ${approved ? "approved" : "rejected"}`);
    departmentSecretariesPage();
  } catch (err) {
    showError("Unable to update secretary assignment", err.message);
  }
}
async function changeSecretaryDepartment(profileId) {
  closeSecretaryDetails();
  const departments = await api("/departments");
  const value = prompt(
    `Enter department ID:\n${departments.map((item) => `${item.id}: ${item.name}`).join("\n")}`,
  );
  if (!value) return;
  if (!confirm("Change this secretary's approved department assignment?"))
    return;
  try {
    await api(`/department-secretaries/${profileId}/department`, {
      method: "PATCH",
      body: { department_id: Number(value) },
    });
    departmentSecretariesPage();
  } catch (err) {
    showError("Unable to change secretary department", err.message);
  }
}
async function toggleSecretary(userId, active) {
  closeSecretaryDetails();
  if (!confirm(`${active ? "Activate" : "Deactivate"} this account?`)) return;
  try {
    await api(`/users/${userId}/active?active=${active}`, { method: "PATCH" });
    departmentSecretariesPage();
  } catch (err) {
    showError("Unable to update account status", err.message);
  }
}
async function viewSecretaryRequests(profileId) {
  closeSecretaryDetails();
  const rows = await api("/requests");
  const assigned = rows.filter(
    (request) => request.assigned_department_secretary_id === profileId,
  );
  $("main-content").innerHTML =
    `<button class="action" onclick="departmentSecretariesPage()">← Back to Department Secretaries</button><div class="section-head"><h2>Requests Assigned to Secretary</h2></div><div id="request-table"></div>`;
  renderRequestTable(assigned);
}
async function triageQueuePage() {
  const requests = await api("/requests");
  const triageRequests = requests.filter(
    (request) =>
      request.status === "submitted_for_triage" ||
      (request.status === "submitted" &&
        !request.assigned_department_secretary_id),
  );
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Requests Requiring Triage</h2></div><div id="request-table"></div>`;
  renderRequestTable(triageRequests);
}
async function reportsPage() {
  const s = await api("/reports/summary");
  const now = new Date();
  $("main-content").innerHTML =
    `<div class="cards"><div class="card"><small>Total requests</small><strong>${s.total_requests}</strong></div>${Object.entries(
      s.by_status,
    )
      .map(
        ([k, v]) =>
          `<div class="card"><small>${k.replaceAll("_", " ")}</small><strong>${v}</strong></div>`,
      )
      .join(
        "",
      )}</div><div class="detail-card"><h2>Monthly Accomplishment Report</h2><div class="toolbar report-controls"><select id="report-month">${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}" ${i + 1 === now.getMonth() + 1 ? "selected" : ""}>${new Date(2000, i, 1).toLocaleString("en", { month: "long" })}</option>`).join("")}</select><input id="report-year" type="number" value="${now.getFullYear()}"><div class="report-actions"><button class="primary" onclick="downloadReport('pdf')">Download PDF</button></div></div></div>`;
}
async function downloadReport() {
  try {
    const month = $("report-month").value,
      year = $("report-year").value;
    const response = await fetch(
      `/reports/monthly.pdf?month=${month}&year=${year}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(readableError(data.detail));
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `evsu_report_${year}_${month}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    showError("Unable to download report", readableError(e.message));
  }
}
function escapeHtml(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}
const params = new URLSearchParams(location.search);
if (params.has("google_token")) {
  token = params.get("google_token");
  localStorage.setItem("evsu_token", token);
  history.replaceState({}, document.title, "/");
}
if (token) loadApp();
