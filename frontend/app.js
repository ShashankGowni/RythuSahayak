// Uses the globals provided by i18n.js and api.js (loaded first as deferred scripts).
const app = (() => {
  // Explicit globals from i18n.js / api.js (loaded first as deferred scripts).
  const i18n = window.i18n;
  const api = window.api;
  const API_BASE = window.API_BASE;

  const ROOT = document.getElementById("root");
  const navUser = document.getElementById("nav-user");
  const navRole = document.getElementById("nav-role");
  const navLogout = document.getElementById("nav-logout");
  const navGuest = document.getElementById("nav-guest");
  const navLogin = document.getElementById("nav-login");

  let currentUser = null;

  function showAlert(containerId, type, msg) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = `<div class="alert alert-${type}">${escapeHtml(msg)}</div>`;
  }

  function clearAlert(containerId) {
    const el = document.getElementById(containerId);
    if (el) el.innerHTML = "";
  }

  function escapeHtml(text) {
    if (!text) return "";
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // ---------- In-app feedback (no native browser popups) ----------
  function showToast(message, type = "success") {
    const toast = document.createElement("div");
    toast.className = "toast toast-" + type;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => {
      toast.classList.add("hide");
      setTimeout(() => toast.remove(), 300);
    }, 3000);
  }

  function openModal({ title, message, bodyHtml = "", confirmLabel, cancelLabel, danger = false }) {
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "modal-overlay";
      overlay.innerHTML = `
        <div class="modal" role="dialog" aria-modal="true">
          ${title ? `<h3 class="modal-title">${escapeHtml(title)}</h3>` : ""}
          ${message ? `<p class="modal-message">${escapeHtml(message)}</p>` : ""}
          ${bodyHtml}
          <div class="modal-actions">
            <button type="button" class="btn btn-outline" data-modal="cancel">${escapeHtml(cancelLabel || i18n.t("common.cancel"))}</button>
            <button type="button" class="btn ${danger ? "btn-danger" : "btn-primary"}" data-modal="ok">${escapeHtml(confirmLabel || i18n.t("common.confirm"))}</button>
          </div>
        </div>`;
      document.body.appendChild(overlay);
      const input = overlay.querySelector("[data-modal-input]");
      if (input) input.focus();
      const close = (value) => {
        overlay.remove();
        resolve(value);
      };
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay || e.target.closest("[data-modal='cancel']")) close(null);
        else if (e.target.closest("[data-modal='ok']")) close(input ? input.value.trim() : true);
      });
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") close(null);
        if (e.key === "Enter" && e.target.tagName !== "TEXTAREA") close(input ? input.value.trim() : true);
      });
    });
  }

  const showConfirm = (message, opts = {}) => openModal({ message, ...opts });
  const showPrompt = (message, opts = {}) =>
    openModal({
      message,
      bodyHtml: `<textarea class="form-input" data-modal-input rows="3"></textarea>`,
      ...opts,
    });

  function passwordInput(name, extra = "") {
    return `<div class="password-wrap">
      <input type="password" name="${name}" class="form-input" ${extra} required />
      <button type="button" class="password-toggle" data-action="toggle-password"
        aria-label="${i18n.t("common.showPassword")}" title="${i18n.t("common.showPassword")}">
        <svg class="eye-open" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12Z"/><circle cx="12" cy="12" r="3"/></svg>
        <svg class="eye-off" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-7 0-11-7-11-7a20.8 20.8 0 0 1 5.06-5.94"/><path d="M9.9 4.24A10.94 10.94 0 0 1 12 5c7 0 11 7 11 7a20.8 20.8 0 0 1-3.16 4.19"/><path d="m1 1 22 22"/><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/></svg>
      </button>
    </div>`;
  }

  function formatDate(value) {
    if (!value) return "";
    const d = new Date(value);
    return isNaN(d.getTime()) ? String(value) : d.toLocaleString();
  }

  function badgeFor(status) {
    const cls = "badge badge-" + status.toLowerCase();
    return `<span class="${cls}">${i18n.t("status." + status)}</span>`;
  }

  function priorityReason(status) {
    return i18n.t("priority." + status);
  }

  // Minimal, safe Markdown renderer for AI output (HTML is escaped first).
  function inlineMd(text) {
    return text
      .replace(/&lt;br\s*\/?&gt;/gi, "<br>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*([^*]+)\*/g, "<em>$1</em>");
  }

  function renderMarkdown(md) {
    const lines = escapeHtml(md || "").split(/\r?\n/);
    let html = "";
    let inTable = false;
    let inList = false;
    const closeList = () => { if (inList) { html += "</ul>"; inList = false; } };
    const closeTable = () => { if (inTable) { html += "</tbody></table>"; inTable = false; } };
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) { closeList(); closeTable(); continue; }
      if (/^\|?[\s:|-]+\|[\s:|-]*$/.test(line) && line.includes("|")) continue;
      if (line.startsWith("|") && line.endsWith("|")) {
        const cells = line.slice(1, -1).split("|").map((c) => c.trim());
        if (!inTable) {
          closeList();
          html += "<table class='ai-table'><thead><tr>" + cells.map((c) => `<th>${inlineMd(c)}</th>`).join("") + "</tr></thead><tbody>";
          inTable = true;
        } else {
          html += "<tr>" + cells.map((c) => `<td>${inlineMd(c)}</td>`).join("") + "</tr>";
        }
        continue;
      }
      closeTable();
      if (/^#{1,6}\s/.test(line)) {
        closeList();
        const level = Math.min(line.match(/^#+/)[0].length + 2, 6);
        html += `<h${level}>${inlineMd(line.replace(/^#+\s*/, ""))}</h${level}>`;
      } else if (/^[-*•]\s+/.test(line)) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += `<li>${inlineMd(line.replace(/^[-*•]\s+/, ""))}</li>`;
      } else if (/^\d+[.)]\s+/.test(line)) {
        if (!inList) { html += "<ul class='numbered'>"; inList = true; }
        html += `<li>${inlineMd(line.replace(/^\d+[.)]\s+/, ""))}</li>`;
      } else if (/^---+$/.test(line)) {
        closeList();
        html += "<hr>";
      } else {
        closeList();
        html += `<p>${inlineMd(line)}</p>`;
      }
    }
    closeList();
    closeTable();
    return html;
  }

  function renderTimeline(status) {
    const steps = [
      { key: "SUBMITTED", role: "FARMER" },
      { key: "VERIFIED", role: "FIELD_OFFICER" },
      { key: "APPROVED", role: "AGRICULTURE_OFFICER" },
      { key: "COMPLETED", role: "ADMIN" },
    ];
    const terminal = status === "RETURNED" || status === "REJECTED";
    const currentIndex = steps.findIndex((s) => s.key === status);
    const items = steps.map((s, i) => {
      let state = "pending";
      if (!terminal) state = i < currentIndex ? "done" : i === currentIndex ? "current" : "pending";
      else if (i === 0) state = "done";
      return `<div class="timeline-step ${state}">
        <div class="timeline-dot">${i + 1}</div>
        <div class="timeline-text">
          <div class="timeline-label">${i18n.t("status." + s.key)}</div>
          <div class="timeline-role">${i18n.t("role." + s.role)}</div>
        </div>
      </div>`;
    }).join("");
    const terminalNote = terminal
      ? `<div class="alert ${status === "RETURNED" ? "alert-warn" : "alert-error"} mt-2">
           ${status === "RETURNED" ? i18n.t("app.returnedNotice") : i18n.t("status.REJECTED")}
         </div>`
      : "";
    return `<div class="timeline">${items}</div>${terminalNote}`;
  }

  function setAuth(user) {
    currentUser = user;
    const navApps = document.getElementById("nav-apps-link");
    const navProfile = document.getElementById("nav-profile-link");
    const adminDrop = document.getElementById("admin-dropdown");
    const navLoginBtn = document.getElementById("nav-login");
    const navLogoutMobile = document.getElementById("nav-logout-mobile");
    const navDashMobile = document.getElementById("nav-dashboard-mobile");
    if (user) {
      navUser.textContent = escapeHtml(user.full_name);
      navRole.textContent = "(" + i18n.t("role." + user.role) + ")";
      navRole.className = "role-chip";
      navGuest.classList.add("hidden");
      navLogout.classList.remove("hidden");
      if (navLoginBtn) navLoginBtn.classList.add("hidden");
      if (navLogoutMobile) navLogoutMobile.classList.remove("hidden");
      if (navDashMobile) navDashMobile.classList.remove("hidden");
      if (navApps) navApps.classList.remove("hidden");
      if (navProfile) navProfile.classList.remove("hidden");
      if (adminDrop) adminDrop.classList.toggle("hidden", user.role !== "ADMIN");
    } else {
      if (navGuest) navGuest.classList.remove("hidden");
      navLogout.classList.add("hidden");
      if (navLoginBtn) navLoginBtn.classList.remove("hidden");
      if (navLogoutMobile) navLogoutMobile.classList.add("hidden");
      if (navDashMobile) navDashMobile.classList.add("hidden");
      if (navApps) navApps.classList.add("hidden");
      if (navProfile) navProfile.classList.add("hidden");
      if (adminDrop) adminDrop.classList.add("hidden");
    }
  }

  async function handleLogout() {
    api.setToken(null);
    currentUser = null;
    navGuest.classList.remove("hidden");
    navLogout.classList.add("hidden");
    const navLoginBtn = document.getElementById("nav-login");
    const navLogoutMobile = document.getElementById("nav-logout-mobile");
    const navDashMobile = document.getElementById("nav-dashboard-mobile");
    const navProfile = document.getElementById("nav-profile-link");
    if (navProfile) navProfile.classList.add("hidden");
    if (navLoginBtn) navLoginBtn.classList.remove("hidden");
    if (navLogoutMobile) navLogoutMobile.classList.add("hidden");
    if (navDashMobile) navDashMobile.classList.add("hidden");
    window.location.hash = "#/login";
    render();
  }

  // ---------- Views ----------

  function renderLogin() {
    ROOT.innerHTML = `
      <div class="card" style="max-width:400px;margin:2rem auto;padding:1.5rem;">
        <h2>${i18n.t("login.title")}</h2>
        <div id="login-alert"></div>
        <form id="login-form" data-form="login">
          <div class="form-group">
            <label>${i18n.t("login.email")}</label>
            <input type="email" name="email" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("login.password")}</label>
            ${passwordInput("password")}
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary w-full">${i18n.t("login.submit")}</button>
          </div>
          <p class="mt-2 text-center" style="font-size:0.9rem;">
            ${i18n.t("login.noAccount")} <a href="#/register">${i18n.t("nav.register")}</a>
          </p>
          <p class="text-center" style="font-size:0.9rem;">
            <a href="#/forgot-password">${i18n.t("auth.forgotPassword")}</a>
          </p>
        </form>
      </div>
    `;
  }

  function renderForgotPassword() {
    ROOT.innerHTML = `
      <div class="card auth-card">
        <h2>${i18n.t("auth.forgotTitle")}</h2>
        <p class="muted">${i18n.t("auth.forgotHint")}</p>
        <div id="forgot-alert"></div>
        <div id="forgot-dev"></div>
        <form data-form="forgot-password">
          <div class="form-group">
            <label>${i18n.t("login.email")}</label>
            <input type="email" name="email" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary w-full">${i18n.t("auth.sendResetLink")}</button>
          </div>
        </form>
        <p class="mt-2 text-center"><a href="#/login">${i18n.t("auth.backToLogin")}</a></p>
      </div>
    `;
  }

  function renderResetPassword(token) {
    if (!token) {
      ROOT.innerHTML = `<div class="alert alert-error">${i18n.t("auth.invalidLink")}</div>`;
      return;
    }
    ROOT.innerHTML = `
      <div class="card auth-card">
        <h2>${i18n.t("auth.resetTitle")}</h2>
        <div id="reset-alert"></div>
        <form data-form="reset-password" data-token="${escapeHtml(token)}">
          <div class="form-group">
            <label>${i18n.t("auth.newPassword")}</label>
            ${passwordInput("new_password")}
            <p class="file-upload-hint">${i18n.t("auth.passwordHint")}</p>
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("register.confirmPassword")}</label>
            ${passwordInput("confirm_password")}
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary w-full">${i18n.t("auth.resetPassword")}</button>
          </div>
        </form>
        <p class="mt-2 text-center"><a href="#/login">${i18n.t("auth.backToLogin")}</a></p>
      </div>
    `;
  }

  async function renderVerifyEmail(token) {
    ROOT.innerHTML = `<div class="card auth-card"><div class="spinner"></div> ${i18n.t("common.loading")}</div>`;
    let ok = false;
    let message = i18n.t("auth.invalidLink");
    try {
      if (token) {
        const res = await api.post("/auth/verify-email", { token });
        ok = true;
        message = res.message;
      }
    } catch (err) {
      message = err.message || i18n.t("auth.invalidLink");
    }
    ROOT.innerHTML = `
      <div class="card auth-card">
        <h2>${i18n.t("auth.verifyTitle")}</h2>
        <div class="alert ${ok ? "alert-success" : "alert-error"}">${escapeHtml(message)}</div>
        <p class="text-center"><a href="#/login">${i18n.t("auth.backToLogin")}</a></p>
      </div>
    `;
  }

  async function renderProfile() {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    let me;
    try {
      me = await api.get("/auth/me");
      setAuth(me);
    } catch (err) {
      ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      return;
    }
    const verified = (ok) =>
      `<span class="badge ${ok ? "badge-verified" : "badge-returned"}">${ok ? i18n.t("auth.verified") : i18n.t("auth.notVerified")}</span>`;
    ROOT.innerHTML = `
      <div class="page">
        <div id="profile-alert"></div>
        <div class="card">
          <h2>${i18n.t("profile.title")}</h2>
          <div class="detail-meta">
            <div><span class="muted">${i18n.t("register.fullName")}</span><strong>${escapeHtml(me.full_name)}</strong></div>
            <div><span class="muted">${i18n.t("login.email")}</span><strong>${escapeHtml(me.email)}</strong> ${verified(me.email_verified)}</div>
            <div><span class="muted">${i18n.t("admin.users.role")}</span><strong>${i18n.t("role." + me.role)}</strong></div>
          </div>
          ${!me.email_verified ? `<div class="mt-2"><button class="btn btn-outline btn-sm" data-action="resend-verification">${i18n.t("auth.resendVerification")}</button></div>` : ""}
          <div id="profile-dev-token" class="mt-2"></div>
        </div>

        <div class="card mt-2">
          <h3>${i18n.t("auth.phone")} ${me.phone_number ? verified(me.phone_verified) : ""}</h3>
          ${me.phone_number ? `<p class="muted">${escapeHtml(me.phone_number)}</p>` : `<p class="muted">${i18n.t("auth.noPhone")}</p>`}
          <div id="phone-alert"></div>
          <form data-form="profile-phone">
            <div class="form-group">
              <label>${i18n.t("auth.phone")}</label>
              <input type="tel" name="phone_number" class="form-input" placeholder="+91 98765 43210" value="${escapeHtml(me.phone_number || "")}" required />
            </div>
            <div class="form-group mt-2">
              <button type="submit" class="btn btn-primary">${i18n.t("auth.sendOtp")}</button>
            </div>
          </form>
          <div id="dev-otp-box" class="mt-2"></div>
          <form data-form="profile-otp">
            <div class="form-group mt-2">
              <label>${i18n.t("auth.otp")}</label>
              <input type="text" name="otp" inputmode="numeric" maxlength="6" class="form-input" required />
            </div>
            <div class="form-group mt-2">
              <button type="submit" class="btn btn-outline">${i18n.t("auth.verifyOtp")}</button>
            </div>
          </form>
        </div>

        ${me.role === "FARMER" ? renderOfficerAccess(me) : ""}
      </div>
    `;
  }

  function renderOfficerAccess(me) {
    const status = me.officer_request_status || "NONE";
    const badge =
      status === "PENDING"
        ? `<span class="badge badge-approved">${i18n.t("officer.pending")}</span>`
        : status === "APPROVED"
        ? `<span class="badge badge-verified">${i18n.t("officer.approved")}</span>`
        : status === "REJECTED"
        ? `<span class="badge badge-rejected">${i18n.t("officer.rejected")}</span>`
        : "";

    let body = "";
    if (status === "PENDING") {
      body = `<div class="alert alert-warn">${i18n.t("officer.pendingHint")}</div>`;
    } else if (status === "APPROVED") {
      body = `<div class="alert alert-success">${i18n.t("officer.approvedHint")}</div>`;
    } else {
      body = `
        ${status === "REJECTED" && me.officer_request_note ? `<div class="alert alert-error">${escapeHtml(me.officer_request_note)}</div>` : ""}
        <p class="muted">${i18n.t("officer.hint")}</p>
        <div id="officer-alert"></div>
        <form data-form="officer-request">
          <div class="form-group">
            <label>${i18n.t("officer.requestedRole")}</label>
            <select name="requested_role" class="form-input">
              <option value="FIELD_OFFICER">${i18n.t("role.FIELD_OFFICER")}</option>
              <option value="AGRICULTURE_OFFICER">${i18n.t("role.AGRICULTURE_OFFICER")}</option>
            </select>
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("officer.employeeId")}</label>
            <input type="text" name="employee_id" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("officer.department")}</label>
            <input type="text" name="department" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary">${i18n.t("officer.submit")}</button>
          </div>
        </form>`;
    }

    return `
      <div class="card mt-2">
        <div class="section-head">
          <h3>${i18n.t("officer.title")}</h3>
          ${badge}
        </div>
        <p class="muted">${i18n.t("officer.email")}: <strong>${escapeHtml(me.email)}</strong> ${me.email_verified ? "" : `(${i18n.t("auth.notVerified")})`}</p>
        ${body}
      </div>
    `;
  }

  function renderRegister() {
    ROOT.innerHTML = `
      <div class="card" style="max-width:400px;margin:2rem auto;padding:1.5rem;">
        <h2>${i18n.t("register.title")}</h2>
        <div id="register-alert"></div>
        <form id="register-form" data-form="register">
          <div class="form-group">
            <label>${i18n.t("register.fullName")}</label>
            <input type="text" name="full_name" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("login.email")}</label>
            <input type="email" name="email" class="form-input" required />
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("login.password")}</label>
            ${passwordInput("password")}
            <p class="file-upload-hint">${i18n.t("auth.passwordHint")}</p>
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("register.confirmPassword")}</label>
            ${passwordInput("confirm_password")}
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("register.phone")}</label>
            <input type="tel" name="phone_number" class="form-input" placeholder="+91 98765 43210" required />
            <p class="file-upload-hint">${i18n.t("register.phoneHint")}</p>
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary w-full">${i18n.t("register.submit")}</button>
          </div>
          <p class="mt-2 text-center" style="font-size:0.9rem;">
            ${i18n.t("register.haveAccount")} <a href="#/login">${i18n.t("nav.login")}</a>
          </p>
        </form>
      </div>
    `;
  }

  async function renderDashboard() {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    const role = currentUser.role;
    let statsHtml = "";
    let listHtml = "";
    let actionsHtml = "";
    let priorityHtml = "";
    let attentionBanner = "";
    let filteredCount = 0;

    try {
      const dash = await api.get("/dashboard");
      const c = dash.counts || {};

      const kpi = (labelKey, value, accent) => `
        <div class="kpi ${accent}">
          <span class="kpi-dot"></span>
          <div class="kpi-body">
            <div class="kpi-value">${value || 0}</div>
            <div class="kpi-label">${i18n.t(labelKey)}</div>
          </div>
        </div>`;

      statsHtml = `
        <div class="kpi-row">
          ${kpi("dashboard.totalApplications", c.total, "kpi-gray")}
          ${kpi("dashboard.pendingVerification", c.submitted, "kpi-indigo")}
          ${kpi("dashboard.pendingApproval", c.verified, "kpi-green")}
          ${kpi("dashboard.pendingDistribution", c.approved, "kpi-amber")}
          ${kpi("dashboard.returned", c.returned, "kpi-orange")}
          ${kpi("dashboard.completed", c.completed, "kpi-blue")}
          ${kpi("dashboard.rejected", c.rejected, "kpi-red")}
        </div>
      `;

      const actionableCount = dash.requires_attention || 0;
      if (actionableCount > 0) {
        attentionBanner = `
          <div class="attention-banner">
            <div><strong>${actionableCount}</strong> ${i18n.t("dashboard.needActionNow")}</div>
            <a href="#priority-queue" class="btn btn-sm btn-primary">${i18n.t("dashboard.reviewNow")}</a>
          </div>`;
      }

      const apps = await api.get("/applications", { limit: 100 });
      let filtered = apps;
      if (role === "FARMER") filtered = apps.filter(a => a.farmer_id === currentUser.id);
      filteredCount = filtered.length;

      const rows = filtered.map(a => {
        const canAct =
          (role === "FIELD_OFFICER" && a.status === "SUBMITTED") ||
          (role === "AGRICULTURE_OFFICER" && a.status === "VERIFIED") ||
          (role === "ADMIN" && a.status === "APPROVED") ||
          (role === "FARMER" && a.status === "RETURNED");
        const actionButtons = `<a href="#/application/${a.id}" class="btn btn-sm ${canAct ? "btn-primary" : "btn-outline"}">${canAct ? i18n.t("common.act") : i18n.t("common.view")}</a>`;
        const searchText = `${a.farmer_name} ${a.village} ${a.district} ${a.seed_type} ${a.status}`.toLowerCase();

        return `<tr data-status="${a.status}" data-search="${escapeHtml(searchText)}">
          <td><a href="#/application/${a.id}" class="strong-link">${escapeHtml(a.farmer_name)}</a></td>
          <td>${escapeHtml(a.village)}, ${escapeHtml(a.district)}</td>
          <td>${escapeHtml(a.seed_type)}</td>
          <td class="num">${a.quantity}</td>
          <td>${badgeFor(a.status)}</td>
          <td class="actions-col">${actionButtons}</td>
        </tr>`;
      }).join("");

      if (filtered.length === 0) {
        listHtml = `<div class="empty-state">${i18n.t("app.noData")}</div>`;
      } else {
        listHtml = `
          <div class="table-wrap">
            <table class="table table-apps" id="app-table">
              <thead><tr>
                <th>${i18n.t("app.form.farmerName")}</th>
                <th>${i18n.t("common.location")}</th>
                <th>${i18n.t("app.form.seedType")}</th>
                <th class="num">${i18n.t("app.form.quantity")}</th>
                <th>${i18n.t("app.status")}</th>
                <th class="actions-col">${i18n.t("app.actions")}</th>
              </tr></thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
        `;
      }

      const prio = dash.priority_applications || [];
      if (prio.length) {
        priorityHtml = `
          <div class="card mt-2" id="priority-queue">
            <div class="section-head">
              <h3>${i18n.t("dashboard.priority")}</h3>
              <span class="muted">${i18n.t("dashboard.priorityHint")}</span>
            </div>
            <div class="task-list">
              ${prio.map(p => `
                <a class="task ${p.needs_my_action ? "task-urgent" : ""}" href="#/application/${p.id}">
                  <span class="task-bar"></span>
                  <span class="task-main">
                    <span class="task-title">${escapeHtml(p.farmer_name)}</span>
                    <span class="task-sub">${escapeHtml(priorityReason(p.status))}</span>
                  </span>
                  <span class="task-meta">
                    ${p.needs_my_action ? `<span class="badge badge-returned">${i18n.t("dashboard.needsAction")}</span>` : ""}
                    ${badgeFor(p.status)}
                    <span class="age-chip">${p.age_days} ${i18n.t("dashboard.days")}</span>
                    <span class="task-arrow">›</span>
                  </span>
                </a>`).join("")}
            </div>
          </div>
        `;
      }

      if (role === "FARMER") {
        actionsHtml = `<a href="#/application/create" class="btn btn-primary">+ ${i18n.t("app.createApplication")}</a>`;
      } else if (role === "FIELD_OFFICER") {
        actionsHtml = `<a href="#/application/create" class="btn btn-primary">+ ${i18n.t("app.createOnBehalf")}</a>`;
      }

    } catch (err) {
      listHtml = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }

    const statusFilters = ["all", "SUBMITTED", "VERIFIED", "APPROVED", "RETURNED", "COMPLETED", "REJECTED"];

    ROOT.innerHTML = `
      <div class="dash">
        <header class="dash-head">
          <div>
            <div class="muted">${i18n.t("dashboard.welcome")}</div>
            <h1>${escapeHtml(currentUser.full_name)}</h1>
            <div class="dash-sub"><span class="role-chip">${i18n.t("role." + role)}</span></div>
          </div>
          <div class="dash-actions">${actionsHtml}</div>
        </header>

        ${attentionBanner}
        ${statsHtml}
        ${priorityHtml}

        <div class="card mt-2">
          <div class="section-head">
            <h3>${i18n.t("nav.applications")}</h3>
            <span class="muted">${filteredCount}</span>
          </div>
          ${filteredCount ? `
            <div class="filter-bar">
              <input id="app-search" class="form-input search-input" placeholder="${i18n.t("dashboard.search")}" />
              <div class="chips">
                ${statusFilters.map((s, i) => `<button class="chip ${i === 0 ? "active" : ""}" data-filter="${s}">${s === "all" ? i18n.t("dashboard.all") : i18n.t("status." + s)}</button>`).join("")}
              </div>
            </div>` : ""}
          ${listHtml}
        </div>
      </div>
    `;
  }

  function applyAppFilters() {
    const table = document.getElementById("app-table");
    if (!table || !table.querySelectorAll) return;
    const searchEl = document.getElementById("app-search");
    const search = ((searchEl && searchEl.value) || "").toLowerCase().trim();
    const activeChip = document.querySelector ? document.querySelector(".chip.active") : null;
    const filter = activeChip ? activeChip.dataset.filter : "all";
    table.querySelectorAll("tbody tr").forEach((row) => {
      const matchesFilter = filter === "all" || row.dataset.status === filter;
      const matchesSearch = !search || (row.dataset.search || "").includes(search);
      row.style.display = matchesFilter && matchesSearch ? "" : "none";
    });
  }

  async function renderApplicationCreate() {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    const isOfficer = currentUser.role === "FIELD_OFFICER";
    if (!isOfficer && currentUser.role !== "FARMER") { window.location.hash = "#/dashboard"; return; }

    // The field officer registers the farmer on the spot (no picker); farmers fill their own name.
    const farmerField = isOfficer
      ? `<div class="form-field span-2">
           <label>${i18n.t("app.form.farmerName")}</label>
           <input type="text" name="farmer_name" class="form-input" required />
           <p class="file-upload-hint">${i18n.t("app.assistedMode")}</p>
         </div>
         <div class="form-field">
           <label>${i18n.t("app.form.farmerPhone")}</label>
           <input type="tel" name="farmer_phone" class="form-input" placeholder="+91 98765 43210" />
         </div>
         <div class="form-field">
           <label>${i18n.t("app.form.farmerEmail")}</label>
           <input type="email" name="farmer_email" class="form-input" placeholder="optional" />
         </div>`
      : `<div class="form-field span-2">
           <label>${i18n.t("app.form.farmerName")}</label>
           <input type="text" name="farmer_name" class="form-input" value="${escapeHtml(currentUser.full_name)}" required />
         </div>`;

    ROOT.innerHTML = `
      <div class="card form-card">
        <h2>${i18n.t("app.createApplication")}</h2>
        <div id="app-create-alert"></div>
        <form id="app-create-form" data-form="app-create">
          <div class="form-grid">
            ${farmerField}
            <div class="form-field">
              <label>${i18n.t("app.form.village")}</label>
              <input type="text" name="village" class="form-input" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.district")}</label>
              <input type="text" name="district" class="form-input" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.seedType")}</label>
              <input type="text" name="seed_type" class="form-input" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.quantity")}</label>
              <input type="number" name="quantity" class="form-input" value="1" min="1" required />
            </div>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-primary">${i18n.t("app.form.submit")}</button>
            <a href="#/dashboard" class="btn btn-outline">${i18n.t("common.cancel")}</a>
          </div>
        </form>
      </div>
    `;
  }

  async function renderApplicationDetail(id) {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    let appData, docs, history;
    try {
      appData = await api.get("/applications/" + id);
      const isOwner = currentUser.role === "FARMER" && appData.farmer_id === currentUser.id;
      const isOfficer = ["FIELD_OFFICER", "AGRICULTURE_OFFICER", "ADMIN"].includes(currentUser.role);
      if (!isOfficer && !isOwner) {
        ROOT.innerHTML = `<div class="alert alert-error">${i18n.t("common.notAuthorized")}</div>`;
        return;
      }
      docs = await api.get("/documents/application/" + id);
      try { history = await api.get("/applications/" + id + "/history"); } catch (e) { history = []; }
    } catch (err) {
      ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      return;
    }

    const role = currentUser.role;
    const s = appData.status;
    const officerCanUpload =
      role === "FIELD_OFFICER" &&
      ["SUBMITTED", "VERIFIED", "APPROVED", "RETURNED"].includes(s);
    let statusActions = "";

    if (role === "FIELD_OFFICER" && s === "SUBMITTED") {
      statusActions = `
        <div class="form-group mt-2">
          <label>${i18n.t("app.status")}</label>
          <select id="new-status" class="form-input">
            <option value="VERIFIED">${i18n.t("status.VERIFIED")}</option>
            <option value="RETURNED">${i18n.t("status.RETURNED")}</option>
            <option value="REJECTED">${i18n.t("status.REJECTED")}</option>
          </select>
        </div>
        <div class="form-group mt-2">
          <label>${i18n.t("common.returnReasonRequired")} / ${i18n.t("common.rejectReason")}</label>
          <textarea id="remarks" class="form-input" rows="2"></textarea>
        </div>
        <div class="mt-2 flex gap-2">
          <button class="btn btn-primary" data-action="submit-status" data-app-id="${id}">${i18n.t("common.save")}</button>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
        </div>
      `;
    } else if (role === "AGRICULTURE_OFFICER" && s === "VERIFIED") {
      statusActions = `
        <div class="form-group mt-2">
          <label>${i18n.t("app.status")}</label>
          <select id="new-status" class="form-input">
            <option value="APPROVED">${i18n.t("status.APPROVED")}</option>
            <option value="RETURNED">${i18n.t("status.RETURNED")}</option>
            <option value="REJECTED">${i18n.t("status.REJECTED")}</option>
          </select>
        </div>
        <div class="form-group mt-2">
          <label>${i18n.t("common.returnReasonRequired")} / ${i18n.t("common.rejectReason")}</label>
          <textarea id="remarks" class="form-input" rows="2"></textarea>
        </div>
        <div class="mt-2 flex gap-2">
          <button class="btn btn-primary" data-action="submit-status" data-app-id="${id}">${i18n.t("common.save")}</button>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
        </div>
      `;
    } else if (role === "ADMIN" && s === "APPROVED") {
      statusActions = `
        <div class="form-group mt-2">
          <label>${i18n.t("app.status")}</label>
          <select id="new-status" class="form-input">
            <option value="COMPLETED">${i18n.t("status.COMPLETED")}</option>
            <option value="RETURNED">${i18n.t("status.RETURNED")}</option>
            <option value="REJECTED">${i18n.t("status.REJECTED")}</option>
          </select>
        </div>
        <div class="form-group mt-2">
          <label>${i18n.t("common.returnReasonRequired")} / ${i18n.t("common.rejectReason")}</label>
          <textarea id="remarks" class="form-input" rows="2"></textarea>
        </div>
        <div class="mt-2 flex gap-2">
          <button class="btn btn-primary" data-action="submit-status" data-app-id="${id}">${i18n.t("common.save")}</button>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
        </div>
      `;
    } else if (role === "ADMIN" && s === "REJECTED") {
      statusActions = `
        <div class="form-group mt-2">
          <label>${i18n.t("app.reopen")}</label>
          <select id="new-status" class="form-input">
            <option value="SUBMITTED">${i18n.t("status.SUBMITTED")}</option>
          </select>
        </div>
        <div class="form-group mt-2">
          <label>${i18n.t("app.reopenReason")}</label>
          <textarea id="remarks" class="form-input" rows="2"></textarea>
        </div>
        <div class="mt-2 flex gap-2">
          <button class="btn btn-primary" data-action="submit-status" data-app-id="${id}">${i18n.t("app.reopen")}</button>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
        </div>
      `;
    } else if (role === "FARMER" && s === "SUBMITTED") {
      statusActions = `
        <div class="mt-2 flex gap-2">
          <a href="#/documents/${id}" class="btn btn-primary">${i18n.t("app.documents.upload")}</a>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
        </div>
      `;
    } else if (role === "FARMER" && s === "RETURNED") {
      statusActions = `
        <div class="alert alert-error">${i18n.t("app.returnedNotice")}</div>
        ${appData.return_reason ? `<p><strong>${i18n.t("app.returnReason")}:</strong> ${escapeHtml(appData.return_reason)}</p>` : ""}
        <div class="mt-2 flex gap-2" style="flex-wrap:wrap;">
          <a href="#/application/edit/${id}" class="btn btn-primary">${i18n.t("app.editAndResubmit")}</a>
          <a href="#/documents/${id}" class="btn btn-outline">${i18n.t("app.documents.upload")}</a>
          <button class="btn btn-outline" data-action="get-advice" data-app-id="${id}">${i18n.t("ai.getAdvice")}</button>
          <button class="btn btn-outline" data-action="resubmit" data-app-id="${id}">${i18n.t("app.resubmit")}</button>
        </div>
      `;
    }

    const docRows = docs.map(d => {
      const ai = d.ai_status
        ? `<details class="ai-details">
             <summary>
               <span class="badge ${d.ai_status === "PROCESSED" ? "badge-verified" : "badge-returned"}">${escapeHtml(d.ai_status)}</span>
               <span class="muted">${d.ai_confidence !== null ? d.ai_confidence + "%" : "n/a"} &middot; ${i18n.t("ai.advisory")}</span>
             </summary>
             <div class="ai-output">${renderMarkdown(d.ai_remarks || "")}</div>
           </details>`
        : "";
      return `<tr>
        <td>${escapeHtml(d.original_filename)}</td>
        <td>${escapeHtml(d.document_type)}</td>
        <td>${(d.file_size / 1024).toFixed(1)} KB</td>
        <td><button class="btn btn-sm btn-outline" data-action="download-doc" data-doc-id="${d.id}">${i18n.t("app.documents.download")}</button></td>
        <td>${ai}</td>
      </tr>`;
    }).join("");

    const historyRows = (history || []).map(h => {
      const labels = {
        CREATE: i18n.t("history.CREATE"),
        UPDATE: i18n.t("history.UPDATE"),
        STATUS_CHANGE: i18n.t("history.STATUS_CHANGE"),
        RESUBMIT: i18n.t("history.RESUBMIT"),
        DOCUMENT_UPLOAD: i18n.t("history.DOCUMENT_UPLOAD"),
      };
      let detail = labels[h.action] || h.action;
      try {
        const nv = h.new_values ? JSON.parse(h.new_values) : null;
        if (nv) {
          if (nv.status) detail += " → " + i18n.t("status." + nv.status);
          if (nv.return_reason) detail += " (" + nv.return_reason + ")";
          if (nv.remarks) detail += " (" + nv.remarks + ")";
          if (nv.filename) detail += ": " + nv.filename;
        }
      } catch (e) {}
      return `<tr>
        <td>${escapeHtml(detail)}</td>
        <td>${escapeHtml(h.user_name || (h.user_id !== null ? i18n.t("common.user") + " #" + h.user_id : i18n.t("common.system"))) }</td>
        <td>${escapeHtml(formatDate(h.created_at))}</td>
      </tr>`;
    }).join("");

    const stageInfo = {
      SUBMITTED: "app.waitingField",
      VERIFIED: "app.waitingAgri",
      APPROVED: "app.waitingAdmin",
      RETURNED: "app.waitingFarmer",
      COMPLETED: "app.closedCompleted",
      REJECTED: "app.closedRejected",
    }[s];
    const approvedMistakeNote =
      s === "APPROVED" && role === "AGRICULTURE_OFFICER"
        ? `<p class="stage-note warn">${i18n.t("app.approvedByMistake")}</p>`
        : "";

    ROOT.innerHTML = `
      <div class="page">
        <div id="detail-alert"></div>

        <div class="card detail-head">
          <div class="detail-title">
            <div>
              <div class="muted">Application #${appData.id}</div>
              <h2>${escapeHtml(appData.farmer_name)}</h2>
              <div class="muted">${escapeHtml(appData.village)}, ${escapeHtml(appData.district)}</div>
            </div>
            ${badgeFor(appData.status)}
          </div>
          <div class="detail-meta">
            <div><span class="muted">${i18n.t("app.form.seedType")}</span><strong>${escapeHtml(appData.seed_type)}</strong></div>
            <div><span class="muted">${i18n.t("app.form.quantity")}</span><strong>${appData.quantity}</strong></div>
            <div><span class="muted">${i18n.t("admin.audit.time")}</span><strong>${escapeHtml(formatDate(appData.created_at))}</strong></div>
          </div>
          ${renderTimeline(appData.status)}
          ${stageInfo ? `<p class="stage-note">${i18n.t(stageInfo)}</p>` : ""}
          ${approvedMistakeNote}
          ${appData.remarks ? `<p class="remarks"><strong>${i18n.t("app.remarks")}:</strong> ${escapeHtml(appData.remarks)}</p>` : ""}
          ${appData.return_reason ? `<p class="remarks"><strong>${i18n.t("app.returnReason")}:</strong> ${escapeHtml(appData.return_reason)}</p>` : ""}
        </div>

        ${statusActions ? `<div class="card mt-2 action-card"><h3>${i18n.t("app.actions")}</h3>${statusActions}</div>` : ""}

        <div id="ai-advice-box"></div>

        <div class="card mt-2">
          <div class="section-head">
            <h3>${i18n.t("nav.documents")}</h3>
            ${officerCanUpload ? `<span class="flex gap-2">
              <a class="btn btn-sm btn-outline" href="#/documents/${appData.id}">${i18n.t("app.documents.upload")}</a>
              ${["SUBMITTED", "RETURNED"].includes(s) ? `<a class="btn btn-sm btn-outline" href="#/application/edit/${appData.id}">${i18n.t("app.editDetails")}</a>` : ""}
            </span>` : ""}
          </div>
          ${docs.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>${i18n.t("doc.file")}</th><th>${i18n.t("doc.type")}</th><th>${i18n.t("doc.size")}</th><th></th><th>${i18n.t("doc.ai")}</th></tr></thead><tbody>${docRows}</tbody></table></div>` : `<div class="empty-state">${i18n.t("app.noData")}</div>`}
        </div>

        <div class="card mt-2">
          <h3>${i18n.t("app.history.title")}</h3>
          ${(history && history.length) ? `<div class="table-wrap"><table class="table"><thead><tr><th>${i18n.t("admin.audit.action")}</th><th>${i18n.t("admin.audit.user")}</th><th>${i18n.t("admin.audit.time")}</th></tr></thead><tbody>${historyRows}</tbody></table></div>` : `<div class="empty-state">${i18n.t("app.history.empty")}</div>`}
        </div>
        <p class="mt-2 text-center"><a href="#/dashboard">${i18n.t("common.back")}</a></p>
      </div>
    `;
  }

  async function renderApplicationEdit(id) {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    const isOfficer = ["FIELD_OFFICER", "AGRICULTURE_OFFICER", "ADMIN"].includes(currentUser.role);
    if (!isOfficer && currentUser.role !== "FARMER") { window.location.hash = "#/dashboard"; return; }
    let appData;
    try { appData = await api.get("/applications/" + id); } catch (err) { window.location.hash = "#/dashboard"; return; }
    if (!isOfficer && appData.farmer_id !== currentUser.id) {
      window.location.hash = "#/dashboard"; return;
    }
    if (!["SUBMITTED", "RETURNED"].includes(appData.status)) {
      showToast(i18n.t("app.editLocked"), "error");
      window.location.hash = "#/application/" + id;
      return;
    }
    ROOT.innerHTML = `
      <div class="card form-card">
        <h2>${i18n.t("app.editDetails")}</h2>
        <div id="app-edit-alert"></div>
        ${isOfficer ? `<div class="alert alert-warn">${i18n.t("app.officerEditing")}</div>` : ""}
        ${appData.return_reason ? `<div class="alert alert-error">${i18n.t("app.returnReason")}: ${escapeHtml(appData.return_reason)}</div>` : ""}
        <form id="app-edit-form" data-form="app-edit" data-app-id="${id}">
          <div class="form-grid">
            <div class="form-field span-2">
              <label>${i18n.t("app.form.farmerName")}</label>
              <input type="text" name="farmer_name" class="form-input" value="${escapeHtml(appData.farmer_name)}" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.village")}</label>
              <input type="text" name="village" class="form-input" value="${escapeHtml(appData.village)}" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.district")}</label>
              <input type="text" name="district" class="form-input" value="${escapeHtml(appData.district)}" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.seedType")}</label>
              <input type="text" name="seed_type" class="form-input" value="${escapeHtml(appData.seed_type)}" required />
            </div>
            <div class="form-field">
              <label>${i18n.t("app.form.quantity")}</label>
              <input type="number" name="quantity" class="form-input" value="${appData.quantity}" min="1" required />
            </div>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-primary">${i18n.t("common.save")}</button>
            ${!isOfficer ? `<button type="button" class="btn btn-outline" data-action="resubmit" data-app-id="${id}">${i18n.t("app.resubmit")}</button>` : ""}
            <a href="#/application/${id}" class="btn btn-outline">${i18n.t("common.back")}</a>
          </div>
        </form>
      </div>
    `;
  }

  async function renderDocumentUpload(appId) {
    if (!currentUser) { window.location.hash = "#/login"; return; }
    const isFieldOfficer = currentUser.role === "FIELD_OFFICER";
    if (!isFieldOfficer && currentUser.role !== "FARMER") { window.location.hash = "#/dashboard"; return; }
    let appData;
    try { appData = await api.get("/applications/" + appId); } catch (err) { window.location.hash = "#/dashboard"; return; }
    if (!isFieldOfficer && appData.farmer_id !== currentUser.id) { window.location.hash = "#/dashboard"; return; }

    ROOT.innerHTML = `
      <div class="card" style="max-width:600px;margin:2rem auto;padding:1.5rem;">
        <h2>${i18n.t("app.documents.upload")}</h2>
        <p class="muted">${i18n.t("app.form.farmerName")}: <strong>${escapeHtml(appData.farmer_name)}</strong> &middot; ${i18n.t("app.status")}: ${badgeFor(appData.status)}</p>
        ${isFieldOfficer ? `<div class="alert alert-warn">${i18n.t("app.documents.onBehalf")}</div>` : ""}
        <div id="doc-upload-alert"></div>
        <form id="doc-upload-form" data-form="doc-upload" enctype="multipart/form-data">
          <input type="hidden" name="application_id" value="${appId}" />
          <div class="form-group">
            <label>${i18n.t("app.documents.documentType")}</label>
            <select name="document_type" class="form-input" required>
              <option value="Land Record">${i18n.t("docType.landRecord")}</option>
              <option value="Identity Proof">${i18n.t("docType.identity")}</option>
              <option value="Income Certificate">${i18n.t("docType.income")}</option>
              <option value="Other">${i18n.t("docType.other")}</option>
            </select>
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("app.documents.description")}</label>
            <input type="text" name="description" class="form-input" />
          </div>
          <div class="form-group mt-2">
            <label>${i18n.t("app.documents.file")}</label>
            <input type="file" name="file" class="form-input" required />
            <p class="file-upload-hint">${i18n.t("doc.fileHint")}</p>
          </div>
          <div class="form-group mt-2">
            <button type="submit" class="btn btn-primary w-full">${i18n.t("app.documents.uploadBtn")}</button>
          </div>
        </form>
        <p class="mt-2 text-center"><a href="#/application/${appId}">${i18n.t("common.cancel")}</a></p>
      </div>
    `;
  }

  async function renderAdminUsers() {
    if (currentUser.role !== "ADMIN") { window.location.hash = "#/dashboard"; return; }
    let users;
    let requests = [];
    try {
      users = await api.get("/users");
      requests = await api.get("/admin/role-requests");
    } catch (err) { ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`; return; }
    ROOT.innerHTML = `
      <div style="max-width:900px;margin:1rem auto;padding:1rem;">
        <h2>${i18n.t("admin.users.title")}</h2>
        <div id="admin-users-alert"></div>

        <div class="card mb-2">
          <div class="section-head">
            <h3>${i18n.t("officer.requestsTitle")}</h3>
            <span class="muted">${requests.length}</span>
          </div>
          ${requests.length ? `<div class="task-list">
            ${requests.map(r => `
              <div class="task task-urgent">
                <span class="task-bar"></span>
                <span class="task-main">
                  <span class="task-title">${escapeHtml(r.full_name)} &middot; ${escapeHtml(r.email)}</span>
                  <span class="task-sub">${i18n.t("officer.requestedRole")}: ${i18n.t("role." + (r.requested_role || "FARMER"))} &middot; ${i18n.t("officer.employeeId")}: ${escapeHtml(r.employee_id || "-")} &middot; ${escapeHtml(r.department || "-")}</span>
                  <span class="task-sub">${r.email_verified ? i18n.t("auth.verified") : i18n.t("auth.notVerified")} &middot; ${escapeHtml(formatDate(r.requested_at))}</span>
                </span>
                <span class="task-meta">
                  <button class="btn btn-sm btn-primary" data-action="approve-officer" data-user-id="${r.user_id}">${i18n.t("officer.approve")}</button>
                  <button class="btn btn-sm btn-outline" data-action="reject-officer" data-user-id="${r.user_id}">${i18n.t("officer.reject")}</button>
                </span>
              </div>`).join("")}
          </div>` : `<div class="empty-state">${i18n.t("officer.noRequests")}</div>`}
        </div>

        <table class="table table-apps">
          <thead><tr><th>${i18n.t("admin.users.email")}</th><th>${i18n.t("admin.users.role")}</th><th>${i18n.t("admin.users.isActive")}</th><th class="actions-col">${i18n.t("app.actions")}</th></tr></thead>
          <tbody>
            ${users.map(u => `<tr>
              <td>${escapeHtml(u.email)}</td>
              <td>${i18n.t("role." + u.role)}</td>
              <td>${u.is_active ? i18n.t("common.yes") : i18n.t("common.no")}</td>
              <td>
                <select class="form-input" data-action="change-role" data-user-id="${u.id}" style="width:auto;padding:0.25rem;">
                  <option value="FARMER" ${u.role === "FARMER" ? "selected" : ""}>${i18n.t("role.FARMER")}</option>
                  <option value="FIELD_OFFICER" ${u.role === "FIELD_OFFICER" ? "selected" : ""}>${i18n.t("role.FIELD_OFFICER")}</option>
                  <option value="AGRICULTURE_OFFICER" ${u.role === "AGRICULTURE_OFFICER" ? "selected" : ""}>${i18n.t("role.AGRICULTURE_OFFICER")}</option>
                  <option value="ADMIN" ${u.role === "ADMIN" ? "selected" : ""}>${i18n.t("role.ADMIN")}</option>
                </select>
                ${u.id !== currentUser.id
                  ? (u.is_active
                      ? `<button class="btn btn-sm btn-danger mt-2" data-action="deactivate-user" data-user-id="${u.id}">${i18n.t("admin.users.deactivate")}</button>`
                      : `<button class="btn btn-sm btn-outline mt-2" data-action="activate-user" data-user-id="${u.id}">${i18n.t("admin.users.activate")}</button>`)
                  : ""}
              </td>
            </tr>`).join("")}
          </tbody>
        </table>
        <p class="mt-2 text-center"><a href="#/dashboard">${i18n.t("common.cancel")}</a></p>
      </div>
    `;
  }

  async function renderAdminAudit() {
    if (currentUser.role !== "ADMIN") { window.location.hash = "#/dashboard"; return; }
    let logs;
    try { logs = await api.get("/admin/audit-logs"); } catch (err) { ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`; return; }
    ROOT.innerHTML = `
      <div style="max-width:1100px;margin:1rem auto;padding:1rem;">
        <h2>${i18n.t("admin.audit.title")}</h2>
        <table class="table">
          <thead><tr><th>${i18n.t("admin.audit.user")}</th><th>${i18n.t("admin.audit.action")}</th><th>${i18n.t("admin.audit.entity")}</th><th>${i18n.t("admin.audit.time")}</th></tr></thead>
          <tbody>
            ${logs.map(l => `<tr>
              <td>${l.user_id !== null ? i18n.t("common.user") + " #" + l.user_id : i18n.t("common.system")}</td>
              <td>${escapeHtml(l.action)}</td>
              <td>${escapeHtml(l.entity_type)} #${l.entity_id}</td>
              <td>${escapeHtml(formatDate(l.created_at))}</td>
            </tr>`).join("")}
          </tbody>
        </table>
        <p class="mt-2 text-center"><a href="#/dashboard">${i18n.t("common.cancel")}</a></p>
      </div>
    `;
  }

  async function renderAdminAllApps() {
    if (currentUser.role !== "ADMIN") { window.location.hash = "#/dashboard"; return; }
    let apps;
    try { apps = await api.get("/admin/applications"); } catch (err) { ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`; return; }
    ROOT.innerHTML = `
      <div style="max-width:1100px;margin:1rem auto;padding:1rem;">
        <h2>${i18n.t("nav.allApplications")}</h2>
        <div class="table-wrap">
          <table class="table table-apps">
            <thead><tr><th>${i18n.t("app.form.farmerName")}</th><th>${i18n.t("app.status")}</th><th>${i18n.t("app.form.district")}</th><th>${i18n.t("app.form.seedType")}</th><th class="num">${i18n.t("app.form.quantity")}</th><th class="actions-col">${i18n.t("app.actions")}</th></tr></thead>
            <tbody>
              ${apps.map(a => `<tr>
                <td>${escapeHtml(a.farmer_name)}</td>
                <td>${badgeFor(a.status)}</td>
                <td>${escapeHtml(a.district)}</td>
                <td>${escapeHtml(a.seed_type)}</td>
                <td class="num">${a.quantity}</td>
                <td class="actions-col"><a href="#/application/${a.id}" class="btn btn-sm btn-outline">${i18n.t("common.view")}</a></td>
              </tr>`).join("")}
            </tbody>
          </table>
        </div>
        <p class="mt-2 text-center"><a href="#/dashboard">${i18n.t("common.cancel")}</a></p>
      </div>
    `;
  }

  // ---------- Event Delegation ----------
  
  function setupEventDelegation() {
    // Form submissions
    ROOT.addEventListener("submit", async (e) => {
      const form = e.target.closest("form[data-form]");
      if (!form) return;
      e.preventDefault();
      const formType = form.dataset.form;
      const alertId = formType === "login" ? "login-alert" :
                      formType === "register" ? "register-alert" :
                      formType === "forgot-password" ? "forgot-alert" :
                      formType === "reset-password" ? "reset-alert" :
                      formType === "profile-phone" || formType === "profile-otp" ? "phone-alert" :
                      formType === "officer-request" ? "officer-alert" :
                      formType === "app-create" ? "app-create-alert" :
                      formType === "app-edit" ? "app-edit-alert" :
                      formType === "doc-upload" ? "doc-upload-alert" : null;
      if (alertId) clearAlert(alertId);
      
      const fd = new FormData(form);
      
      try {
        if (formType === "login") {
          const formData = new URLSearchParams();
          formData.append("username", String(fd.get("email") || "").trim());
          formData.append("password", fd.get("password"));
          const res = await fetch(API_BASE + "/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
            body: formData,
          });
          if (!res.ok) throw new Error(i18n.t("auth.invalidCredentials"));
          const data = await res.json();
          api.setToken(data.access_token);
          const me = await api.get("/auth/me");
          setAuth(me);
          window.location.hash = "#/dashboard";
        } else if (formType === "register") {
          const password = fd.get("password");
          if (password !== fd.get("confirm_password")) {
            showAlert(alertId, "error", i18n.t("auth.passwordMismatch"));
            return;
          }
          const data = await api.post("/auth/register", {
            full_name: fd.get("full_name"),
            email: fd.get("email"),
            password,
            phone_number: String(fd.get("phone_number") || "").trim() || null,
          });
          showAlert(alertId, "success", data.message || i18n.t("auth.registrationSuccess"));
          if (data.dev_otp) {
            const form = document.getElementById("register-form");
            if (form) {
              form.insertAdjacentHTML("beforeend", `
                <div class="alert alert-success mt-2">${i18n.t("register.demoOtp")}: <strong>${escapeHtml(data.dev_otp)}</strong></div>
                <div class="form-group mt-2">
                  <label>${i18n.t("auth.otp")}</label>
                  <input type="text" id="register-otp" class="form-input" inputmode="numeric" maxlength="6" />
                </div>
                <div class="form-group mt-2">
                  <button type="button" class="btn btn-outline" data-action="verify-register-phone" data-email="${escapeHtml(fd.get("email"))}">${i18n.t("register.verifyPhone")}</button>
                </div>
              `);
            }
          } else {
            setTimeout(() => { window.location.hash = "#/login"; }, 1500);
          }
        } else if (formType === "forgot-password") {
          const data = await api.post("/auth/forgot-password", { email: fd.get("email") });
          showAlert(alertId, "success", data.message);
          if (data.dev_token) {
            const box = document.getElementById("forgot-dev");
            if (box) box.innerHTML = `<div class="alert alert-success">${i18n.t("auth.demoToken")}: <a href="#/reset-password/${encodeURIComponent(data.dev_token)}">${i18n.t("auth.openResetLink")}</a></div>`;
          }
        } else if (formType === "reset-password") {
          const password = fd.get("new_password");
          if (password !== fd.get("confirm_password")) {
            showAlert(alertId, "error", i18n.t("auth.passwordMismatch"));
            return;
          }
          const data = await api.post("/auth/reset-password", {
            token: form.dataset.token,
            new_password: password,
          });
          showAlert(alertId, "success", data.message);
          setTimeout(() => { window.location.hash = "#/login"; }, 1500);
        } else if (formType === "profile-phone") {
          const data = await api.put("/auth/me/phone", { phone_number: fd.get("phone_number") });
          showAlert(alertId, "success", data.message);
          const box = document.getElementById("dev-otp-box");
          if (box && data.dev_otp) box.innerHTML = `<div class="alert alert-success">${i18n.t("auth.demoOtp")}: <strong>${escapeHtml(data.dev_otp)}</strong></div>`;
        } else if (formType === "profile-otp") {
          const data = await api.post("/auth/me/phone/verify", { otp: fd.get("otp") });
          showAlert(alertId, "success", data.message);
          setTimeout(() => render(), 800);
        } else if (formType === "officer-request") {
          const data = await api.post("/auth/officer-access-request", {
            requested_role: fd.get("requested_role"),
            employee_id: fd.get("employee_id"),
            department: fd.get("department"),
          });
          showAlert(alertId, "success", data.message);
          setTimeout(() => render(), 1200);
        } else if (formType === "app-create") {
          const payload = {
            farmer_name: fd.get("farmer_name"),
            village: fd.get("village"),
            district: fd.get("district"),
            seed_type: fd.get("seed_type"),
            quantity: parseInt(fd.get("quantity"), 10),
          };
          if (fd.get("farmer_phone")) payload.farmer_phone = String(fd.get("farmer_phone")).trim();
          if (fd.get("farmer_email")) payload.farmer_email = String(fd.get("farmer_email")).trim();
          await api.post("/applications", payload);
          showAlert(alertId, "success", i18n.t("common.success"));
          setTimeout(() => { window.location.hash = "#/dashboard"; }, 1000);
        } else if (formType === "app-edit") {
          const appId = form.dataset.appId;
          await api.put("/applications/" + appId, {
            farmer_name: fd.get("farmer_name"),
            village: fd.get("village"),
            district: fd.get("district"),
            seed_type: fd.get("seed_type"),
            quantity: parseInt(fd.get("quantity"), 10),
          });
          showAlert(alertId, "success", i18n.t("common.success"));
          setTimeout(() => { window.location.hash = "#/application/" + appId; }, 800);
        } else if (formType === "doc-upload") {
          await api.postForm("/documents/upload", fd);
          showAlert(alertId, "success", i18n.t("common.success"));
          const appId = fd.get("application_id");
          setTimeout(() => { window.location.hash = "#/application/" + appId; }, 1000);
        }
      } catch (err) {
        showAlert(alertId, "error", err.message || i18n.t("common.error"));
      }
    });
    
    // Button clicks
    ROOT.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const action = btn.dataset.action;

      if (action === "toggle-password") {
        const wrap = btn.closest(".password-wrap");
        const input = wrap ? wrap.querySelector("input") : null;
        if (!input) return;
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.classList.toggle("active", show);
        const label = i18n.t(show ? "common.hidePassword" : "common.showPassword");
        btn.setAttribute("aria-label", label);
        btn.setAttribute("title", label);
        return;
      }

      if (action === "verify-register-phone") {
        const otpEl = document.getElementById("register-otp");
        const otp = otpEl ? otpEl.value.trim() : "";
        try {
          const data = await api.post("/auth/verify-phone", { email: btn.dataset.email, otp });
          showAlert("register-alert", "success", data.message);
          setTimeout(() => { window.location.hash = "#/login"; }, 1200);
        } catch (err) {
          showAlert("register-alert", "error", err.message || i18n.t("common.error"));
        }
        return;
      }

      if (action === "submit-status") {
        const appId = btn.dataset.appId;
        const sel = document.getElementById("new-status");
        const remarks = document.getElementById("remarks");
        if (!sel) return;
        const status = sel.value;
        const reason = remarks ? remarks.value.trim() : "";
        if ((status === "RETURNED" || status === "REJECTED") && !reason) {
          showToast(i18n.t(status === "RETURNED" ? "common.returnReasonRequired" : "common.rejectReason"), "error");
          return;
        }
        const confirmed = await showConfirm(
          i18n.t("common.confirmAction") + " " + i18n.t("status." + status) + "?",
          { title: i18n.t("app.status") }
        );
        if (!confirmed) return;
        try {
          await api.patch("/applications/" + appId + "/status", {
            status,
            remarks: status === "REJECTED" ? reason : (reason || undefined),
            return_reason: status === "RETURNED" ? reason : undefined,
          });
          showToast(i18n.t("status." + status), "success");
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "get-advice") {
        const appId = btn.dataset.appId;
        const box = document.getElementById("ai-advice-box");
        if (box) box.innerHTML = `<div class="card mt-2" style="padding:1rem;"><div class="spinner"></div> ${i18n.t("ai.loading")}</div>`;
        try {
          const res = await api.get("/applications/" + appId + "/ai-advice");
          if (!box) return;
          if (res.ai_available) {
            box.innerHTML = `<div class="card mt-2" style="padding:1rem;">
              <div class="ai-head">
                <h3>${i18n.t("ai.adviceTitle")}</h3>
                <span class="ai-chip">${escapeHtml(res.provider || "")} &bull; ${escapeHtml(res.model || "")}</span>
              </div>
              <div class="ai-output">${renderMarkdown(res.advisory_text)}</div>
              <div class="ai-note">${escapeHtml(res.note)}</div>
            </div>`;
          } else {
            box.innerHTML = `<div class="card mt-2" style="padding:1rem;"><div class="alert alert-error">${escapeHtml(res.advisory_text || i18n.t("ai.unavailable"))}</div></div>`;
          }
        } catch (err) {
          if (box) box.innerHTML = `<div class="card mt-2" style="padding:1rem;"><div class="alert alert-error">${escapeHtml(err.message || i18n.t("common.error"))}</div></div>`;
        }
      } else if (action === "resubmit") {
        const appId = btn.dataset.appId;
        try {
          await api.post("/applications/" + appId + "/resubmit", {});
          showToast(i18n.t("app.resubmitted"), "success");
          window.location.hash = "#/application/" + appId;
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "resend-verification") {
        try {
          const data = await api.post("/auth/resend-verification", {});
          showAlert("profile-alert", "success", data.message);
          const box = document.getElementById("profile-dev-token");
          if (box && data.dev_token) {
            box.innerHTML = `<div class="alert alert-success">${i18n.t("auth.demoToken")}: <a href="#/verify-email/${encodeURIComponent(data.dev_token)}">${i18n.t("auth.openVerifyLink")}</a></div>`;
          }
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "approve-officer") {
        const userId = btn.dataset.userId;
        const ok = await showConfirm(i18n.t("officer.confirmApprove"), {
          title: i18n.t("officer.approve"),
          confirmLabel: i18n.t("officer.approve"),
        });
        if (!ok) return;
        try {
          await api.post("/admin/role-requests/" + userId + "/approve", {});
          showToast(i18n.t("officer.approved"), "success");
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "reject-officer") {
        const userId = btn.dataset.userId;
        const reason = await showPrompt(i18n.t("officer.rejectReason"), {
          title: i18n.t("officer.reject"),
          confirmLabel: i18n.t("officer.reject"),
          danger: true,
        });
        if (reason === null) return;
        try {
          await api.post("/admin/role-requests/" + userId + "/reject", { reason: reason || undefined });
          showToast(i18n.t("officer.rejected"), "success");
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "download-doc") {
        const docId = btn.dataset.docId;
        try {
          await api.download("/documents/" + docId + "/download");
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "activate-user") {
        const userId = btn.dataset.userId;
        try {
          await api.patch("/users/" + userId, { is_active: true });
          showToast(i18n.t("admin.users.activate"), "success");
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      } else if (action === "deactivate-user") {
        const userId = btn.dataset.userId;
        const ok = await showConfirm(i18n.t("admin.users.deactivate") + "?", {
          title: i18n.t("admin.users.deactivate"),
          confirmLabel: i18n.t("admin.users.deactivate"),
          danger: true,
        });
        if (!ok) return;
        try {
          await api.patch("/users/" + userId + "/deactivate");
          showToast(i18n.t("admin.users.deactivate"), "success");
          await render();
        } catch (err) {
          showToast(err.message || i18n.t("common.error"), "error");
        }
      }
    });

    // Select-based actions must listen for "change", not "click".
    ROOT.addEventListener("change", async (e) => {
      const select = e.target.closest('select[data-action="change-role"]');
      if (!select) return;
      try {
        await api.patch("/users/" + select.dataset.userId, { role: select.value });
        showToast(i18n.t("admin.users.role") + ": " + i18n.t("role." + select.value), "success");
        await render();
      } catch (err) {
        showToast(err.message || i18n.t("common.error"), "error");
      }
    });

    // Dashboard: status chips + live search.
    ROOT.addEventListener("click", (e) => {
      const chip = e.target.closest("[data-filter]");
      if (!chip) return;
      document.querySelectorAll("[data-filter]").forEach((c) => c.classList.toggle("active", c === chip));
      applyAppFilters();
    });
    ROOT.addEventListener("input", (e) => {
      if (e.target.id === "app-search") applyAppFilters();
    });

    // Static navigation elements live outside ROOT.
    document.addEventListener("click", (e) => {
      const target = e.target.closest("[data-action]");
      if (!target || ROOT.contains(target)) return;
      const action = target.dataset.action;
      if (action === "toggle-admin-dropdown") {
        target.parentElement.classList.toggle("open");
      } else if (action === "set-lang") {
        i18n.setLang(target.dataset.lang);
      } else if (action === "toggle-lang") {
        i18n.setLang(i18n.getLang() === "en" ? "te" : "en");
      } else if (action === "logout") {
        handleLogout();
      } else if (action === "nav-login") {
        window.location.hash = "#/login";
      }
    });
  }

  // ---------- Router ----------

  function applyStaticI18n() {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = i18n.t(el.dataset.i18n);
    });
  }

  async function render() {
    applyStaticI18n();
    const hash = window.location.hash || "#/login";
    const path = hash.split("?")[0];
    // "#/application/5" -> ["application", "5"] (strip "#" and the optional "/")
    const parts = path.replace(/^#\/?/, "").split("/");
    const route = parts[0];
    const id = parts[1];

    clearAlert("login-alert");
    clearAlert("register-alert");
    clearAlert("app-create-alert");
    clearAlert("doc-upload-alert");
    clearAlert("detail-alert");

    const publicRoutes = ["login", "register", "forgot-password", "reset-password", "verify-email"];
    if (!currentUser && !publicRoutes.includes(route)) {
      window.location.hash = "#/login";
      return;
    }

    try {
      if (route === "login") renderLogin();
      else if (route === "register") renderRegister();
      else if (route === "forgot-password") renderForgotPassword();
      else if (route === "reset-password") renderResetPassword(id);
      else if (route === "verify-email") await renderVerifyEmail(id);
      else if (route === "profile") await renderProfile();
      else if (route === "dashboard") await renderDashboard();
      else if (route === "application") {
        if (id === "create") await renderApplicationCreate();
        else if (id === "edit") await renderApplicationEdit(parseInt(parts[2], 10));
        else if (id) await renderApplicationDetail(parseInt(id, 10));
        else window.location.hash = "#/dashboard";
      } else if (route === "documents") await renderDocumentUpload(parseInt(id, 10));
      else if (route === "admin") {
        const sub = parts[1];
        if (sub === "users") await renderAdminUsers();
        else if (sub === "audit") await renderAdminAudit();
        else if (sub === "applications") await renderAdminAllApps();
        else window.location.hash = "#/dashboard";
      } else {
        window.location.hash = "#/dashboard";
      }
    } catch (err) {
      ROOT.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  window.appWindow = {
    logout: handleLogout,
  };

  window.app = { init };

  async function init() {
    setupEventDelegation();
    
    // Language selector (handled by boot.js for static elements)
    window.addEventListener("langchange", () => { updateLangButtons(); render(); });
    window.addEventListener("hashchange", render);

    // Check existing token
    const t = api.token();
    if (t) {
      try {
        const me = await api.get("/auth/me");
        setAuth(me);
      } catch (err) {
        api.setToken(null);
      }
    }

    updateLangButtons();
    render();
  }

  function updateLangButtons() {
    const enBtn = document.getElementById("lang-en");
    const teBtn = document.getElementById("lang-te");
    if (!enBtn || !teBtn) return;
    if (i18n.getLang() === "en") { enBtn.classList.add("active"); teBtn.classList.remove("active"); }
    else { teBtn.classList.add("active"); enBtn.classList.remove("active"); }
  }

  return { init };
})();
