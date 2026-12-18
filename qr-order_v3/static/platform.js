// Platform console. English only (the restaurant screens are the translated ones).
currentLang = "en";
const dlg = $("#dlg");
let data = null, filter = "all";

const STATUS_TEXT = {pending: "Pending approval", active: "Active", suspended: "Suspended", rejected: "Rejected", removed: "Removed"};
const MEMBER_TEXT = {unlimited: "No expiry", active: "Paid", grace: "Overdue (grace days)", expired: "Expired: ordering closed"};
const when = ts => ts ? new Date(ts * 1000).toLocaleDateString() : "—";
const needsAttention = r => r.status === "active" && (["grace", "expired"].includes(r.membership.state)
  || (r.membership.days_left !== null && r.membership.days_left <= 7));
const FILTERS = [["all", "All"], ["pending", "Pending"], ["attention", "Needs attention"], ["active", "Active"],
                 ["suspended", "Suspended"], ["closed", "Rejected / removed"]];
const matches = r => filter === "all" || (filter === "attention" ? needsAttention(r)
  : filter === "closed" ? ["rejected", "removed"].includes(r.status) : r.status === filter);

const staff = staffLogin("/api/platform/restaurants", d => {
  data = d;
  const s = d.summary;
  $("#stats").innerHTML = [[s.active, "Active restaurants"], [s.pending, "Waiting for approval"],
    [s.needs_attention, "Membership needs attention"], [s.orders_this_month, "Orders this month"],
    [money(s.membership_income_this_month), "Membership income this month"]]
    .map(([n, label]) => `<div class="card"><div class="number">${typeof n === "number" ? n : esc(n)}</div><div class="muted">${label}</div></div>`).join("");
  paintList();
  loadAudit();
}, ["platform_admin"]);

function paintList() {
  const counts = {all: data.restaurants.length};
  $("#filters").innerHTML = FILTERS.map(([key, label]) => `<button data-filter="${key}" class="${filter === key ? "on" : ""}">${label}</button>`).join("");
  $("#restaurants").innerHTML = data.restaurants.filter(matches).map(card).join("") || "<p class='muted'>No restaurants in this view.</p>";
}

function card(r) {
  const m = r.membership;
  const trend = r.orders_last_month ? ` (last month ${r.orders_last_month})` : "";
  const buttons = {
    pending: `<button data-approve="${r.id}">Approve</button><button class="alt" data-status="rejected" data-id="${r.id}">Reject</button>`,
    active: `<button data-manage="${r.id}">Manage membership</button>` + (r.id === 1 ? "" :
      `<button class="alt" data-status="suspended" data-id="${r.id}">Suspend</button><button class="alt" data-status="removed" data-id="${r.id}">Remove</button>`),
    suspended: `<button data-status="active" data-id="${r.id}">Reactivate</button><button class="alt" data-manage="${r.id}">Manage membership</button><button class="alt" data-status="removed" data-id="${r.id}">Remove</button>`,
    removed: `<button class="alt" data-status="suspended" data-id="${r.id}">Restore (as suspended)</button>`,
    rejected: ""
  }[r.status];
  return `<div class="card">
    <div class="row"><b>${esc(r.name)}</b><span class="badge s-${r.status}">${STATUS_TEXT[r.status]}</span></div>
    <div class="muted">Owner: ${esc(r.owner_name || "—")} · ${esc(r.owner_phone || "—")} · ${r.staff_count} staff account(s)</div>
    ${["active", "suspended"].includes(r.status) ? `
      <div class="row" style="justify-content:flex-start;margin-top:6px"><span class="badge m-${m.state}">${MEMBER_TEXT[m.state]}</span>
        <span class="muted">${m.paid_until ? "paid until " + when(m.paid_until) : ""} · fee ${money(m.monthly_fee)} / month</span></div>
      <div>Orders this month: <b>${r.orders_this_month}</b><span class="muted">${trend}</span></div>`
      : `<div class="muted">Submitted ${when(r.created)}</div>`}
    <div class="actions">${buttons}</div></div>`;
}

async function loadAudit() {
  try {
    const {entries} = await api("/api/platform/audit");
    $("#audit").innerHTML = entries.length ? `<table class="plain"><tr><th>When</th><th>Who</th><th>What</th><th>Restaurant</th></tr>` +
      entries.map(e => `<tr><td>${new Date(e.created * 1000).toLocaleString()}</td><td>${esc(e.user_name)}</td>
        <td>${esc(e.action.replaceAll("_", " "))}${e.detail ? `<div class="muted">${esc(e.detail)}</div>` : ""}</td>
        <td>${esc(e.restaurant_name || "—")}</td></tr>`).join("") + "</table>" : "<span class='muted'>Nothing yet.</span>";
  } catch (err) { /* the log is secondary; the list keeps working */ }
}

