const token = location.pathname.split("/").pop();
const base = "/api/t/" + token;
let S = null, cart = store.get("cart-" + token, []), keys = store.get("keys-" + token, []);
let view = null, service = store.get("service", "pickup"), cat = "All", paying = false, last = {};
let seen = store.get("seen-" + token, -1);   // last notification id this phone has shown
const dlg = $("#dlg");
$("#name").value = store.get("name", "");
$("#name").oninput = e => store.set("name", e.target.value);

function person() {
  const n = $("#name").value.trim();
  if (n) { askNotificationPermission(); return n; }
  if (dlg.open) dlg.close();
  $("#name").focus(); toast("Please type your name first"); return null;
}
const dish = id => S.menu.find(d => d.id === id);
function unit(d, choices) {
  return d.options.reduce((s, g, i) => s + g.choices.filter(c => choices[i]?.includes(c.name)).reduce((a, c) => a + c.price, 0), d.price);
}
// same checks as the server, so problems show before paying
function mineLines() {
  return cart.map(c => {
    const d = dish(c.dish_id);
    if (!d) return {...c, name: "Removed dish", labels: [], line: 0, problem: "No longer on the menu"};
    const ok = c.choices.length === d.options.length && d.options.every((g, i) =>
      c.choices[i].every(n => g.choices.some(x => x.name === n)) && (g.type === "many" || c.choices[i].length === 1));
    const problem = !d.available ? "Not available now" : ok ? null : "Options changed, add it again";
    return {...c, name: d.name, labels: c.choices.flat(), line: problem ? 0 : unit(d, c.choices) * c.qty, problem};
  });
}
const sum = lines => lines.reduce((s, l) => s + l.line, 0);
const count = lines => lines.reduce((s, i) => s + i.qty, 0);

function paint(id, html) { if (last[id] !== html) { $(id).innerHTML = html; last[id] = html; } }
const ordersOpen = () => !S || !S.ordering || S.ordering.open;   // closed when the restaurant's membership ran out
function render() {
  $("#title").textContent = S.restaurant;
  paint("#closed", ordersOpen() ? "" : `<div class="card bad"><b>Ordering is closed</b><div>This restaurant is not taking orders right now. Please ask the staff.</div></div>`);
  $("#table").textContent = "Table " + S.table;
  const text = {pending_payment: "Waiting for payment", new: "Waiting for the cook", cooking: "Cooking", ready: "Ready",
    done: "Completed", cancelled: "Cancelled"};
  const payLine = o => o.status !== "pending_payment" ? ""
    : o.payment_status === "awaiting_confirmation" ? `<div class="card warn">Checking your payment. The kitchen starts as soon as the cashier confirms it.</div>`
    : `<div class="row"><button data-pay-order="${esc(o.key)}">Pay now</button><button class="alt" data-cancel-order="${esc(o.key)}">Cancel order</button></div>`;
  paint("#orders", S.orders.map(o => `<div class="card"><div class="row"><span class="number">#${o.pickup_no}</span>
    <span class="badge ${o.status}">${o.status === "pending_payment" && o.payment_status === "awaiting_confirmation" ? "Checking payment" : text[o.status]}</span></div>
    <div class="muted">${o.shared ? "Table order, paid by " : ""}${esc(o.person)} · ${money(o.total)}</div>
    ${payLine(o)}
    ${o.status === "cancelled" ? `<div class="muted">${esc(o.cancel_reason)}</div>` : ""}
    <div>${o.status === "ready" ? (o.service === "pickup" ? "<b>Please collect it at the counter.</b>" : "<b>Your food is being brought to your table.</b>")
      : o.status === "cancelled" || o.status === "pending_payment" ? "" : o.service === "pickup" ? "Collect at the counter" : "In-table service"}</div></div>`).join(""));
  if (S.service_mode !== "both") service = S.service_mode;
  paint("#svc", S.service_mode === "both"
    ? `<div class="muted">How do you want your food?</div><div class="seg">
        <button data-svc="pickup" aria-pressed="${service === "pickup"}" class="${service === "pickup" ? "on" : ""}">🥡 Pick up at the counter</button>
        <button data-svc="waiter" aria-pressed="${service === "waiter"}" class="${service === "waiter" ? "on" : ""}">🍽 Eat at my table</button></div>`
    : `<div class="card">${service === "pickup" ? "🥡 Collect your food at the counter" : "🍽 In-table service"}</div>`);
  // tabs come from the menu itself: a new category added by the admin appears here by itself
  const cats = [...new Set(S.menu.map(d => d.category))];
  if (cat !== "All" && !cats.includes(cat)) cat = "All";
  paint("#cats", ["All", ...cats].map(c => `<button data-cat="${esc(c)}" class="${c === cat ? "on" : ""}">${esc(c)}</button>`).join(""));
  const card = d => { const inStock = d.available && (d.stock_remaining === null || d.stock_remaining > 0); return `<div class="card dish row ${inStock ? "" : "off"}" data-id="${d.id}">
      <div><b>${esc(d.name)}</b><div class="muted">${esc(d.description)}</div>
      <div>${inStock ? money(d.price) : "Not available now"}${d.stock_remaining !== null ? `<div class="muted">${d.stock_remaining > 0 ? d.stock_remaining + " left" : "Sold out"}</div>` : ""}</div></div>
      <div class="row">${d.image ? `<img class="thumb" src="${esc(d.image)}" alt="">` : ""}${inStock && ordersOpen() ? "<button>Add</button>" : ""}</div></div>`; };
  // available dishes first, unavailable ones greyed at the end
  const sorted = list => [...list.filter(d => d.available && (d.stock_remaining === null || d.stock_remaining > 0)),
                          ...list.filter(d => !d.available || d.stock_remaining === 0)];
  paint("#menu", cats.filter(c => cat === "All" || c === cat).map(c =>
    `<h2>${esc(c)}</h2>` + sorted(S.menu.filter(d => d.category === c)).map(card).join("")).join(""));
  $("#ordersBtn").textContent = `Orders (${count(cart) + count(S.cart)}) · ${money(sum(mineLines()) + sum(S.cart))}`;
  if (view && dlg.open) renderCart();
  translateWholeDocument();
}

