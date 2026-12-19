export function createCampusManagement({ api, escapeHtml, toast, showError }) {
  const $ = (id) => document.getElementById(id);
  let departments = [];
  let locations = [];
  let tab = "departments";
  let returnFocus = null;
  const state = {
    departments: { search: "", status: "all" },
    locations: { search: "", status: "all", departmentId: "all" },
  };

  function updateUrl() {
    const params = new URLSearchParams({ tab });
    if (tab === "locations" && state.locations.departmentId !== "all") {
      params.set("department_id", state.locations.departmentId);
    }
    history.replaceState({}, document.title, `/app/campus-management?${params}`);
  }

  function clearFilters() {
    if (tab === "departments") state.departments = { search: "", status: "all" };
    else state.locations = { search: "", status: "all", departmentId: "all" };
    updateUrl();
    renderTable();
  }

  function emptyState(kind, filtered) {
    if (filtered) return '<div class="empty card campus-empty"><p>No results match your search or filters.</p><button class="action" id="campus-clear">Clear filters</button></div>';
    const noun = kind === "departments" ? "Department" : "Location";
    const message = kind === "departments" ? "No departments have been added yet." : "No campus locations have been added yet.";
    return `<div class="empty card campus-empty"><p>${message}</p><button class="action" id="campus-empty-add">+ Add ${noun}</button></div>`;
  }

  function renderTable() {
    const isDepartments = tab === "departments";
    const departmentState = state.departments;
    const locationState = state.locations;
    const locationCounts = new Map();
    locations.forEach((item) => {
      if (item.department_id != null) {
        locationCounts.set(item.department_id, (locationCounts.get(item.department_id) || 0) + 1);
      }
    });
    const departmentRows = departments.filter((department) => {
      const search = departmentState.search.toLowerCase();
      return (!search || `${department.name} ${department.description || ""}`.toLowerCase().includes(search)) &&
        (departmentState.status === "all" || department.is_active === (departmentState.status === "active"));
    });
    const locationRows = locations.filter((item) => {
      const search = locationState.search.toLowerCase();
      const matchesDepartment = locationState.departmentId === "all" ||
        (locationState.departmentId === "unmapped" ? item.department_id == null : String(item.department_id) === locationState.departmentId);
      return (!search || `${item.name} ${item.building_name || ""}`.toLowerCase().includes(search)) &&
        matchesDepartment &&
        (locationState.status === "all" || item.is_active === (locationState.status === "active"));
    });
    const clearNeeded = isDepartments
      ? departmentState.search || departmentState.status !== "all"
      : locationState.search || locationState.status !== "all" || locationState.departmentId !== "all";
    const toolbar = isDepartments
      ? `<div class="campus-toolbar"><label>Search departments<input id="campus-search" type="search" value="${escapeHtml(departmentState.search)}" placeholder="Name or description"></label><label>Status<select id="campus-status"><option value="all">All statuses</option><option value="active" ${departmentState.status === "active" ? "selected" : ""}>Active</option><option value="inactive" ${departmentState.status === "inactive" ? "selected" : ""}>Inactive</option></select></label>${clearNeeded ? '<button class="action campus-clear" id="campus-clear">Clear filters</button>' : ""}</div>`
      : `<div class="campus-toolbar"><label>Search locations<input id="campus-search" type="search" value="${escapeHtml(locationState.search)}" placeholder="Location or building name"></label><label>Department<select id="campus-department-filter"><option value="all">All Departments</option><option value="unmapped" ${locationState.departmentId === "unmapped" ? "selected" : ""}>Unmapped / Triage</option>${departments.map((department) => `<option value="${department.id}" ${locationState.departmentId === String(department.id) ? "selected" : ""}>${escapeHtml(department.name)}</option>`).join("")}</select></label><label>Status<select id="campus-status"><option value="all">All statuses</option><option value="active" ${locationState.status === "active" ? "selected" : ""}>Active</option><option value="inactive" ${locationState.status === "inactive" ? "selected" : ""}>Inactive</option></select></label>${clearNeeded ? '<button class="action campus-clear" id="campus-clear">Clear filters</button>' : ""}</div>`;
    const departmentTable = departmentRows.length
      ? `<div class="table-wrap campus-table-wrap"><table><thead><tr><th>Department</th><th>Assigned Secretary</th><th>Locations</th><th>Created</th><th>Status</th><th>Actions</th></tr></thead><tbody>${departmentRows.map((department) => {
          const names = department.assigned_secretaries || [];
          const count = locationCounts.get(department.id) || 0;
          return `<tr><td><strong>${escapeHtml(department.name)}</strong>${department.description ? `<small class="campus-description">${escapeHtml(department.description)}</small>` : ""}</td><td>${escapeHtml(names.join(", ") || "Unassigned")}</td><td><button class="campus-count-link" data-filter-department="${department.id}" aria-label="Show ${count} locations for ${escapeHtml(department.name)}">${count}</button></td><td>${department.created_at ? new Date(department.created_at).toLocaleDateString() : "\u2014"}</td><td><span class="account-badge ${department.is_active ? "is-good" : "is-muted"}">${department.is_active ? "Active" : "Inactive"}</span></td><td><button class="action" data-edit-department="${department.id}">Edit</button> <button class="action" data-toggle-department="${department.id}" data-active="${!department.is_active}">${department.is_active ? "Deactivate" : "Activate"}</button></td></tr>`;
        }).join("")}</tbody></table></div>`
      : emptyState("departments", Boolean(clearNeeded));
    const locationTable = locationRows.length
      ? `<div class="table-wrap campus-table-wrap"><table><thead><tr><th>Location</th><th>Building</th><th>Responsible Department</th><th>Created</th><th>Status</th><th>Actions</th></tr></thead><tbody>${locationRows.map((item) => `<tr><td><strong>${escapeHtml(item.name)}</strong>${item.description ? `<small class="campus-description">${escapeHtml(item.description)}</small>` : ""}</td><td>${escapeHtml(item.building_name || "\u2014")}</td><td>${item.department_id == null ? '<span class="campus-unmapped">Unmapped / Triage</span>' : escapeHtml(departments.find((department) => department.id === item.department_id)?.name || "Unmapped")}</td><td>${item.created_at ? new Date(item.created_at).toLocaleDateString() : "\u2014"}</td><td><span class="account-badge ${item.is_active ? "is-good" : "is-muted"}">${item.is_active ? "Active" : "Inactive"}</span></td><td><button class="action" data-edit-location="${item.id}">Edit</button> <button class="action" data-toggle-location="${item.id}" data-active="${!item.is_active}">${item.is_active ? "Deactivate" : "Activate"}</button></td></tr>`).join("")}</tbody></table></div>`
      : emptyState("locations", Boolean(clearNeeded));

    $("main-content").innerHTML = `<div class="account-heading"><div></div><button class="primary" id="campus-add">+ Add ${isDepartments ? "Department" : "Location"}</button></div><div class="account-tabs" role="tablist" aria-label="Campus management"><button class="account-tab ${isDepartments ? "active" : ""}" role="tab" aria-selected="${isDepartments}" data-campus-tab="departments">Departments <span>${departments.length}</span></button><button class="account-tab ${!isDepartments ? "active" : ""}" role="tab" aria-selected="${!isDepartments}" data-campus-tab="locations">Locations <span>${locations.length}</span></button></div>${toolbar}<p class="account-count">${isDepartments ? departmentRows.length : locationRows.length} ${isDepartments ? "departments" : "locations"}</p>${isDepartments ? departmentTable : locationTable}`;
    $("campus-add").onclick = () => openModal(isDepartments ? "department" : "location");
    document.querySelectorAll("[data-campus-tab]").forEach((button) => button.onclick = () => switchTab(button.dataset.campusTab));
    if ($("campus-search")) $("campus-search").oninput = (event) => {
      (isDepartments ? departmentState : locationState).search = event.target.value;
      const cursor = event.target.selectionStart;
      renderTable();
      $("campus-search").focus();
      $("campus-search").setSelectionRange(cursor, cursor);
    };
    if ($("campus-status")) $("campus-status").onchange = (event) => { (isDepartments ? departmentState : locationState).status = event.target.value; renderTable(); };
    if ($("campus-department-filter")) $("campus-department-filter").onchange = (event) => { locationState.departmentId = event.target.value; updateUrl(); renderTable(); };
    if ($("campus-clear")) $("campus-clear").onclick = clearFilters;
    if ($("campus-empty-add")) $("campus-empty-add").onclick = () => openModal(isDepartments ? "department" : "location");
    document.querySelectorAll("[data-filter-department]").forEach((button) => button.onclick = () => { locationState.departmentId = button.dataset.filterDepartment; switchTab("locations"); });
    document.querySelectorAll("[data-edit-department]").forEach((button) => button.onclick = () => openDepartment(Number(button.dataset.editDepartment)));
    document.querySelectorAll("[data-edit-location]").forEach((button) => button.onclick = () => openLocation(Number(button.dataset.editLocation)));
    document.querySelectorAll("[data-toggle-department]").forEach((button) => button.onclick = () => toggle("department", Number(button.dataset.toggleDepartment), button.dataset.active === "true"));
    document.querySelectorAll("[data-toggle-location]").forEach((button) => button.onclick = () => toggle("location", Number(button.dataset.toggleLocation), button.dataset.active === "true"));
  }

  function switchTab(nextTab) {
    tab = nextTab;
    updateUrl();
    renderTable();
  }

  function closeModal() {
    const modal = $("campus-modal");
    if (!modal) return;
    modal.remove();
    document.removeEventListener("keydown", modalKeydown);
    if (returnFocus?.isConnected) returnFocus.focus();
    returnFocus = null;
  }

  function modalKeydown(event) {
    const modal = $("campus-modal");
    if (event.key === "Escape") { closeModal(); return; }
    if (event.key !== "Tab" || !modal) return;
    const controls = [...modal.querySelectorAll("button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])")];
    const first = controls[0], last = controls.at(-1);
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }

  function openModal(kind, record = null) {
    closeModal();
    returnFocus = document.activeElement;
    const editing = Boolean(record);
    const isDepartment = kind === "department";
    const title = `${editing ? "Edit" : "Add"} ${isDepartment ? "Department" : "Location"}`;
    const fields = isDepartment
      ? `<label class="campus-field full">Department name<input name="name" maxlength="150" required value="${escapeHtml(record?.name || "")}" aria-describedby="campus-name-error"><small class="campus-field-error" id="campus-name-error"></small></label><label class="campus-field full">Description<textarea name="description" rows="3">${escapeHtml(record?.description || "")}</textarea></label>`
      : `<label class="campus-field">Location name<input name="name" maxlength="180" required value="${escapeHtml(record?.name || "")}" aria-describedby="campus-name-error"><small class="campus-field-error" id="campus-name-error"></small></label><label class="campus-field">Building name<input name="building_name" maxlength="180" value="${escapeHtml(record?.building_name || "")}"></label><label class="campus-field full">Responsible department<select name="department_id"><option value="">Unmapped / triage</option>${departments.map((department) => `<option value="${department.id}" ${record?.department_id === department.id ? "selected" : ""}>${escapeHtml(department.name)}</option>`).join("")}</select></label><label class="campus-field full">Description<textarea name="description" rows="3">${escapeHtml(record?.description || "")}</textarea></label>`;
    document.body.insertAdjacentHTML("beforeend", `<div class="secretary-modal-backdrop" id="campus-modal"><section class="secretary-modal campus-modal ${isDepartment ? "campus-department-modal" : "campus-location-modal"}" role="dialog" aria-modal="true" aria-labelledby="campus-modal-title"><div class="secretary-modal-heading"><div><p class="eyebrow">CAMPUS MANAGEMENT</p><h2 id="campus-modal-title">${title}</h2></div><button class="secretary-modal-close" type="button" aria-label="Close" data-campus-close>&times;</button></div><form id="campus-form" novalidate><div class="campus-form-grid">${fields}</div><p class="account-form-error hidden" id="campus-api-error" role="alert"></p><footer class="account-modal-footer"><button class="action" type="button" data-campus-close>Cancel</button><button class="primary" id="campus-submit">${editing ? "Save Changes" : `Add ${isDepartment ? "Department" : "Location"}`}</button></footer></form></section></div>`);
    const modal = $("campus-modal"), form = $("campus-form");
    modal.querySelectorAll("[data-campus-close]").forEach((button) => button.onclick = closeModal);
    modal.onclick = (event) => { if (event.target === modal) closeModal(); };
    document.addEventListener("keydown", modalKeydown);
    form.elements.name.focus();
    form.onsubmit = async (event) => {
      event.preventDefault();
      const nameError = $("campus-name-error"), nameInput = form.elements.name;
      nameError.textContent = "";
      if (!nameInput.value.trim()) { nameError.textContent = "Enter a name."; nameInput.setAttribute("aria-invalid", "true"); nameInput.focus(); return; }
      nameInput.removeAttribute("aria-invalid");
      const submit = $("campus-submit"), apiError = $("campus-api-error"), data = Object.fromEntries(new FormData(form));
      data.name = data.name.trim();
      if (isDepartment) data.description = data.description.trim();
      else { data.building_name = data.building_name.trim() || null; data.description = data.description.trim() || null; data.department_id = data.department_id ? Number(data.department_id) : null; }
      submit.disabled = true; submit.textContent = editing ? "Saving…" : "Adding…"; apiError.classList.add("hidden");
      try {
        const endpoint = isDepartment ? "/departments" : "/locations";
        await api(editing ? `${endpoint}/${record.id}` : endpoint, { method: editing ? "PATCH" : "POST", body: data });
        closeModal(); toast(`${isDepartment ? "Department" : "Location"} ${editing ? "updated" : "added"}`);
        await render(tab);
      } catch (error) { apiError.textContent = error.message; apiError.classList.remove("hidden"); submit.disabled = false; submit.textContent = editing ? "Save Changes" : `Add ${isDepartment ? "Department" : "Location"}`; }
    };
  }

  async function toggle(kind, id, active) {
    if (!confirm(`${active ? "Activate" : "Deactivate"} this ${kind}?`)) return;
    try {
      await api(`/${kind === "department" ? "departments" : "locations"}/${id}`, { method: "PATCH", body: { is_active: active } });
      toast(`${kind === "department" ? "Department" : "Location"} ${active ? "activated" : "deactivated"}`);
      await render(tab);
    } catch (error) { showError(`Unable to update ${kind} status`, error.message); }
  }

  function openDepartment(id) {
    const department = departments.find((item) => item.id === id);
    if (department) openModal("department", department);
  }

  function openLocation(id) {
    const location = locations.find((item) => item.id === id);
    if (location) openModal("location", location);
  }

  async function render(requestedTab) {
    const params = new URLSearchParams(location.search);
    tab = requestedTab || (params.get("tab") === "locations" ? "locations" : "departments");
    const departmentFilter = params.get("department_id");
    if (tab === "locations" && departmentFilter && (/^\d+$/.test(departmentFilter) || departmentFilter === "unmapped")) {
      state.locations.departmentId = departmentFilter;
    } else if (!departmentFilter) {
      state.locations.departmentId = "all";
    }
    $("page-title").textContent = "Campus Management";
    $("page-subtitle").textContent = "Manage campus departments and locations.";
    $("main-content").innerHTML = '<div class="empty card campus-loading" role="status">Loading departments and locations\u2026</div>';
    try {
      [departments, locations] = await Promise.all([
        api("/departments?include_inactive=true"),
        api("/locations?include_inactive=true"),
      ]);
      renderTable();
    } catch (error) {
      $("main-content").innerHTML = `<div class="empty card campus-load-error" role="alert"><p>Unable to load campus information: ${escapeHtml(error.message)}</p><button class="action" id="campus-retry">Retry</button></div>`;
      $("campus-retry").onclick = () => render(tab);
    }
  }

  return { render, openDepartment, openLocation, toggleDepartment: (id, active) => toggle("department", id, active), toggleLocation: (id, active) => toggle("location", id, active) };
}
