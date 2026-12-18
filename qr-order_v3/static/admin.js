let D, filled = false;
const dlg = $("#dlg"), sform = $("#sform");
const staff = staffLogin("/api/admin", d => {
  D = d;
  showMembership(d.membership);
  if (!filled) { for (const [k, v] of Object.entries(d.settings)) if (sform.elements[k]) sform.elements[k].value = v; showQr(); filled = true; }
  $("#dishes").innerHTML = d.menu.map(x => `<div class="card row"><div class="row">${x.image ? `<img class="thumb" src="${esc(x.image)}" alt="">` : ""}<div><b>${esc(x.name)}</b>
    <div class="muted">${esc(x.category)} · ${money(x.price)} · ${x.stock_limit === null ? "Unlimited stock" : "Stock: " + x.stock_remaining + " / " + x.stock_limit}</div></div></div>
    <div><button class="alt" data-edit="${x.id}">Edit</button> <button class="alt" data-del="${x.id}">Delete</button></div></div>`).join("");
  $("#qrs").innerHTML = d.tables.map(t => `<div class="card"><b>${esc(d.settings.restaurant)}</b><h2>Table ${esc(t.number)}</h2>${t.qr}
    <div>Scan to order and pay</div><a class="muted noprint" href="${esc(t.url)}" target="_blank">${esc(t.url)}</a><br>
    <button class="alt noprint" data-table="${t.id}">Delete</button></div>`).join("");
  const s = d.sales;
  $("#sales").innerHTML = `<div class="card"><div class="number">${money(s.revenue)}</div>${s.orders} paid orders today
    <div class="muted">Cancelled after payment, to refund: ${money(s.refunds)}</div>
    <div class="muted">Waiting for payment: ${money(s.pending)} · <a href="/cashier" target="_blank">open cashier screen</a></div>
    <div class="muted">Average time from payment to ready: ${s.avg_minutes === null ? "no data yet" : s.avg_minutes + " min"}</div></div>` +
    s.dishes.map(([n, q]) => `<div class="card row"><span>${esc(n)}</span><b>${q}</b></div>`).join("");
  translateWholeDocument();
}, ["owner"]);

// Membership: a warning only when it matters (ending within a week, in the grace days, or expired)
function showMembership(m) {
  const end = m.paid_until ? dateText(m.paid_until) : "";
  let text = "", cls = "warn";
  if (m.state === "grace") text = `${translateSentence("Your membership ended. Customers can still order for a few more days. Please pay to keep ordering open.")} (${end})`;
  else if (m.state === "expired") { text = `${translateSentence("Your membership has expired. Customers cannot place new orders. Contact the platform administrator to renew it.")} (${end})`; cls = "bad"; }
  else if (m.state === "active" && m.days_left <= 7) text = `${translateSentence("Your membership ends soon.")} ${translateSentence("Paid until")}: ${end}`;
  $("#membership").innerHTML = text ? `<div class="card ${cls}">${esc(text)}</div>` : "";
}

// ---------- staff accounts ----------
async function loadStaff() {
  try {
    const {staff: people} = await api("/api/admin/staff");
    $("#stafflist").innerHTML = people.map(p => `<div class="card"><div class="row"><b>${esc(p.name)} ${p.me ? "(you)" : ""}</b>
      <span class="badge ${p.active ? "ok" : "off-badge"}">${p.active ? "Active" : "Deactivated"}</span></div>
      <div class="muted">${esc(p.phone)} · ${translateSentence(ROLE_LABEL[p.role] || p.role)}</div>
      ${p.role === "owner" ? "" : `<div class="row" style="justify-content:flex-start;flex-wrap:wrap">
        <button class="alt" data-sactive="${p.id}" data-to="${p.active ? 0 : 1}">${p.active ? "Deactivate" : "Activate"}</button>
        <button class="alt" data-spass="${p.id}">Reset password</button>
        <button class="alt" data-sdel="${p.id}">Delete</button></div>`}</div>`).join("") +
      (people.length < 2 ? `<p class="muted">${translateSentence("No staff accounts yet. Add a cashier and a cook so they can sign in on their own phones.")}</p>` : "");
    translateWholeDocument($("#stafflist"));
  } catch (err) { toast(err.message); }
}
$("#staffform").onsubmit = async e => {
  e.preventDefault();
  const form = e.currentTarget;
  try {
    await api("/api/admin/staff", "POST", Object.fromEntries(new FormData(form)));
    form.reset(); toast("Staff account added"); loadStaff();
  } catch (err) { toast(err.message); }
};
$("#stafflist").onclick = async e => {
  const b = e.target.closest("button"); if (!b) return;
  try {
    if (b.dataset.sactive) {
      const on = b.dataset.to === "1";
      if (!on && !confirm(translateSentence("Deactivate this account? The person is signed out at once."))) return;
      await api(`/api/admin/staff/${b.dataset.sactive}/active`, "POST", {active: on});
    } else if (b.dataset.spass) {
      const password = prompt(translateSentence("New password for this person (at least 12 characters)"));
      if (!password) return;
      await api(`/api/admin/staff/${b.dataset.spass}/password`, "POST", {password});
      toast("Password updated. The person was signed out.");
    } else if (b.dataset.sdel) {
      if (!confirm(translateSentence("Delete this staff account?"))) return;
      await api(`/api/admin/staff/${b.dataset.sdel}`, "DELETE");
    } else return;
    loadStaff();
  } catch (err) { toast(err.message); }
};