$("#cats").onclick = e => {
  const b = e.target.closest("[data-cat]"); if (!b) return;
  cat = b.dataset.cat; render(); window.scrollTo(0, 0);
};
$("#svc").onclick = e => {
  const b = e.target.closest("[data-svc]"); if (!b) return;
  service = b.dataset.svc; store.set("service", service); render();
};

$("#menu").onclick = e => {
  const el = e.target.closest(".dish"); if (!el) return;
  const d = dish(+el.dataset.id); if (!d.available || d.stock_remaining === 0) return;
  if (!ordersOpen()) return toast("This restaurant is not taking orders right now. Please ask the staff.");
  view = null; delete last["#dlg"];
  dlg.innerHTML = `<form><div class="row"><h2>${esc(d.name)}</h2><button type="button" class="alt" data-close>✕</button></div>
    ${d.options.map((g, i) => `<h2>${esc(g.name)}</h2>` + g.choices.map((c, j) =>
      `<label class="check"><input type="${g.type === "one" ? "radio" : "checkbox"}" name="g${i}" value="${j}" ${g.type === "one" && j === 0 ? "checked" : ""}>
      ${esc(c.name)} ${c.price ? "+" + money(c.price) : ""}</label>`).join("")).join("")}
    <label>Quantity <input id="qty" type="number" min="1" max="${d.stock_remaining === null ? 20 : Math.min(20, d.stock_remaining)}" value="1" required></label>
    <label>Note for the cook <input id="note" maxlength="120"></label>
    <p id="price"></p>
    <div class="row"><button value="mine">Add to my order</button><button value="table" class="alt">Add to table order</button></div></form>`;
  const form = dlg.querySelector("form");
  const choices = () => d.options.map((g, i) => [...form.querySelectorAll(`[name=g${i}]:checked`)].map(x => g.choices[+x.value].name));
  const update = () => $("#price").innerHTML = `<b>${money(unit(d, choices()) * (+$("#qty").value || 0))}</b>`;
  form.oninput = update; update();
  form.onsubmit = async ev => {
    ev.preventDefault();
    const item = {dish_id: d.id, qty: +$("#qty").value, choices: choices(), note: $("#note").value};
    if (ev.submitter.value === "mine") {
      cart.push(item); store.set("cart-" + token, cart); dlg.close(); toast("Added to your order"); render();
    } else {
      const n = person(); if (!n) return;
      try { await api(base + "/cart", "POST", {...item, person: n}); dlg.close(); toast("Added to the table order"); refresh(); }
      catch (err) { toast(err.message); }
    }
  };
  dlg.showModal();
};

function openCart(which) {
  view = which; delete last["#dlg"];
  if (S.service_mode !== "both") service = S.service_mode;
  renderCart(); dlg.showModal();
}
$("#ordersBtn").onclick = () => S && openCart("mine");

