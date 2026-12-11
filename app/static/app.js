let token = localStorage.getItem("evsu_token");
let currentUser = null;
let currentRequests = [];
let departmentSecretaryRows = [];
const $ = (id) => document.getElementById(id);
const formatStatus = (status = "") =>
  String(status).replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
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
  if (!response.ok) throw new Error(data.detail || "Request failed");
  return data;
}
function toast(message) {
  $("toast").textContent = message;
  $("toast").style.display = "block";
  setTimeout(() => ($("toast").style.display = "none"), 3500);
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
  try {
    const r = await api("/auth/register", { method: "POST", body: data });
    showMessage(r.message);
    activateTab("verify");
    $("verify-form").elements.email.value = data.email;
  } catch (err) {
    showMessage(err.message);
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
    showMessage(err.message);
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
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail);
    token = data.access_token;
    localStorage.setItem("evsu_token", token);
    await loadApp();
  } catch (err) {
    showMessage(err.message);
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
    showMessage(
      r.message + " Use the reset endpoint in /docs to complete the reset.",
    );
  } catch (err) {
    showMessage(err.message);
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
    $("avatar").textContent = currentUser.first_name[0].toUpperCase();
    $("side-role").textContent = roleLabels[currentUser.role];
    $("role-pill").textContent = roleLabels[currentUser.role];
    $("user-area").textContent = currentUser.name;
    buildNavigation();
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
  }
}
function buildNavigation() {
  const common = [
    "Dashboard",
    "Requests",
    "History",
    "Notifications",
    "Profile",
  ];
  const nav = $("navigation");
  nav.innerHTML = "";
  common.forEach((name) => {
    const b = document.createElement("button");
    b.className = "nav-btn";
    b.textContent = name;
    b.onclick = () => showPage(name);
    nav.appendChild(b);
  });
  if (currentUser.role === "department_secretary") {
    const b = document.createElement("button");
    b.className = "nav-btn";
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
      b.textContent = name;
      b.onclick = () => showPage(name);
      nav.appendChild(b);
    });
  }
}
function setActiveNav(name) {
  document
    .querySelectorAll(".nav-btn")
    .forEach((b) => b.classList.toggle("active", b.textContent === name));
}
async function showPage(name) {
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
      (r) => !["resolved", "rejected", "cancelled"].includes(r.status),
    ).length,
    in_progress: currentRequests.filter((r) => r.status === "in_progress")
      .length,
    resolved: currentRequests.filter((r) => r.status === "resolved").length,
  };
  const cards = [
    ["Total Requests", counts.total],
    ["Pending / Active", counts.pending],
    ["In Progress", counts.in_progress],
    ["Resolved", counts.resolved],
  ];
  $("dashboard-cards").innerHTML = cards
    .map(
      (c) =>
        `<div class="card"><small>${c[0]}</small><strong>${c[1]}</strong></div>`,
    )
    .join("");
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
  if (historyOnly)
    currentRequests = currentRequests.filter((r) =>
      ["resolved", "rejected", "cancelled"].includes(r.status),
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
        const ownRequest = r.submitted_by === currentUser.id;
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
          toast(err.message);
        }
      };
    })
    .catch((err) => toast(err.message));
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
        toast(err.message);
      }
    };
  } catch (err) {
    toast(err.message);
  }
}
async function viewRequest(id) {
  const r = await api(`/requests/${id}`);
  const ownRequest = r.submitted_by === currentUser.id;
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
        toast(err.message);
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
        toast(err.message);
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
  $("main-content").innerHTML =
    `<button class="action" onclick="showPage('Requests')">← Back to Requests</button><div class="detail-card"><h2>${r.request_code} <span class="status ${r.status}">${formatStatus(r.status)}</span></h2><p><b>Submitted by:</b> ${escapeHtml(r.submitter)}</p><p><b>Type:</b> ${escapeHtml(r.request_type)} &nbsp; <b>Location:</b> ${escapeHtml(r.location)}</p>${r.custom_location_description ? `<p><b>Location details:</b> ${escapeHtml(r.custom_location_description)}</p>` : ""}<p><b>Responsible department:</b> ${escapeHtml(r.responsible_department || "Not assigned")}</p><p><b>Department Secretary:</b> ${escapeHtml(r.assigned_department_secretary || "Not assigned")}</p><p><b>Description:</b> ${escapeHtml(r.description)}</p><p><b>Additional details:</b> ${escapeHtml(r.additional_details || "None")}</p><p><b>Budget available:</b> ${r.budget_available == null ? "Not specified" : r.budget_available ? "Yes" : "No"} &nbsp; <b>Materials available:</b> ${r.materials_available == null ? "Not specified" : r.materials_available ? "Yes" : "No"}</p><p><b>Department remarks:</b> ${escapeHtml(r.department_remarks || "None")}</p><p><b>Assigned staff:</b> ${assignedStaffMarkup}</p><p><b>Rejection reason:</b> ${escapeHtml(r.rejection_reason || "None")}</p><p><b>Attachments:</b> ${r.attachments.map((a) => `<a href="${a.url}" target="_blank">${escapeHtml(a.name)}</a> (${a.type || "request"})`).join(" · ") || "None"}</p><form id="progress-upload" class="toolbar"><input type="file" name="photo" accept=".jpg,.jpeg,.png,.webp" required><button class="action">Upload progress photo</button></form></div><div class="detail-card"><h3>Progress Timeline</h3>${r.history.map((h) => `<p>● <b>${formatStatus(h.new_status)}</b> <span class="muted">${h.actor ? `by ${escapeHtml(h.actor)} · ` : ""}${h.changed_at ? new Date(h.changed_at).toLocaleString() : ""}</span><br><small>${escapeHtml(h.remarks || "")}</small>${h.previous_department || h.new_department ? `<br><small>Routing: ${escapeHtml(h.previous_department || "Unassigned")} → ${escapeHtml(h.new_department || "Unassigned")}${h.previous_secretary || h.new_secretary ? ` · Secretary: ${escapeHtml(h.previous_secretary || "Unassigned")} → ${escapeHtml(h.new_secretary || "Unassigned")}` : ""}</small>` : ""}</p>`).join("")}</div>${actions ? `<div class="detail-card">${actions}</div>` : ""}`;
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
        toast(err.message);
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
      toast(err.message);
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
        toast(err.message);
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
    toast(e.message);
  }
}
async function cancelRequest(id) {
  if (!confirm("Cancel this request? This cannot be undone.")) return;
  try {
    await api(`/requests/${id}/cancel`, { method: "POST" });
    toast("Request cancelled");
    await showPage("Requests");
  } catch (e) {
    toast(e.message);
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
    toast(
      assignedCount
        ? `${assignedCount} staff member${assignedCount === 1 ? "" : "s"} assigned; ${e.message}`
        : e.message || "Failed to assign staff",
    );
  }
  try {
    await viewRequest(requestId);
  } catch (e) {
    toast(e.message);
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
    toast(e.message);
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
    toast(e.message);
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
    toast(e.message);
  }
}
// async function notificationsPage() {
//   const rows = await api("/notifications");
//   $("main-content").innerHTML =
//     `<div class="section-head"><h2>Notifications</h2><button class="action" id="read-all">Mark all as read</button></div>${rows.length ? rows.map((n) => `<div class="detail-card"><b>${escapeHtml(n.title)}</b><p>${escapeHtml(n.message)}</p><small class="muted">${n.created_at ? new Date(n.created_at).toLocaleString() : ""}</small>${!n.is_read ? ` <button class="action" onclick="markRead(${n.id})">Mark read</button>` : ""}</div>`).join("") : '<div class="empty card">You are all caught up.</div>'}`;
//   $("read-all").onclick = async () => {
//     await api("/notifications/read-all", { method: "POST" });
//     notificationsPage();
//   };
// }

