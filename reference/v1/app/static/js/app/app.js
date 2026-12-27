import { api, configure, readableError } from "../shared/api-client.js";
import { createCampusManagement } from "./campus-management.js";

let token = localStorage.getItem("evsu_token");
let currentUser = null;
let currentRequests = [];
let departmentSecretaryRows = [];
let managedUsers = [];
let accountTab = "all";
let monthlyReportRequests = [];
let monthlyReportPeriod = null;
let monthlyReportSearch = "";
let monthlyReportPage = 1;
let monthlyReportLoadId = 0;
let monthlyReportDownloadPending = false;
let currentPage = "";
let notificationRows = [];
let notificationFilter = "all";
let undoBannerTimeout = null;
let previousErrorFocus = null;
let lucideLoadPromise = null;
let timelineColumnObserver = null;
let timelineColumnResizeHandler = null;
const $ = (id) => document.getElementById(id);
configure(() => token);
const campusManager = createCampusManagement({ api, escapeHtml, toast, showError });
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
function ensureLucide() {
  if (typeof window.lucide?.createIcons === "function")
    return Promise.resolve();
  if (!lucideLoadPromise) {
    lucideLoadPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/vendor/lucide.min.js";
      script.onload = () => {
        if (typeof window.lucide?.createIcons !== "function") {
          reject(new Error("Lucide loaded without its icon renderer."));
          return;
        }
        resolve();
      };
      script.onerror = () => reject(new Error("Unable to load Lucide icons."));
      document.head.append(script);
    });
  }
  return lucideLoadPromise;
}
function clearTimelineColumnSizing() {
  timelineColumnObserver?.disconnect();
  timelineColumnObserver = null;
  if (timelineColumnResizeHandler) {
    window.removeEventListener("resize", timelineColumnResizeHandler);
    timelineColumnResizeHandler = null;
  }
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
$("logout-button").addEventListener("click", () => {
  localStorage.removeItem("evsu_token");
  token = null;
  location.replace("/");
});
async function loadApp() {
  try {
    currentUser = await api("/users/me");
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
      const requestedSlug = location.pathname.split("/").filter(Boolean).at(-1);
      const legacyCampusTab = requestedSlug === "departments" ? "departments" : requestedSlug === "locations" ? "locations" : null;
      const requestedPage = ["campus-management", "departments", "locations"].includes(requestedSlug) ? "Campus Management" : requestedSlug === "department-secretaries" ? "Accounts" : [...document.querySelectorAll(".nav-btn")]
        .find((button) => button.dataset.page.toLowerCase().replaceAll(" ", "-") === requestedSlug)
        ?.dataset.page || "Dashboard";
      if (legacyCampusTab) history.replaceState({}, document.title, `/app/campus-management?tab=${legacyCampusTab}`);
      if (requestedSlug === "department-secretaries") history.replaceState({}, document.title, "/app/accounts?tab=department-secretaries");
      await showPage(requestedPage);
    }
  } catch (e) {
    localStorage.removeItem("evsu_token");
    token = null;
    location.replace("/");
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
    b.onclick = () => location.assign(`/app/${name.toLowerCase().replaceAll(" ", "-")}`);
    nav.appendChild(b);
  });
  if (currentUser.role === "department_secretary") {
    const b = document.createElement("button");
    b.className = "nav-btn";
    b.dataset.page = "Department Assignment";
    b.textContent = "Department Assignment";
    b.onclick = () => location.assign("/app/department-assignment");
    nav.appendChild(b);
  }
  if (currentUser.role === "maintenance_secretary") {
    [
      "Accounts",
      "Campus Management",
      "Triage Queue",
      "Reports",
    ].forEach((name) => {
      const b = document.createElement("button");
      b.className = "nav-btn";
      b.dataset.page = name;
      b.textContent = name;
      b.onclick = () => location.assign(`/app/${name.toLowerCase().replaceAll(" ", "-")}`);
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
  const legacyCampusTab = name === "Departments" ? "departments" : name === "Locations" ? "locations" : null;
  if (legacyCampusTab) {
    history.replaceState({}, document.title, `/app/campus-management?tab=${legacyCampusTab}`);
    name = "Campus Management";
  }
  clearTimelineColumnSizing();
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
  if (name === "Accounts" || name === "Users") {
    await usersPage();
    return;
  }
  if (name === "Department Secretaries") {
    history.replaceState({}, document.title, "/app/accounts?tab=department-secretaries");
    await usersPage("department_secretaries");
    return;
  }
  if (name === "Campus Management") {
    await campusManagementPage();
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
      r.is_own_request === true;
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
    currentUser.profile?.is_department_confirmed !== true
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
  clearTimelineColumnSizing();
  const r = await api(`/requests/${id}`);
  const ownRequest =
    r.is_own_request === true;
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
  const isMaintenanceSecretary = currentUser.role === "maintenance_secretary";
  const formatDateTime = (value) =>
    value ? new Date(value).toLocaleString() : "—";
  const summaryAvailability = (value) =>
    value == null
      ? '<span class="secretary-availability is-unspecified">Not specified</span>'
      : value
        ? '<span class="secretary-availability is-yes"><i data-lucide="check-circle-2" aria-hidden="true"></i>Yes</span>'
        : '<span class="secretary-availability is-no"><i data-lucide="x-circle" aria-hidden="true"></i>No</span>';
  const secretaryAttachmentMarkup = attachments.length
    ? attachments
        .map(
          (attachment) =>
            `<article class="secretary-attachment-item"><a class="secretary-attachment-preview" href="${escapeHtml(attachment.url)}" target="_blank" rel="noopener noreferrer"><img src="${escapeHtml(attachment.url)}" alt="${escapeHtml(attachment.name)}" loading="lazy"></a><div class="secretary-attachment-meta"><b>${escapeHtml(attachment.name)}</b><small>${escapeHtml(formatDateTime(attachment.uploaded_at))}</small></div><div class="secretary-attachment-actions"><a href="${escapeHtml(attachment.url)}" target="_blank" rel="noopener noreferrer" aria-label="Open ${escapeHtml(attachment.name)}"><i data-lucide="external-link" aria-hidden="true"></i></a><a href="${escapeHtml(attachment.url)}" download="${escapeHtml(attachment.name)}" aria-label="Download ${escapeHtml(attachment.name)}"><i data-lucide="download" aria-hidden="true"></i></a></div></article>`,
        )
        .join("")
    : '<p class="muted secretary-empty">No attachments have been uploaded.</p>';
  const latestHistory = history.at(-1);
  const resolvedHistory = history.find((entry) => entry.new_status === "resolved");
  const completionRemarks = (r.assignments || [])
    .map((assignment) => assignment.completion_remarks)
    .filter(Boolean)
    .join(" · ");
  const statusDetail =
    r.status === "resolved"
      ? resolvedHistory?.remarks || completionRemarks || "No resolution details recorded."
      : r.status === "rejected"
        ? r.rejection_reason || latestHistory?.remarks || "No rejection reason recorded."
        : latestHistory?.remarks || "No additional status notes.";
  const statusDate =
    r.status === "resolved"
      ? resolvedHistory?.changed_at || latestHistory?.changed_at
      : latestHistory?.changed_at;
  const statusDetailLabel =
    r.status === "resolved"
      ? "Resolution"
      : r.status === "rejected"
        ? "Rejection reason"
        : "Latest update";
  const secretaryRequestMarkup = isMaintenanceSecretary
    ? `<div class="secretary-request-layout">
        <div class="secretary-request-column">
          <section class="detail-card secretary-card secretary-details-card">
            <header class="secretary-card-heading"><i data-lucide="clipboard-list" aria-hidden="true"></i><h3>Request Details</h3><span class="secretary-request-code">${escapeHtml(r.request_code)}</span></header>
            <div class="secretary-request-meta">
              <div class="secretary-meta-item"><i data-lucide="user" aria-hidden="true"></i><div><span>Submitted by</span><strong>${escapeHtml(r.submitter || "Anonymous Student")}</strong></div></div>
              <div class="secretary-meta-item"><i data-lucide="layers" aria-hidden="true"></i><div><span>Type</span><strong>${escapeHtml(r.request_type)}</strong></div></div>
              <div class="secretary-meta-item"><i data-lucide="building-2" aria-hidden="true"></i><div><span>Academic department</span><strong>${escapeHtml(r.academic_department || "Not specified")}</strong></div></div>
              <div class="secretary-meta-item"><i data-lucide="map-pin" aria-hidden="true"></i><div><span>Location</span><strong>${escapeHtml(r.location)}</strong></div></div>
            </div>
            <section class="secretary-note"><h4><i data-lucide="map-pin" aria-hidden="true"></i>Location details</h4><p>${escapeHtml(r.custom_location_description || "No additional location details.")}</p></section>
            <section class="secretary-note"><h4><i data-lucide="file-text" aria-hidden="true"></i>Description</h4><p>${escapeHtml(r.description)}</p></section>
            <section class="secretary-note"><h4><i data-lucide="info" aria-hidden="true"></i>Additional details</h4><p>${escapeHtml(r.additional_details || "None provided.")}</p></section>
            <section class="secretary-note secretary-remarks"><h4><i data-lucide="message-circle" aria-hidden="true"></i>Department remarks</h4><p>${escapeHtml(r.department_remarks || "No department remarks yet.")}</p>${r.department_remarks && r.assigned_department_secretary ? `<small>— ${escapeHtml(r.assigned_department_secretary)}</small>` : ""}</section>
            <section class="secretary-attachments"><h4><i data-lucide="paperclip" aria-hidden="true"></i>Attachments (${attachments.length})</h4><div class="secretary-attachment-list">${secretaryAttachmentMarkup}</div><form id="progress-upload" class="secretary-upload-form"><input type="file" name="photo" accept=".jpg,.jpeg,.png,.webp" aria-label="Upload progress photo" required><button class="action" type="submit"><i data-lucide="upload" aria-hidden="true"></i>Upload progress photo</button></form></section>
          </section>
        </div>
        <div class="secretary-request-column">
          <section class="detail-card secretary-card secretary-summary-card">
            <header class="secretary-card-heading"><i data-lucide="clipboard-list" aria-hidden="true"></i><h3>Request Summary</h3></header>
            <div class="secretary-summary-row"><i data-lucide="building-2" aria-hidden="true"></i><span>Responsible department</span><strong>${escapeHtml(r.responsible_department || "Not assigned")}</strong></div>
            <div class="secretary-summary-row"><i data-lucide="user" aria-hidden="true"></i><span>Department secretary</span><strong>${escapeHtml(r.assigned_department_secretary || "Not assigned")}</strong></div>
            <div class="secretary-summary-row"><i data-lucide="users" aria-hidden="true"></i><span>Assigned staff</span><strong>${assignedStaffMarkup}</strong></div>
            <div class="secretary-summary-row"><i data-lucide="coins" aria-hidden="true"></i><span>Budget available</span><strong>${summaryAvailability(r.budget_available)}</strong></div>
            <div class="secretary-summary-row"><i data-lucide="package" aria-hidden="true"></i><span>Materials available</span><strong>${summaryAvailability(r.materials_available)}</strong></div>
          </section>
          <section class="detail-card secretary-card secretary-status-card">
            <header class="secretary-card-heading"><i data-lucide="flag" aria-hidden="true"></i><h3>Status</h3></header>
            <div class="secretary-status-banner ${r.status === "resolved" ? "is-resolved" : ""}"><i data-lucide="${r.status === "resolved" ? "check-circle-2" : "clock"}" aria-hidden="true"></i><strong>${escapeHtml(formatStatus(r.status))}</strong></div>
            <div class="secretary-status-row"><i data-lucide="calendar" aria-hidden="true"></i><span>${r.status === "resolved" ? "Resolved on" : "Last updated"}</span><strong>${escapeHtml(formatDateTime(statusDate))}</strong></div>
            <div class="secretary-resolution"><i data-lucide="check" aria-hidden="true"></i><div><strong>${statusDetailLabel}</strong><p>${escapeHtml(statusDetail)}</p></div></div>
          </section>
          <section class="detail-card secretary-card secretary-timeline-card">
            <header class="secretary-card-heading"><i data-lucide="list" aria-hidden="true"></i><h3>Progress Timeline</h3><span class="secretary-timeline-count">${history.length} updates</span></header>
            <ol class="progress-timeline secretary-timeline">${timelineMarkup}</ol>
          </section>
        </div>
      </div>`
    : `<div class="detail-card request-detail-grid"><section class="request-info-panel"><h2>${escapeHtml(r.request_code)} <span class="status ${escapeHtml(r.status)}">${formatStatus(r.status)}</span></h2><p><b>Submitted by:</b> <span>${escapeHtml(r.submitter || "Anonymous Student")}</span></p>${r.academic_department ? `<p><b>Academic department:</b> ${escapeHtml(r.academic_department)}</p>` : ""}<p><b>Type:</b> ${escapeHtml(r.request_type)} &nbsp; <b>Location:</b> ${escapeHtml(r.location)}</p>${r.custom_location_description ? `<p><b>Location details:</b> ${escapeHtml(r.custom_location_description)}</p>` : ""}<p><b>Responsible department:</b> ${escapeHtml(r.responsible_department || "Not assigned")}</p><p><b>Department Secretary:</b> ${escapeHtml(r.assigned_department_secretary || "Not assigned")}</p><p><b>Description:</b> ${escapeHtml(r.description)}</p><p><b>Additional details:</b> ${escapeHtml(r.additional_details || "None")}</p><p><b>Budget available:</b> ${r.budget_available == null ? "Not specified" : r.budget_available ? "Yes" : "No"} &nbsp; <b>Materials available:</b> ${r.materials_available == null ? "Not specified" : r.materials_available ? "Yes" : "No"}</p><p><b>Department remarks:</b> ${escapeHtml(r.department_remarks || "None")}</p><p><b>Assigned staff:</b> ${assignedStaffMarkup}</p><p><b>Rejection reason:</b> ${escapeHtml(r.rejection_reason || "None")}</p><form id="progress-upload" class="toolbar"><input type="file" name="photo" accept=".jpg,.jpeg,.png,.webp" required><button class="action">Upload progress photo</button></form></section><aside class="attachment-panel"><h3>Photos &amp; Attachments</h3><div class="attachment-gallery">${attachmentMarkup}</div></aside></div><div class="detail-card"><h3>Progress Timeline</h3><ol class="progress-timeline">${timelineMarkup}</ol></div>`;
  $("main-content").innerHTML =
    `${isMaintenanceSecretary ? `<button class="action secretary-back" onclick="showPage('Requests')"><i data-lucide="arrow-left" aria-hidden="true"></i>Back to Requests</button>` : `<button class="action" onclick="showPage('Requests')">← Back to Requests</button>`}${secretaryRequestMarkup}${actions ? `<div class="detail-card">${actions}</div>` : ""}`;
  if (isMaintenanceSecretary) {
    await ensureLucide();
    window.lucide.createIcons();
    const detailsColumn = document.querySelector(".secretary-details-card");
    const timelineColumn = document.querySelector(
      ".secretary-request-column:last-child",
    );
    const syncTimelineColumnHeight = () => {
      timelineColumn.style.height = window.matchMedia("(max-width: 900px)")
        .matches
        ? ""
        : `${detailsColumn.getBoundingClientRect().height}px`;
    };
    syncTimelineColumnHeight();
    if (window.ResizeObserver) {
      timelineColumnObserver = new ResizeObserver(syncTimelineColumnHeight);
      timelineColumnObserver.observe(detailsColumn);
    } else {
      timelineColumnResizeHandler = syncTimelineColumnHeight;
      window.addEventListener("resize", timelineColumnResizeHandler);
    }
  }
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
async function usersPage(tab = "all") {
  if (tab === "all" && new URLSearchParams(location.search).get("tab") === "department-secretaries") tab = "department_secretaries";
  accountTab = tab;
  const [users, secretaries] = await Promise.all([api("/users"), api("/department-secretaries")]);
  departmentSecretaryRows = secretaries;
  managedUsers = users.map((user) => ({
    ...user,
    secretary: secretaries.find((row) => row.user_id === user.id) || null,
  }));
  $("page-title").textContent = "Account Management";
  $("page-subtitle").textContent = "Manage staff accounts, roles, and department assignments.";
  $("main-content").innerHTML = `<div class="account-heading"><div><h2>Account Management</h2><p>Review and manage system accounts.</p></div><button class="primary" id="create-account-open">+ Create Account</button></div><div class="account-tabs" role="tablist" aria-label="Account roles">${[["all","All Users",null],["maintenance_secretary","Maintenance Secretary","maintenance_secretary"],["department_secretaries","Department Secretaries","department_secretary"],["maintenance_staff","Maintenance Staff","maintenance_staff"]].map(([key,label,role]) => `<button class="account-tab" role="tab" data-tab="${key}">${label} <span id="count-${key}">0</span></button>`).join("")}</div><label class="account-search">Search accounts<input id="account-search" type="search" placeholder="Search name or email"></label><p class="account-count" id="account-count"></p><div id="account-table"></div>`;
  $("create-account-open").onclick = openCreateAccount;
  $("account-search").addEventListener("input", renderAccounts);
  document.querySelectorAll(".account-tab").forEach((button) => button.addEventListener("click", () => { accountTab = button.dataset.tab; renderAccounts(); }));
  renderAccounts();
}
function renderAccounts() {
  const roles = { maintenance_secretary: "maintenance_secretary", department_secretaries: "department_secretary", maintenance_staff: "maintenance_staff" };
  const selectedRole = roles[accountTab];
  const roleRows = selectedRole ? managedUsers.filter((user) => user.role === selectedRole) : managedUsers;
  const query = ($("account-search")?.value || "").trim().toLowerCase();
  const rows = roleRows.filter((user) => `${user.name} ${user.email}`.toLowerCase().includes(query));
  document.querySelectorAll(".account-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === accountTab);
    tab.setAttribute("aria-selected", String(tab.dataset.tab === accountTab));
    const role = roles[tab.dataset.tab];
    $(`count-${tab.dataset.tab}`).textContent = managedUsers.filter((user) => !role || user.role === role).length;
  });
  $("account-count").textContent = `${rows.length} ${rows.length === 1 ? "account" : "accounts"}`;
  const isAll = accountTab === "all", isSecretary = accountTab === "department_secretaries";
  const headings = `${isAll ? "<th>Role</th>" : ""}${isSecretary ? "<th>Department</th><th>Pending requests</th>" : ""}`;
  $("account-table").innerHTML = rows.length ? `<div class="table-wrap account-table-wrap"><table><thead><tr><th>Name and email</th>${headings}<th>Email verification</th><th>Account status</th><th>Actions</th></tr></thead><tbody>${rows.map((user) => `<tr><td><strong>${escapeHtml(user.name)}</strong><small class="account-email">${escapeHtml(user.email)}</small></td>${isAll ? `<td>${escapeHtml(roleLabels[user.role])}</td>` : ""}${isSecretary ? `<td>${escapeHtml(user.secretary?.department || "Not assigned")}</td><td>${user.secretary?.pending_requests ?? 0}</td>` : ""}<td><span class="account-badge ${user.is_verified ? "is-good" : "is-muted"}">${user.is_verified ? "Verified" : "Unverified"}</span></td><td><span class="account-badge ${user.is_active ? "is-good" : "is-muted"}">${user.is_active ? "Active" : "Inactive"}</span></td><td><button class="action" data-user-id="${user.id}">View</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty card">${query ? "No accounts match your search." : "No accounts in this role yet."}</div>`;
  $("account-table").querySelectorAll("[data-user-id]").forEach((button) => button.addEventListener("click", () => accountDetails(Number(button.dataset.userId))));
}
function openCreateAccount() {
  document.getElementById("create-account-modal")?.remove();
  document.body.insertAdjacentHTML("beforeend", `<div class="secretary-modal-backdrop" id="create-account-modal"><section class="secretary-modal account-create-modal" role="dialog" aria-modal="true" aria-labelledby="create-account-title"><div class="secretary-modal-heading"><div><p class="eyebrow">ACCOUNT MANAGEMENT</p><h2 id="create-account-title">Create Account</h2></div><button class="secretary-modal-close" type="button" aria-label="Close" data-close-create>&times;</button></div><form id="user-form"><div class="create-form-grid"><label>First name<input name="first_name" required></label><label>Last name<input name="last_name" required></label><label class="full">Email<input name="email" type="email" required></label><label class="full">Temporary password<input name="password" type="password" minlength="8" required autocomplete="new-password"></label><label class="full">Role<select name="role"><option value="department_secretary">Department Secretary</option><option value="maintenance_staff">Maintenance Staff</option></select></label><label class="full hidden" id="specialization-field">Specialization<input name="department_name" placeholder="e.g. Electrical"></label><label class="full" id="contact-field">Contact number<input name="contact_number" type="tel"></label></div><p class="account-form-error hidden" id="account-form-error" role="alert"></p><footer class="account-modal-footer"><button class="action" type="button" data-close-create>Cancel</button><button class="primary" id="create-account-submit">Create Account</button></footer></form></section></div>`);
  const modal = $("create-account-modal"), form = $("user-form");
  const role = form.elements.role;
  const updateFields = () => { $("specialization-field").classList.toggle("hidden", role.value !== "maintenance_staff"); $("contact-field").classList.toggle("hidden", role.value !== "maintenance_staff"); };
  role.addEventListener("change", updateFields); updateFields();
  modal.querySelectorAll("[data-close-create]").forEach((button) => button.onclick = () => modal.remove());
  modal.addEventListener("click", (event) => { if (event.target === modal) modal.remove(); });
  form.onsubmit = async (event) => {
    event.preventDefault();
    const submit = $("create-account-submit"), error = $("account-form-error"), data = Object.fromEntries(new FormData(form));
    submit.disabled = true; submit.textContent = "Creating…"; error.classList.add("hidden");
    try {
      await api("/users/staff", { method: "POST", body: { ...data, department_name: null, specialization: data.role === "maintenance_staff" ? data.department_name : null } });
      modal.remove(); toast("Account created"); await usersPage(data.role === "maintenance_staff" ? "maintenance_staff" : "department_secretaries");
    } catch (err) { error.textContent = err.message; error.classList.remove("hidden"); submit.disabled = false; submit.textContent = "Create Account"; }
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
async function campusManagementPage(tab) {
  await campusManager.render(tab);
}
async function departmentSecretariesPage() {
  await usersPage("department_secretaries");
}
async function secretaryDetails(profileId) {
  const secretary = departmentSecretaryRows.find(
    (item) => item.profile_id === profileId,
  );
  if (secretary) accountDetails(secretary.user_id);
}
function accountDetails(userId) {
  const user = managedUsers.find((item) => item.id === userId);
  if (!user) return;
  closeSecretaryDetails();
  const secretary = user.secretary;
  const canManage = currentUser.role === "maintenance_secretary";
  const isSelf = currentUser.id === user.id;
  const secretaryActions = secretary && canManage ? `<button class="action" onclick="viewSecretaryRequests(${secretary.profile_id})">View Requests</button>${secretary.assignment_status === "pending" ? `<button class="primary" onclick="decideSecretary(${secretary.profile_id},true)">Approve assignment</button><button class="action" onclick="decideSecretary(${secretary.profile_id},false)">Reject</button>` : ""}<button class="action" onclick="changeSecretaryDepartment(${secretary.profile_id})">Change Department</button>` : "";
  const statusAction = canManage && !isSelf ? `<button class="action" onclick="toggleSecretary(${user.id},${!user.is_active})">${user.is_active ? "Deactivate" : "Activate"} Account</button>` : "";
  document.body.insertAdjacentHTML("beforeend", `<div class="secretary-modal-backdrop" id="secretary-modal" onclick="if(event.target===this)closeSecretaryDetails()"><section class="secretary-modal" role="dialog" aria-modal="true" aria-labelledby="secretary-modal-title"><div class="secretary-modal-heading"><div><p class="eyebrow">${escapeHtml(roleLabels[user.role])}</p><h2 id="secretary-modal-title">${escapeHtml(user.name)}</h2></div><button class="secretary-modal-close" aria-label="Close" onclick="closeSecretaryDetails()">&times;</button></div><h3 class="account-section-title">Account Information</h3><div class="secretary-modal-details"><p><b>Role</b><span>${escapeHtml(roleLabels[user.role])}</span></p><p><b>Email</b><span>${escapeHtml(user.email)}</span></p><p><b>Email verification</b><span>${user.is_verified ? "Verified" : "Unverified"}</span></p><p><b>Account status</b><span>${user.is_active ? "Active" : "Inactive"}</span></p>${user.role === "maintenance_staff" ? `<p><b>Contact number</b><span>${escapeHtml(user.contact_number || "Not provided")}</span></p><p><b>Specialization</b><span>${escapeHtml(user.specialization || "Not provided")}</span></p>` : ""}</div>${secretary ? `<h3 class="account-section-title">Department Assignment</h3><div class="secretary-modal-details"><p><b>Contact number</b><span>${escapeHtml(secretary.contact || "Not provided")}</span></p><p><b>Assigned department</b><span>${escapeHtml(secretary.department || "Not assigned")}</span></p><p><b>Assignment status</b><span>${escapeHtml(formatStatus(secretary.assignment_status))}</span></p><p><b>Assigned date</b><span>${secretary.assigned_at ? new Date(secretary.assigned_at).toLocaleString() : "Not assigned"}</span></p><p><b>Pending requests</b><span>${secretary.pending_requests}</span></p></div>` : ""}<div class="secretary-modal-actions">${secretaryActions}${statusAction}</div></section></div>`);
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
    await usersPage("department_secretaries");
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
    await usersPage("department_secretaries");
  } catch (err) {
    showError("Unable to change secretary department", err.message);
  }
}
async function toggleSecretary(userId, active) {
  closeSecretaryDetails();
  if (!confirm(`${active ? "Activate" : "Deactivate"} this account?`)) return;
  try {
    await api(`/users/${userId}/active?active=${active}`, { method: "PATCH" });
    await usersPage(accountTab);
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
  if (!monthlyReportPeriod) {
    const now = new Date();
    monthlyReportPeriod = { month: now.getMonth() + 1, year: now.getFullYear() };
  }
  const loadId = ++monthlyReportLoadId;
  $("page-title").textContent = "Reports";
  $("page-subtitle").textContent = "Review monthly maintenance activity and generate accomplishment reports.";
  const monthOptions = Array.from({ length: 12 }, (_, index) => {
    const month = index + 1;
    return `<option value="${month}" ${month === monthlyReportPeriod.month ? "selected" : ""}>${new Date(2000, index, 1).toLocaleString("en", { month: "long" })}</option>`;
  }).join("");
  $("main-content").innerHTML = `<div class="report-period-toolbar"><div class="report-period-fields"><label>Month<select id="report-month">${monthOptions}</select></label><label>Year<input id="report-year" type="number" min="1" max="9999" step="1" value="${monthlyReportPeriod.year}" required></label></div><button class="primary report-download" id="download-mar"><i data-lucide="download" aria-hidden="true"></i><span>Download MAR</span></button></div><p class="report-period-error hidden" id="report-period-error" role="alert"></p><div id="report-content"><div class="report-loading" role="status">Loading monthly report data\u2026</div></div>`;
  if (typeof window.lucide?.createIcons === "function") window.lucide.createIcons();
  $("report-month").onchange = updateReportPeriod;
  $("report-year").onchange = updateReportPeriod;
  $("download-mar").onclick = downloadReport;
  try {
    monthlyReportRequests = await api("/requests");
    if (loadId !== monthlyReportLoadId || currentPage !== "Reports") return;
    renderMonthlyReportContent();
  } catch (error) {
    if (loadId !== monthlyReportLoadId || currentPage !== "Reports") return;
    $("report-content").innerHTML = `<div class="empty card report-error" role="alert"><p>Unable to load report data: ${escapeHtml(error.message)}</p><button class="action" id="report-retry">Retry</button></div>`;
    $("report-retry").onclick = reportsPage;
  }
}

function updateReportPeriod() {
  const month = Number($("report-month").value);
  const year = Number($("report-year").value);
  const yearInput = $("report-year");
  const error = $("report-period-error");
  if (!Number.isInteger(month) || month < 1 || month > 12 || !Number.isInteger(year) || year < 1 || year > 9999) {
    error.textContent = "Choose a valid month and a year from 1 to 9999.";
    error.classList.remove("hidden");
    yearInput.setAttribute("aria-invalid", "true");
    $("download-mar").disabled = true;
    $("report-content").innerHTML = '<div class="report-table-empty" role="alert">Select a valid reporting period to view monthly activity.</div>';
    return;
  }
  error.textContent = "";
  error.classList.add("hidden");
  yearInput.removeAttribute("aria-invalid");
  $("download-mar").disabled = monthlyReportDownloadPending;
  if (monthlyReportPeriod.month !== month || monthlyReportPeriod.year !== year) {
    monthlyReportPeriod = { month, year };
    monthlyReportPage = 1;
  }
  renderMonthlyReportContent();
}

const OPEN_REQUEST_STATUSES = new Set([
  "submitted", "submitted_for_triage", "under_department_review",
  "forwarded", "approved", "assigned", "in_progress", "awaiting_verification",
]);

function isInReportMonth(value, month, year) {
  if (!value) return false;
  const date = new Date(value);
  return !Number.isNaN(date.getTime()) && date.getMonth() + 1 === month && date.getFullYear() === year;
}

function getMonthlyAccomplishments() {
  const { month, year } = monthlyReportPeriod;
  return monthlyReportRequests.flatMap((request) => {
    if (request.status !== "resolved") return [];
    const completedDates = (request.assignments || [])
      .map((assignment) => assignment.completed_at ? new Date(assignment.completed_at) : null)
      .filter((date) => date && !Number.isNaN(date.getTime()) && date.getMonth() + 1 === month && date.getFullYear() === year);
    if (!completedDates.length) return [];
    completedDates.sort((left, right) => right - left);
    return [{ request, completedAt: completedDates[0] }];
  }).sort((left, right) => right.completedAt - left.completedAt);
}

function renderMonthlyReportContent() {
  const { month, year } = monthlyReportPeriod;
  const submitted = monthlyReportRequests.filter((request) => isInReportMonth(request.created_at, month, year));
  const resolved = submitted.filter((request) => request.status === "resolved").length;
  const unresolved = submitted.filter((request) => OPEN_REQUEST_STATUSES.has(request.status)).length;
  const eligible = resolved + unresolved;
  const rate = eligible ? `${((resolved / eligible) * 100).toFixed(1)}%` : "\u2014";
  const accomplishments = getMonthlyAccomplishments();
  $("report-content").innerHTML = `<div class="report-summary-grid"><article class="report-summary-card"><span>Total Requests</span><strong>${submitted.length}</strong></article><article class="report-summary-card"><span>Resolved</span><strong>${resolved}</strong></article><article class="report-summary-card"><span>Unresolved</span><strong>${unresolved}</strong></article><article class="report-summary-card"><span>Resolution Rate</span><strong>${rate}</strong></article></div><section class="report-accomplishments"><div class="report-table-heading"><h2>Monthly Accomplishments <span id="report-accomplishment-count">${accomplishments.length}</span></h2><label>Search accomplishments<input id="report-search" type="search" value="${escapeHtml(monthlyReportSearch)}" placeholder="Request, description, location, or department"></label></div><div id="report-table-content"></div></section>`;
  $("report-search").oninput = (event) => {
    monthlyReportSearch = event.target.value;
    monthlyReportPage = 1;
    const cursor = event.target.selectionStart;
    renderMonthlyAccomplishments(accomplishments);
    $("report-search").focus();
    $("report-search").setSelectionRange(cursor, cursor);
  };
  renderMonthlyAccomplishments(accomplishments);
}

function renderMonthlyAccomplishments(accomplishments = getMonthlyAccomplishments()) {
  const query = monthlyReportSearch.trim().toLowerCase();
  const filtered = accomplishments.filter(({ request }) =>
    `${request.request_code || ""} ${request.description || ""} ${request.location || ""} ${request.responsible_department || ""}`.toLowerCase().includes(query),
  );
  const totalPages = Math.max(1, Math.ceil(filtered.length / 10));
  monthlyReportPage = Math.min(monthlyReportPage, totalPages);
  const start = (monthlyReportPage - 1) * 10;
  const pageRows = filtered.slice(start, start + 10);
  const contents = !accomplishments.length
    ? '<div class="report-table-empty">No accomplishments recorded for this period.</div>'
    : !filtered.length
      ? '<div class="report-table-empty">No accomplishments match your search.</div>'
      : `<div class="table-wrap report-table-wrap"><table><thead><tr><th>Request ID</th><th>Description</th><th>Location</th><th>Department</th><th>Assigned Personnel</th><th>Date Resolved</th></tr></thead><tbody>${pageRows.map(({ request, completedAt }) => {
          const description = String(request.description || "");
          const shortDescription = description.length > 150 ? `${description.slice(0, 150)}\u2026` : description || "\u2014";
          const personnel = [...new Map((request.assignments || []).map((assignment) => [assignment.staff_profile_id, assignment.staff_name]).filter(([, name]) => name)).values()];
          return `<tr><td class="report-request-id">${escapeHtml(request.request_code || "\u2014")}</td><td>${description.length > 150 ? `<details class="report-description"><summary>${escapeHtml(shortDescription)}</summary><p>${escapeHtml(description)}</p></details>` : escapeHtml(shortDescription)}</td><td>${escapeHtml(request.location || "\u2014")}</td><td>${escapeHtml(request.responsible_department || "\u2014")}</td><td>${escapeHtml(personnel.join(", ") || "\u2014")}</td><td>${escapeHtml(completedAt.toLocaleDateString())}</td></tr>`;
        }).join("")}</tbody></table></div><div class="report-pagination"><span>Page ${monthlyReportPage} of ${totalPages}</span><div><button class="action" id="report-previous" ${monthlyReportPage <= 1 ? "disabled" : ""}>Previous</button><button class="action" id="report-next" ${monthlyReportPage >= totalPages ? "disabled" : ""}>Next</button></div></div>`;
  $("report-table-content").innerHTML = contents;
  if ($("report-previous")) $("report-previous").onclick = () => { monthlyReportPage -= 1; renderMonthlyAccomplishments(accomplishments); };
  if ($("report-next")) $("report-next").onclick = () => { monthlyReportPage += 1; renderMonthlyAccomplishments(accomplishments); };
}

async function downloadReport() {
  if (monthlyReportDownloadPending || !monthlyReportPeriod) return;
  const month = monthlyReportPeriod.month;
  const year = monthlyReportPeriod.year;
  const button = $("download-mar");
  if (!button) return;
  monthlyReportDownloadPending = true;
  button.disabled = true;
  $("report-month").disabled = true;
  $("report-year").disabled = true;
  button.innerHTML = '<span>Generating MAR\u2026</span>';
  try {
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
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `evsu_report_${year}_${month}.pdf`;
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    showError("Unable to download MAR", readableError(error.message));
  } finally {
    monthlyReportDownloadPending = false;
    if (button.isConnected) {
      button.disabled = monthlyReportDownloadPending || !Number.isInteger(Number($("report-year")?.value)) || Number($("report-year")?.value) < 1 || Number($("report-year")?.value) > 9999;
      $("report-month").disabled = false;
      $("report-year").disabled = false;
      button.innerHTML = '<i data-lucide="download" aria-hidden="true"></i><span>Download MAR</span>';
      if (typeof window.lucide?.createIcons === "function") window.lucide.createIcons();
    }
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
Object.assign(window, {
  showPage, viewRequest, cancelRequest, unassignStaff, decision, verifyDone,
  staffStatus,
  secretaryDetails, decideSecretary, closeSecretaryDetails,
  accountDetails,
  viewSecretaryRequests, changeSecretaryDepartment, toggleSecretary,
  departmentSecretariesPage, downloadReport,
});
const params = new URLSearchParams(location.hash.slice(1));
if (params.has("google_token")) {
  token = params.get("google_token");
  localStorage.setItem("evsu_token", token);
  history.replaceState({}, document.title, location.pathname + location.search);
}
if (token) loadApp();
else location.replace("/");