function renderCart() {
  const shared = view === "table", lines = shared ? S.cart : mineLines();
  if (S.service_mode !== "both") service = S.service_mode;
  const bad = lines.some(l => l.problem);
  paint("#dlg", `<div class="row"><h2>Orders</h2><button class="alt" data-close>✕</button></div>
    <div class="order-tabs">
      <button data-order-view="mine" aria-pressed="${!shared}" class="${!shared ? "on" : ""}">My order (${count(cart)})</button>
      <button data-order-view="table" aria-pressed="${shared}" class="${shared ? "on" : ""}">Table order (${count(S.cart)})</button>
    </div>
    <h2>${shared ? "Table order (everyone)" : "My order"}</h2>
    <div class="muted">${shared ? "Everyone at this table can add dishes. One person pays for all." : "Only your dishes. You pay for yourself."}</div>
    ${lines.map((l, i) => `<div class="card row"><div>${itemText(l)}${shared ? `<div class="muted">by ${esc(l.person)}</div>` : ""}
      ${l.problem ? `<b>${esc(l.problem)}. Please remove it.</b>` : money(l.line)}</div>
      <button class="alt" data-remove="${shared ? l.id : i}">Remove</button></div>`).join("") || "<p>Nothing here yet.</p>"}
    ${S.service_mode === "both" ? `<h2>How do you want your food?</h2>
      <label class="check"><input type="radio" name="service" value="pickup" ${service === "pickup" ? "checked" : ""}>I will collect it at the counter</label>
      <label class="check"><input type="radio" name="service" value="waiter" ${service === "waiter" ? "checked" : ""}>Eat at my table</label>`
      : `<p>${service === "pickup" ? "Collect your food at the counter with your number." : "Your food will be brought to your table."}</p>`}
    <button data-pay ${!lines.length || bad || paying || !ordersOpen() ? "disabled" : ""}>${S.payment.mode === "external" ? "Place order and pay" : "Pay"} ${money(sum(lines))}${S.payment.mode === "demo" ? " (demo)" : ""}</button>`);
}
dlg.onchange = e => { if (e.target.name === "service") { service = e.target.value; store.set("service", service); render(); } };
dlg.onclick = async e => {
  const b = e.target.closest("button"); if (!b) return;
  if ("close" in b.dataset) return dlg.close();
  if ("iPaid" in b.dataset) { iPaid(b.dataset.iPaid); return; }
  if ("cancelOrder" in b.dataset) { cancelOrder(b.dataset.cancelOrder); return; }
  if ("orderView" in b.dataset) { view = b.dataset.orderView; renderCart(); return; }
  if ("remove" in b.dataset) {
    if (view === "mine") { cart.splice(+b.dataset.remove, 1); store.set("cart-" + token, cart); render(); }
    else { try { await api(`${base}/cart/${b.dataset.remove}`, "DELETE"); } catch (err) { toast(err.message); } refresh(); }
  }
  if ("pay" in b.dataset) pay();
};
dlg.onclose = () => { view = null; if (S) render(); };

async function pay() {
  const n = person(); if (!n || paying) return;
  const shared = view === "table", lines = shared ? S.cart : mineLines();
  const body = {person: n, service, shared, expected_total: sum(lines),
    items: shared ? [] : cart, cart_ids: shared ? S.cart.map(l => l.id) : []};
  // reuse the same id when retrying the same order, so a lost reply never makes two orders
  const sig = JSON.stringify(body);
  let req = store.get("req-" + token, null);
  if (!req || req.sig !== sig) req = {sig, id: Date.now().toString(36) + Math.random().toString(36).slice(2, 12)};
  store.set("req-" + token, req);
  paying = true;
  try {
    const o = await api(base + "/pay", "POST", {...body, request_id: req.id});
    keys = [o.key, ...keys].slice(0, 30); store.set("keys-" + token, keys); store.set("req-" + token, null);
    if (!shared) { cart = []; store.set("cart-" + token, cart); }
    if (o.status === "pending_payment") showPayment(o);
    else { dlg.close(); toast(`Paid. Your number is #${o.pickup_no}`); window.scrollTo(0, 0); }
  } catch (err) { toast(err.message); }
  paying = false; delete last["#dlg"]; refresh();
}