// async function markRead(id) {
//   await api(`/notifications/${id}/read`, { method: "POST" });
//   notificationsPage();
// }

async function notificationsPage() {
  const rows = await api("/notifications");
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Notifications</h2><button class="action" id="read-all">Mark all as read</button></div>${
      rows.length
        ? rows
            .map(
              (n) =>
                `<div class="detail-card ${!n.is_read ? "unread" : "read"}"><div class="notif-title">${escapeHtml(n.title)}</div><p>${escapeHtml(n.message)}</p><small class="muted">${n.created_at ? new Date(n.created_at).toLocaleString() : ""}</small>${!n.is_read ? ` <button class="action" onclick="markRead(${n.id}, this)">Mark read</button>` : ""}</div>`,
            )
            .join("")
        : '<div class="empty card">You are all caught up.</div>'
    }`;

  $("read-all").onclick = async () => {
    await api("/notifications/read-all", { method: "POST" });
    document
      .querySelectorAll("#main-content .detail-card.unread")
      .forEach((card) => {
        card.classList.remove("unread");
        card.classList.add("read");
        const btn = card.querySelector("button.action");
        if (btn) btn.remove();
      });
  };
}

async function markRead(id, btnElement) {
  await api(`/notifications/${id}/read`, { method: "POST" });
  const card = btnElement.closest(".detail-card");
  card.classList.remove("unread");
  card.classList.add("read");
  btnElement.remove();
}

function profilePage() {
  const profile = currentUser.profile || {};
  const initials =
    `${currentUser.first_name?.[0] || ""}${currentUser.last_name?.[0] || ""}`.toUpperCase();

  const memberSince = currentUser.created_at
    ? new Date(currentUser.created_at).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      })
    : "Not available";

  const profileDetails = Object.entries(profile)
    .map(
      ([key, value]) => `
      <div class="profile-detail-row">
        <span>${escapeHtml(key.replaceAll("_", " "))}</span>
        <strong>${escapeHtml(value ?? "Not provided")}</strong>
      </div>
    `,
    )
    .join("");

  $("main-content").innerHTML = `
    <div class="profile-layout">

      <div class="profile-identity">
        <div class="profile-large-avatar">${escapeHtml(initials)}</div>
        <h2>${escapeHtml(currentUser.name)}</h2>
        <p>${escapeHtml(currentUser.email)}</p>
        <span class="profile-role-badge">
          ${escapeHtml(roleLabels[currentUser.role] || currentUser.role)}
        </span>
      </div>

      <div class="profile-information">

        <div class="profile-info-card">
          <div class="profile-info-row">
            <strong>Account Status</strong>
            <span class="verified-status ${currentUser.is_verified ? "verified" : "unverified"}">
              ${currentUser.is_verified ? "Verified ✓" : "Not Verified"}
            </span>
          </div>

          <div class="profile-info-row">
            <strong>Role</strong>
            <span>${escapeHtml(roleLabels[currentUser.role] || currentUser.role)}</span>
          </div>

          <div class="profile-info-row">
            <strong>Member Since</strong>
            <span>${memberSince}</span>
          </div>
        </div>

        <h3 class="profile-section-title">Profile Details</h3>

        <div class="profile-info-card profile-details-card">
          ${profileDetails || '<p class="muted">No additional profile information available.</p>'}
        </div>

        <h3 class="profile-section-title">Account Settings</h3>

        <div class="profile-info-card profile-settings">
          <div class="profile-setting-row">
            <span><strong>♙</strong> Change Password</span>
            <span>›</span>
          </div>
          <button class="profile-setting-row notification-preferences-trigger" id="notification-preferences" type="button">
            <span><strong>Notification Preferences</strong><small>Choose which maintenance alerts appear in your inbox.</small></span>
            <span aria-hidden="true">&rsaquo;</span>
          </button>
          <div class="profile-setting-row">
            <span><strong>▤</strong> Delete Account</span>
            <span>›</span>
          </div>
        </div>

      </div>
    </div>
  `;
  $("notification-preferences").onclick = openNotificationPreferences;
}
function openNotificationPreferences() {
  const preferences = {
    new_requests: true,
    request_updates: true,
    assignment_changes: true,
    ...(currentUser.notification_preferences || {}),
  };
  document.body.insertAdjacentHTML("beforeend", `<div class="preference-modal-backdrop" id="preference-modal" onclick="if(event.target===this)closeNotificationPreferences()"><section class="preference-modal" role="dialog" aria-modal="true" aria-labelledby="preference-modal-title"><div class="preference-modal-heading"><div><p class="eyebrow">Account settings</p><h2 id="preference-modal-title">Notification preferences</h2></div><button class="secretary-modal-close" type="button" aria-label="Close" onclick="closeNotificationPreferences()">&times;</button></div><p class="muted preference-intro">Choose which in-app maintenance alerts you receive. You can change these any time.</p><form id="notification-preferences-form"><label class="preference-option"><span><strong>New requests and triage</strong><small>Requests that need routing or maintenance secretary review.</small></span><input type="checkbox" name="new_requests" ${preferences.new_requests ? "checked" : ""}></label><label class="preference-option"><span><strong>Request progress and verification</strong><small>Progress updates, completion reviews, and request decisions.</small></span><input type="checkbox" name="request_updates" ${preferences.request_updates ? "checked" : ""}></label><label class="preference-option"><span><strong>Assignment changes</strong><small>Staff assignments, removals, and department secretary assignment decisions.</small></span><input type="checkbox" name="assignment_changes" ${preferences.assignment_changes ? "checked" : ""}></label><div class="preference-modal-actions"><button class="action" type="button" onclick="closeNotificationPreferences()">Cancel</button><button class="primary" type="submit">Save preferences</button></div></form></section></div>`);
  $("notification-preferences-form").onsubmit = saveNotificationPreferences;
  document.addEventListener("keydown", notificationPreferencesEscape);
}
async function saveNotificationPreferences(event) {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const preferences = {
    new_requests: form.has("new_requests"),
    request_updates: form.has("request_updates"),
    assignment_changes: form.has("assignment_changes"),
  };
  try {
    const result = await api("/users/me/notification-preferences", {
      method: "PATCH",
      body: preferences,
    });
    currentUser.notification_preferences = result.notification_preferences;
    closeNotificationPreferences();
    toast("Notification preferences saved");
  } catch (err) {
    toast(err.message);
  }
}
function notificationPreferencesEscape(event) {
  if (event.key === "Escape") closeNotificationPreferences();
}
function closeNotificationPreferences() {
  $("preference-modal")?.remove();
  document.removeEventListener("keydown", notificationPreferencesEscape);
}
async function usersPage() {
  const rows = await api("/users");
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Account Management</h2></div><form id="user-form" class="inline-form"><label>First name<input name="first_name" required></label><label>Last name<input name="last_name" required></label><label>Email<input name="email" type="email" required></label><label>Temporary password<input name="password" type="password" minlength="8" required></label><label>Role<select name="role"><option value="department_secretary">Department Secretary</option><option value="maintenance_staff">Maintenance Staff</option></select></label><label>Specialization (staff only)<input name="department_name" placeholder="e.g. Electrical"></label><label>Contact number<input name="contact_number"></label><button class="primary">Create Account</button></form><div class="section-head"><h2>Users</h2></div><div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Verified</th><th>Active</th></tr></thead><tbody>${rows.map((u) => `<tr><td>${escapeHtml(u.name)}</td><td>${escapeHtml(u.email)}</td><td>${u.role}</td><td>${u.is_verified}</td><td>${u.is_active}</td></tr>`).join("")}</tbody></table></div>`;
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
      toast(err.message);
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
      '<div class="detail-card"><h2>Assignment pending approval</h2><p>Your department selection has been sent to the Maintenance Secretary. Department requests will become available after approval.</p></div>';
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
      toast(err.message);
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
      toast(err.message);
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
        toast(err.message);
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
    toast(err.message);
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
      toast(err.message);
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
        toast(err.message);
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
    toast(err.message);
  }
}
async function departmentSecretariesPage() {
  departmentSecretaryRows = await api("/department-secretaries");
  $("main-content").innerHTML =
    `<div class="section-head"><h2>Department Secretaries</h2></div><div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Department</th><th>Verified</th><th>Account</th><th>Assignment</th><th>Pending requests</th><th>Assigned date</th><th>Actions</th></tr></thead><tbody>${departmentSecretaryRows.map((secretary) => `<tr><td>${escapeHtml(secretary.name)}</td><td>${escapeHtml(secretary.email)}</td><td>${escapeHtml(secretary.department || "Not assigned")}</td><td>${secretary.is_verified ? "Verified" : "Unverified"}</td><td>${secretary.is_active ? "Active" : "Inactive"}</td><td>${escapeHtml(formatStatus(secretary.assignment_status))}</td><td>${secretary.pending_requests}</td><td>${secretary.assigned_at ? new Date(secretary.assigned_at).toLocaleDateString() : "?"}</td><td><button class="action" onclick="secretaryDetails(${secretary.profile_id})">View</button></td></tr>`).join("")}</tbody></table></div>`;
}
async function secretaryDetails(profileId) {
  const secretary = departmentSecretaryRows.find((item) => item.profile_id === profileId);
  if (!secretary) return;
  closeSecretaryDetails();
  const pendingActions = secretary.assignment_status === "pending"
    ? `<button class="primary" onclick="decideSecretary(${secretary.profile_id},true)">Approve assignment</button><button class="action" onclick="decideSecretary(${secretary.profile_id},false)">Reject</button>`
    : "";
  document.body.insertAdjacentHTML("beforeend", `<div class="secretary-modal-backdrop" id="secretary-modal" onclick="if(event.target===this)closeSecretaryDetails()"><section class="secretary-modal" role="dialog" aria-modal="true" aria-labelledby="secretary-modal-title"><div class="secretary-modal-heading"><div><p class="eyebrow">Department Secretary</p><h2 id="secretary-modal-title">${escapeHtml(secretary.name)}</h2></div><button class="secretary-modal-close" aria-label="Close" onclick="closeSecretaryDetails()">&times;</button></div><div class="secretary-modal-details"><p><b>Email</b><span>${escapeHtml(secretary.email)}</span></p><p><b>Contact</b><span>${escapeHtml(secretary.contact || "Not provided")}</span></p><p><b>Department</b><span>${escapeHtml(secretary.department || "Not assigned")}</span></p><p><b>Email verification</b><span>${secretary.is_verified ? "Verified" : "Unverified"}</span></p><p><b>Account status</b><span>${secretary.is_active ? "Active" : "Inactive"}</span></p><p><b>Assignment</b><span>${escapeHtml(formatStatus(secretary.assignment_status))}</span></p><p><b>Assigned date</b><span>${secretary.assigned_at ? new Date(secretary.assigned_at).toLocaleString() : "Not assigned"}</span></p><p><b>Pending requests</b><span>${secretary.pending_requests}</span></p></div><div class="secretary-modal-actions"><button class="action" onclick="viewSecretaryRequests(${secretary.profile_id})">Requests</button>${pendingActions}<button class="action" onclick="changeSecretaryDepartment(${secretary.profile_id})">Change department</button><button class="action" onclick="toggleSecretary(${secretary.user_id},${!secretary.is_active})">${secretary.is_active ? "Deactivate" : "Activate"}</button></div></section></div>`);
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
    toast(err.message);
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
    toast(err.message);
  }
}
async function toggleSecretary(userId, active) {
  closeSecretaryDetails();
  if (!confirm(`${active ? "Activate" : "Deactivate"} this account?`)) return;
  try {
    await api(`/users/${userId}/active?active=${active}`, { method: "PATCH" });
    departmentSecretariesPage();
  } catch (err) {
    toast(err.message);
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
      )}</div><div class="detail-card"><h2>Monthly Accomplishment Report</h2><div class="toolbar"><select id="report-month">${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}" ${i + 1 === now.getMonth() + 1 ? "selected" : ""}>${new Date(2000, i, 1).toLocaleString("en", { month: "long" })}</option>`).join("")}</select><input id="report-year" type="number" value="${now.getFullYear()}"><button class="primary" onclick="downloadReport('pdf')">Download PDF</button><button class="action" onclick="downloadReport('docx')">Download DOCX</button></div></div>`;
}
async function downloadReport(type) {
  try {
    const month = $("report-month").value,
      year = $("report-year").value;
    const response = await fetch(
      `/reports/monthly.${type}?month=${month}&year=${year}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    if (!response.ok)
      throw new Error((await response.json()).detail || "Download failed");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `evsu_report_${year}_${month}.${type}`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    toast(e.message);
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
