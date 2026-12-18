let since = -1;  // newest cashier notification already shown
const ago = t => Math.max(0, Math.round((Date.now() / 1000 - t) / 60)) + " min ago";
const staff = staffLogin(() => "/api/cashier?since=" + since, d => {
  $("#title").textContent = d.restaurant + " · Cashier";
  showNotices(d.notifications, {title: "Payment to check", sound: 2});
  since = d.notifications.length ? d.notifications[d.notifications.length - 1].id : Math.max(since, d.last_notification);
  const card = o => `<div class="card ${o.payment_status === "awaiting_confirmation" ? "warn" : ""}">
    <div class="row"><span class="number">#${o.pickup_no}</span><b>${money(o.total)}</b></div>
    <div class="muted">Table ${esc(o.table_number)} · ${esc(o.person)} · ordered ${ago(o.created)}</div>
    <div>${o.payment_status === "awaiting_confirmation"
      ? `<b>Customer says they paid.</b>${o.payment_reference ? ` Reference: <b>${esc(o.payment_reference)}</b>` : ""}`
      : "Not paid yet (cancelled automatically after 30 minutes)"}</div>
    ${o.proof_url ? `<div class="payment-proof">${/\.pdf($|\?)/i.test(o.proof_url)
      ? `<a href="${esc(o.proof_url)}" target="_blank" rel="noopener">Open payment PDF</a>`
      : `<a href="${esc(o.proof_url)}" target="_blank" rel="noopener"><img src="${esc(o.proof_url)}" alt="Payment receipt screenshot"></a>`}</div>`
      : `<div class="muted">No receipt uploaded</div>`}
    <details><summary class="muted">${o.items.length} item(s)</summary>${o.items.map(i => `<p>${itemText(i)}</p>`).join("")}</details>
    <div class="row"><button data-o="${o.id}" data-d="confirm">Money received: send to kitchen</button>
      <button class="alt" data-o="${o.id}" data-d="reject">Not received</button></div></div>`;
  $("#waiting").innerHTML = `<h2>Waiting for payment (${d.waiting.length})</h2>` + (d.waiting.map(card).join("") || "<p>Nothing to check.</p>");
  $("#confirmed").innerHTML = `<h2>Confirmed today</h2>` + (d.confirmed.map(o =>
    `<div class="card row"><span>#${o.pickup_no} · table ${esc(o.table_number)}</span><b>${money(o.total)}</b></div>`).join("") || "<p class='muted'>None yet.</p>");
  translateWholeDocument();
}, ["owner", "cashier"]);
$("#app").addEventListener("click", e => {
  const b = e.target.closest("button[data-o]"); if (!b) return;
  if (b.dataset.d === "reject" && !confirm("Payment not found? The order will be cancelled and the customer told to talk to staff.")) return;
  staff.send("/api/cashier/orders/" + b.dataset.o, "POST", {decision: b.dataset.d});
});
setInterval(staff.load, 3000);