// Payment with the restaurant's own Payme / Click / bank QR
function showPayment(o) {
  const p = S.payment, prov = p.provider || "your payment app";
  view = "pay"; delete last["#dlg"];
  const isImage = p.qr && (p.qr.startsWith("/uploads/") || /\.(jpg|jpeg|png|webp)(\?.*)?$/i.test(p.qr));
  dlg.innerHTML = `<div class="row"><h2>Pay for your order</h2><button class="alt" data-close>✕</button></div>
    <div class="paybox"><div class="muted">Your order number</div><div class="number">#${o.pickup_no}</div>
    <div>Amount to pay: <b>${money(o.total)}</b></div></div>
    ${p.link ? `<a class="card" href="${esc(p.link)}" target="_blank" rel="noopener"><b>Open ${esc(prov)}</b>
      <div class="muted">Best on a phone: opens the app directly</div></a>` : ""}
    ${isImage ? `<img class="payment-qr" src="${esc(p.qr)}" alt="Payment QR code">
      <div class="muted">Paying on this phone? <a href="${esc(p.qr)}" download="payment-qr.jpg">Save the QR</a>, then choose
      "scan from gallery" in ${esc(prov)}.</div>` : ""}
    <ol><li>Pay exactly <b>${money(o.total)}</b>.</li>
      <li>In the payment comment write <b>Order ${o.pickup_no}</b>.</li>
      <li>Come back here and tap <b>I have paid</b>.</li></ol>
    ${p.instructions ? `<p>${esc(p.instructions)}</p>` : ""}
    <label>Receipt or transaction number (optional) <input id="paymentReference" maxlength="100"></label>
    <label>Payment screenshot or PDF (recommended)
      <input id="paymentReceipt" type="file" accept="image/jpeg,image/png,application/pdf" hidden>
      <button type="button" class="alt" id="chooseReceipt">Choose File</button>
      <span id="receiptFileName" class="muted">No file chosen</span>
    </label>
    <p id="receiptStatus" class="muted"></p>
    <button data-i-paid="${esc(o.key)}">I have paid</button>
    <button class="alt" data-cancel-order="${esc(o.key)}">Cancel order</button>`;
  if (!dlg.open) dlg.showModal();
  translateWholeDocument(dlg);
  $("#chooseReceipt").onclick = () => $("#paymentReceipt").click();
  $("#paymentReceipt").onchange = e => {
    $("#receiptFileName").textContent = e.target.files[0]?.name || translateSentence("No file chosen");
  };
}

async function iPaid(key) {
  if (paying) return; paying = true;
  try {
    let proofUrl = "";
    const receipt = $("#paymentReceipt")?.files?.[0];
    if (receipt) {
      if (receipt.size > 5 * 1024 * 1024) throw new Error("The receipt must be smaller than 5 MB");
      $("#receiptStatus").textContent = "Uploading receipt...";
      const upload = await fetch(`${base}/orders/${encodeURIComponent(key)}/receipt`, {
        method: "POST",
        headers: {"Content-Type": receipt.type || "application/octet-stream"},
        body: receipt,
      });
      const uploaded = await upload.json().catch(() => ({}));
      if (!upload.ok) throw new Error(uploaded.detail || "Receipt upload failed");
      proofUrl = uploaded.url;
    }
    await api(`${base}/orders/${encodeURIComponent(key)}/paid`, "POST", {
      reference: $("#paymentReference")?.value.trim() || "",
      proof_url: proofUrl,
    });
    dlg.close(); toast("Thank you. The cashier is checking your payment."); window.scrollTo(0, 0);
  } catch (err) { toast(err.message); }
  paying = false; refresh();
}

async function cancelOrder(key) {
  if (!confirm("Cancel this order? Only do this if you have NOT paid.")) return;
  try { await api(`${base}/orders/${encodeURIComponent(key)}/cancel`, "POST"); if (dlg.open) dlg.close(); toast("Order cancelled"); }
  catch (err) { toast(err.message); }
  refresh();
}

$("#orders").onclick = e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.payOrder) { const o = S.orders.find(x => x.key === b.dataset.payOrder); if (o) showPayment(o); }
  if (b.dataset.cancelOrder) cancelOrder(b.dataset.cancelOrder);
};

async function refresh() {
  try {
    S = await api(`${base}?keys=${encodeURIComponent(keys.join(","))}&since=${seen}`);
    showNotices(S.notifications, {title: S.restaurant});
    seen = S.notifications.length ? S.notifications[S.notifications.length - 1].id : Math.max(seen, S.last_notification);
    store.set("seen-" + token, seen);
    if (view === "pay") return;  // do not redraw the payment screen while the customer is paying
    render();
  }
  catch (e) { toast(e.message); }
}
refresh(); setInterval(refresh, 3000);