async function openManage(id) {
  const d = await api(`/api/platform/restaurants/${id}`);
  const r = d.restaurant, m = r.membership;
  dlg.innerHTML = `<div class="row"><h2>${esc(r.name)}</h2><button class="alt" data-close>✕</button></div>
    <div class="row" style="justify-content:flex-start"><span class="badge s-${r.status}">${STATUS_TEXT[r.status]}</span>
      <span class="badge m-${m.state}">${MEMBER_TEXT[m.state]}</span><span class="muted">${m.paid_until ? "paid until " + when(m.paid_until) : ""}</span></div>

    <h2>Record a membership payment</h2>
    <form id="payform"><label>Amount received (UZS) <input name="amount" type="number" min="0" required value="${r.membership.monthly_fee || ""}"></label>
      <label>Months paid <input name="months" type="number" min="1" max="24" value="1" required></label>
      <label>Note (optional) <input name="note" maxlength="200" placeholder="e.g. Payme transfer, receipt no."></label>
      <button>Record payment and extend</button>
      <div class="muted">The new end date counts from today, or from the current end date if it is still in the future.</div></form>

    <h2>Monthly fee</h2>
    <form id="feeform" class="row"><input name="monthly_fee" type="number" min="0" required value="${r.membership.monthly_fee}"><button>Save fee</button></form>

    <h2>Paid orders by month</h2>
    ${d.months.length ? `<table class="plain"><tr><th>Month</th><th>Orders</th></tr>${d.months.map(x => `<tr><td>${esc(x.month)}</td><td>${x.orders}</td></tr>`).join("")}</table>`
      : "<div class='muted'>No orders yet.</div>"}

    <h2>Membership payments</h2>
    ${d.payments.length ? `<table class="plain"><tr><th>Date</th><th>Amount</th><th>Months</th><th>Paid until</th><th>By</th></tr>${d.payments.map(p =>
      `<tr><td>${when(p.created)}</td><td>${money(p.amount)}</td><td>${p.months}</td><td>${when(p.paid_until_after)}</td><td>${esc(p.recorded_by)}${p.note ? `<div class="muted">${esc(p.note)}</div>` : ""}</td></tr>`).join("")}</table>`
      : "<div class='muted'>No payments recorded.</div>"}

    <h2>People</h2>
    ${d.people.map(p => `<div class="muted">${esc(p.name)} · ${esc(p.phone)} · ${esc(ROLE_LABEL[p.role] || p.role)}${p.active ? "" : " (deactivated)"}</div>`).join("")}

    <h2>Owner forgot the password?</h2>
    <form id="pwform"><label>Temporary password to give the owner (at least 12 characters)
      <input name="password" type="text" minlength="12" maxlength="128" autocomplete="off" required></label>
      <button class="alt">Set temporary password</button>
      <div class="muted">The owner is signed out and should change it after signing in.</div></form>`;
  dlg.showModal();
  const done = async fn => { try { await fn(); await staff.load(); await openManage(id); } catch (err) { toast(err.message); } };
  $("#payform").onsubmit = e => { e.preventDefault(); const f = new FormData(e.currentTarget);
    done(async () => { await api(`/api/platform/restaurants/${id}/payments`, "POST", {amount: +f.get("amount"), months: +f.get("months"), note: f.get("note")}); toast("Payment recorded"); }); };
  $("#feeform").onsubmit = e => { e.preventDefault();
    done(async () => { await api(`/api/platform/restaurants/${id}/fee`, "POST", {monthly_fee: +e.currentTarget.monthly_fee.value}); toast("Fee saved"); }); };
  $("#pwform").onsubmit = e => { e.preventDefault(); const f = e.currentTarget;
    done(async () => { await api(`/api/platform/restaurants/${id}/owner-password`, "POST", {password: f.password.value}); toast("Temporary password set"); }); };
}

dlg.onclick = e => { if (e.target.closest("[data-close]")) dlg.close(); };
$("#filters").onclick = e => { const b = e.target.closest("[data-filter]"); if (b) { filter = b.dataset.filter; paintList(); } };
$("#restaurants").onclick = async e => {
  const b = e.target.closest("button"); if (!b) return;
  try {
    if (b.dataset.approve) { await staff.send(`/api/platform/restaurants/${b.dataset.approve}/approve`, "POST", {}); }
    else if (b.dataset.status) {
      const label = {suspended: "Suspend", removed: "Remove", rejected: "Reject"}[b.dataset.status];
      if (label && !confirm(`${label} this restaurant? ${b.dataset.status === "removed" ? "Its customers can no longer order and its staff cannot sign in. Its data is kept." : ""}`)) return;
      await staff.send(`/api/platform/restaurants/${b.dataset.id}/status`, "POST", {status: b.dataset.status});
    }
    else if (b.dataset.manage) await openManage(b.dataset.manage);
  } catch (err) { toast(err.message); }
};
