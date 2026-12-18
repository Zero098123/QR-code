let last = {};
function paint(id, html) { if (last[id] !== html) { $(id).innerHTML = html; last[id] = html; } }
let since = -1;  // newest kitchen notification already shown
const staff = staffLogin(() => "/api/kitchen?since=" + since, d => {
  $("#title").textContent = d.restaurant + " · Kitchen";
  // the server only sends kitchen notifications for NEW PAID orders
  showNotices(d.notifications, {title: "New order", sound: 3});
  since = d.notifications.length ? d.notifications[d.notifications.length - 1].id : Math.max(since, d.last_notification);
  const card = o => `<div class="card"><div class="row"><span class="number">#${o.pickup_no}</span>
    <span class="badge ${o.status}">${o.service === "pickup" ? "COUNTER PICKUP" : "WAITER → TABLE " + esc(o.table_number)}</span></div>
    <div class="muted">Table ${esc(o.table_number)} · ${esc(o.person)}${o.shared ? " (table order)" : ""} · ${new Date((o.paid_at || o.created) * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}</div>
    ${o.items.map(i => `<p>${itemText(i)}${o.shared && i.person ? `<span class="muted">for ${esc(i.person)}</span>` : ""}</p>`).join("")}
    <div class="row">${o.status === "new" ? `<button data-o="${o.id}" data-s="cooking">Start cooking</button>`
      : o.status === "cooking" ? `<button data-o="${o.id}" data-s="ready">Mark ready</button>`
      : `<button data-o="${o.id}" data-s="done">${o.service === "pickup" ? "Picked up" : "Served"}</button>`}
    ${o.status !== "ready" ? `<button class="alt" data-o="${o.id}" data-s="cancelled">Cancel</button>` : ""}</div></div>`;
  paint("#orders", [["new", "New"], ["cooking", "Cooking"], ["ready", "Ready"]].map(([s, label]) => {
    const list = d.orders.filter(o => o.status === s);
    return `<section><h2>${label} (${list.length})</h2>${list.map(card).join("")}</section>`;
  }).join(""));
  paint("#menu", "<p class='muted'>Turn off a dish when you are not making it. Set the remaining stock or leave it unlimited.</p>" +
    d.menu.map(x => `<div class="card row ${x.available ? "" : "off"}"><div><b>${esc(x.name)}</b><div class="muted">${esc(x.category)} · ${x.available ? "Available" : "Not available"} · ${x.stock_limit === null ? "Unlimited stock" : "Stock " + x.stock_remaining + " / " + x.stock_limit}</div></div>
    <div class="row"><input class="stock-input" type="number" min="0" ${x.stock_limit !== null ? `max="${x.stock_limit}"` : ""} value="${x.stock_remaining ?? 0}" data-stock="${x.id}" aria-label="Remaining stock">
    <button class="${x.available ? "alt" : ""}" data-d="${x.id}" data-a="${x.available ? 0 : 1}">${x.available ? "Turn off" : "Turn on"}</button></div></div>`).join(""));
  translateWholeDocument();
}, ["owner", "kitchen"]);
$("#app").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.id === "tOrders" || b.id === "tMenu") {
    const menu = b.id === "tMenu";
    $("#menu").hidden = !menu; $("#orders").hidden = menu;
    $("#tMenu").className = menu ? "" : "alt"; $("#tOrders").className = menu ? "alt" : "";
  } else if (b.dataset.o) {
    if (b.dataset.s === "cancelled" && !confirm("Cancel this paid order? The customer must be refunded.")) return;
    staff.send("/api/kitchen/orders/" + b.dataset.o, "POST", {status: b.dataset.s});
  } else if (b.dataset.d) staff.send("/api/kitchen/dishes/" + b.dataset.d, "POST", {available: b.dataset.a === "1"});
});
$("#menu").addEventListener("change", e => {
  const input = e.target.closest("[data-stock]");
  if (!input) return;
  const toggle = input.closest(".card").querySelector("[data-d]");
  staff.send("/api/kitchen/dishes/" + input.dataset.stock, "POST",
    {available: toggle.dataset.a === "0", stock_remaining: +input.value});
});
setInterval(staff.load, 3000);