// option groups as simple text:  Spice (one): Mild, Hot     Extras (many): Egg=4000, Extra beef=15000
const toText = opts => opts.map(g => `${g.name} (${g.type}): ` + g.choices.map(c => c.price ? `${c.name}=${c.price}` : c.name).join(", ")).join("\n");
function parseOptions(text) {
  return text.split("\n").map(l => l.trim()).filter(Boolean).map(line => {
    const m = line.match(/^(.+?)\s*\((one|many)\)\s*:\s*(.+)$/i);
    if (!m) throw new Error("Check this option line: " + line);
    return {name: m[1], type: m[2].toLowerCase(), choices: m[3].split(",").map(s => s.trim()).filter(Boolean).map(s => {
      const [name, price = "0"] = s.split("=").map(x => x.trim());
      const p = price.replace(/\s/g, "");
      if (!/^\d+$/.test(p)) throw new Error("Price must be a whole number: " + s);
      return {name, price: +p};
    })};
  });
}
// Shrink phone photos in the browser before uploading them.
async function uploadPhoto(file, maxSide = 600) {
  let bmp;
  try { bmp = await createImageBitmap(file); } catch { throw new Error("This file is not a photo the browser can open. Try a JPG or PNG."); }
  const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
  const cv = document.createElement("canvas");
  cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
  const g = cv.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(bmp, 0, 0, cv.width, cv.height);
  bmp.close();
  const blob = await new Promise(r => cv.toBlob(r, "image/jpeg", maxSide > 600 ? 0.92 : 0.75));
  const r = await fetch("/api/admin/upload", {method: "POST", headers: {"Content-Type": "image/jpeg"}, body: blob}).catch(() => null);
  if (!r) throw new Error("No connection to the restaurant server");
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Upload failed");
  return d.url;
}
function editDish(x) {
  dlg.innerHTML = `<form><h2>${x ? "Edit dish" : "New dish"}</h2>
    <label>Menu category <input id="c" list="catlist" required maxlength="40" autocomplete="off" placeholder="Choose or type a category">
    <datalist id="catlist">${[...new Set(["Salads", "Drinks", "Fried food", "Extras", ...D.menu.map(m => m.category)])].map(c => `<option value="${esc(c)}">`).join("")}</datalist></label>
    <div class="muted">Customers get a filter tab for each category used by a dish. Choose a suggestion or type a new category.</div><label>Name <input id="n" required maxlength="80"></label>
    <label>Price (UZS) <input id="p" type="number" min="0" required></label><label>Description <input id="de" maxlength="300"></label>
    <label>Stock limit (leave empty for unlimited) <input id="sl" type="number" min="0" max="100000" placeholder="Unlimited"></label>
    <div><b>Photo (optional)</b><div id="pv"></div>
      <input id="pf" type="file" accept="image/*" hidden>
      <div class="row"><button type="button" class="alt" id="pick">Choose photo from device</button><button type="button" class="alt" id="rmph" hidden>Remove photo</button></div></div>
    <label>Options, one group per line <textarea id="o" rows="4" placeholder="Spice (one): Mild, Hot&#10;Extras (many): Egg=4000"></textarea></label>
    <div class="row"><button>Save</button><button type="button" class="alt" id="cancel">Cancel</button></div></form>`;
  translateWholeDocument(dlg);
  let image = x ? x.image : "";
  const showPhoto = () => { $("#pv").innerHTML = image ? `<img class="pv" src="${esc(image)}" alt="">` : ""; $("#rmph").hidden = !image; $("#pick").textContent = t(image ? "Change photo" : "Choose photo from device"); };
  showPhoto();
  $("#pick").onclick = () => $("#pf").click();
  $("#rmph").onclick = () => { image = ""; showPhoto(); };
  $("#pf").onchange = async e => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    try { image = await uploadPhoto(f); showPhoto(); } catch (err) { toast(err.message); }
  };
  if (x) { $("#c").value = x.category; $("#n").value = x.name; $("#p").value = x.price; $("#de").value = x.description; $("#sl").value = x.stock_limit ?? ""; $("#o").value = toText(x.options); }
  $("#cancel").onclick = () => dlg.close();
  dlg.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    let options;
    try { options = parseOptions($("#o").value); } catch (err) { return toast(err.message); }
    const stockLimit = $("#sl").value === "" ? null : +$("#sl").value;
    const body = {category: $("#c").value.trim(), name: $("#n").value.trim(), price: +$("#p").value, description: $("#de").value, image, options, stock_limit: stockLimit};
    if (await staff.send("/api/admin/dishes" + (x ? "/" + x.id : ""), x ? "PUT" : "POST", body)) dlg.close();
  };
  dlg.showModal();
}
$("#addDish").onclick = () => editDish();
$("#export").onclick = () => {
  const dishes = D.menu.map(({id, available, ...d}) => d);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify({dishes}, null, 2)], {type: "application/json"}));
  a.download = "menu.json"; a.click();
};
$("#import").onclick = () => $("#file").click();
$("#file").onchange = async e => {
  const f = e.target.files[0]; e.target.value = ""; if (!f) return;
  let menu;
  try { menu = JSON.parse(await f.text()); } catch { return toast("This is not a valid JSON file"); }
  if (confirm("Replace the whole menu with this file?") && await staff.send("/api/admin/menu", "PUT", menu)) toast("Menu imported");
};
sform.onsubmit = async e => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(sform));
  try {
    await api("/api/admin/settings", "PUT", body);
    filled = false; await staff.load(); toast("Saved");
  } catch (err) { toast(err.message); }
};
$("#tform").onsubmit = async e => { e.preventDefault(); if (await staff.send("/api/admin/tables", "POST", {number: $("#tnum").value})) $("#tnum").value = ""; };
$("#app").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  const {tab, edit, del, table} = b.dataset;
  if (tab) {
    document.querySelectorAll("#app > section").forEach(s => s.hidden = s.id !== tab);
    document.querySelectorAll("[data-tab]").forEach(t => t.className = t === b ? "" : "alt");
    if (tab === "sales") staff.load();
    if (tab === "staff") loadStaff();
  }
  if (edit) editDish(D.menu.find(x => x.id === +edit));
  if (del && confirm("Delete this dish from the menu?")) staff.send("/api/admin/dishes/" + del, "DELETE");
  if (table && confirm("Delete this table? Its printed QR code will stop working.")) staff.send("/api/admin/tables/" + table, "DELETE");
});

// Restaurant payment QR: uploaded from the device, kept sharp (bigger size, higher quality)
function showQr() {
  const v = sform.elements.payment_qr.value;
  $("#qrpv").innerHTML = v ? `<img class="payment-qr" src="${esc(v)}" alt="Payment QR">` : "<div class='muted'>No QR uploaded yet.</div>";
  $("#qrrm").hidden = !v; $("#qrpick").textContent = v ? "Change QR photo" : "Upload QR photo";
}
$("#qrpick").onclick = () => $("#qrfile").click();
$("#qrrm").onclick = () => { sform.elements.payment_qr.value = ""; showQr(); };
$("#qrfile").onchange = async e => {
  const f = e.target.files[0]; e.target.value = ""; if (!f) return;
  try { sform.elements.payment_qr.value = await uploadPhoto(f, 1000); showQr(); toast("QR uploaded. Press Save settings."); }
  catch (err) { toast(err.message); }
};
