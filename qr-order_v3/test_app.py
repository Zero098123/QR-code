"""End-to-end check on a temporary database:  python test_app.py"""
import os, tempfile, uuid
os.environ["QR_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["PLATFORM_ADMIN_PHONE"] = "+998900000001"
os.environ["PLATFORM_ADMIN_PASSWORD"] = "platform-test-password"
os.environ["LEGACY_OWNER_PHONE"] = "+998900000002"
os.environ["LEGACY_OWNER_PASSWORD"] = "restaurant-test-password"
from fastapi.testclient import TestClient  # needs: pip install httpx
import app

c = TestClient(app.app)
anonymous = TestClient(app.app)
A = K = C = {}
assert c.post("/api/auth/login", json={"phone": "+998900000002",
                                       "password": "restaurant-test-password"}).status_code == 200
token = c.get("/api/admin", headers=A).json()["tables"][0]["url"].split("/")[-1]
T = f"/api/t/{token}"
noodle = {"dish_id": 1, "qty": 1, "choices": [["Wide"], ["Hot"], ["Egg"]]}
egg = {"dish_id": 5, "qty": 2, "choices": []}


def pay(**kw):
    body = {"request_id": uuid.uuid4().hex, "person": "Ali", "service": "pickup",
            "expected_total": 0, "items": [], **kw}
    return c.post(T + "/pay", json=body)


# own order, server price, double-tap protection
body = dict(request_id="same-request-1", items=[noodle], expected_total=42000)
first, again = pay(**body), pay(**body)
assert first.status_code == 200, first.text
assert first.json()["id"] == again.json()["id"] and first.json()["pickup_no"] == 1
assert pay(items=[noodle], expected_total=1).status_code == 409
assert pay(items=[{**noodle, "choices": [[], ["Hot"], []]}], expected_total=38000).status_code == 409

# shared table order
for who in ("Ali", "Vali"):
    assert c.post(T + "/cart", json={**egg, "person": who}).status_code == 200
cart = c.get(T).json()["cart"]
assert pay(shared=True, cart_ids=[cart[0]["id"]], expected_total=20000).status_code == 409
r = pay(shared=True, cart_ids=[i["id"] for i in cart], expected_total=20000)
assert r.status_code == 200 and r.json()["pickup_no"] == 2, r.text
assert c.get(T).json()["cart"] == [] and len(c.get(T).json()["orders"]) == 1

# Owner session gates restaurant operations; anonymous requests remain unauthorized.
assert anonymous.get("/api/kitchen").status_code == 401
assert anonymous.get("/api/admin").status_code == 401
assert c.post("/api/kitchen/dishes/5", json={"available": False}, headers=K).status_code == 200
assert pay(items=[egg], expected_total=10000).status_code == 409

# status flow
oid = first.json()["id"]
step = lambda s: c.post(f"/api/kitchen/orders/{oid}", json={"status": s}, headers=K).status_code
assert [step("done"), step("cooking"), step("ready"), step("cancelled"), step("done")] == [409, 200, 200, 409, 200]

# service mode set by admin is enforced
s = c.get("/api/admin", headers=A).json()["settings"]
assert c.put("/api/admin/settings", json={**s, "service_mode": "waiter"}, headers=A).status_code == 200
assert pay(items=[noodle], expected_total=42000).status_code == 409
assert pay(items=[noodle], expected_total=42000, service="waiter").status_code == 200

# swap in another restaurant's menu
new = {"dishes": [{"category": "Pizza", "name": "Margherita", "price": 60000}]}
assert c.put("/api/admin/menu", json=new, headers=A).status_code == 200
assert [d["name"] for d in c.get(T).json()["menu"]] == ["Margherita"]
sales = c.get("/api/admin", headers=A).json()["sales"]
assert sales["orders"] == 3 and sales["revenue"] == 104000, sales

# categories: new ones appear, spelling is shared; photos: only a real upload or link
dish = {"category": "salads", "name": "Green Salad", "price": 12000}
assert c.post("/api/admin/dishes", json=dish, headers=A).status_code == 200
assert c.post("/api/admin/dishes", json={**dish, "category": "  SALADS ", "name": "Tomato Salad"}, headers=A).status_code == 200
cats = [d["category"] for d in c.get(T).json()["menu"]]
assert cats.count("salads") == 2 and "SALADS" not in cats, cats
assert c.post("/api/admin/dishes", json={**dish, "image": "file:///etc/passwd"}, headers=A).status_code == 422
jpg = b"\xff\xd8\xff\xe0" + b"0" * 50
assert anonymous.post("/api/admin/upload", content=jpg).status_code == 401
assert c.post("/api/admin/upload", content=b"not an image", headers=A).status_code == 422
up = c.post("/api/admin/upload", content=jpg, headers=A)
assert up.status_code == 200, up.text
assert c.get(up.json()["url"]).content == jpg
assert c.post("/api/admin/dishes", json={**dish, "name": "With photo", "image": up.json()["url"]}, headers=A).status_code == 200

# ---------- restaurant QR payment: cashier confirms, kitchen only sees paid orders ----------
s = c.get("/api/admin", headers=A).json()["settings"]
ext = {**s, "service_mode": "both", "payment_mode": "external", "payment_provider": "Payme"}
assert c.put("/api/admin/settings", json=ext, headers=A).status_code == 422          # no QR yet
ext["payment_link"] = "https://payme.uz/example"
assert c.put("/api/admin/settings", json=ext, headers=A).status_code == 200
margherita = {"dish_id": c.get(T).json()["menu"][0]["id"], "qty": 2, "choices": []}

k_since = c.get("/api/kitchen", headers=K).json()["last_notification"]
c_since = c.get("/api/cashier", headers=C).json()["last_notification"]
o = pay(items=[margherita], expected_total=120000).json()
assert o["status"] == "pending_payment" and o["payment_status"] == "unpaid", o
assert o["items"][0]["line"] == 120000
kit = c.get(f"/api/kitchen?since={k_since}", headers=K).json()
assert all(x["id"] != o["id"] for x in kit["orders"]) and kit["notifications"] == []   # kitchen: nothing yet
assert c.get("/api/cashier", headers=K).status_code == 200                              # owner-only access

seen = c.get(T).json()["last_notification"]
receipt = c.post(f"{T}/orders/{o['key']}/receipt", content=jpg)
assert receipt.status_code == 200, receipt.text
assert anonymous.get(receipt.json()["url"]).status_code == 401
assert c.get(receipt.json()["url"]).content == jpg
r = c.post(f"{T}/orders/{o['key']}/paid",
            json={"reference": "TX-123", "proof_url": receipt.json()["url"]})
assert r.json()["payment_status"] == "awaiting_confirmation"
cash = c.get(f"/api/cashier?since={c_since}", headers=C).json()
assert cash["waiting"][0]["id"] == o["id"] and "TX-123" in cash["notifications"][0]["message"]
assert cash["waiting"][0]["proof_url"] == receipt.json()["url"]
assert c.post(f"{T}/orders/{o['key']}/cancel").status_code == 409                       # already claimed paid

assert c.post(f"/api/cashier/orders/{o['id']}", json={"decision": "confirm"}, headers=C).status_code == 200
assert c.post(f"/api/cashier/orders/{o['id']}", json={"decision": "confirm"}, headers=C).status_code == 409
kit = c.get(f"/api/kitchen?since={k_since}", headers=K).json()
assert [n["event"] for n in kit["notifications"]] == ["new_order"] and "#" in kit["notifications"][0]["message"]
assert any(x["id"] == o["id"] and x["status"] == "new" for x in kit["orders"])
for st in ("cooking", "ready"):
    assert c.post(f"/api/kitchen/orders/{o['id']}", json={"status": st}, headers=K).status_code == 200
cust = c.get(f"{T}?keys={o['key']}&since={seen}").json()
assert [n["event"] for n in cust["notifications"]] == ["order_accepted", "order_cooking", "order_ready"], cust["notifications"]
assert "counter" in cust["notifications"][-1]["message"]
other = c.get(f"{T}?keys=&since={seen}").json()["notifications"]
assert other == []                                                                      # other phones see nothing

# rejected payment -> cancelled, customer told
o2 = pay(items=[margherita], expected_total=120000).json()
c.post(f"{T}/orders/{o2['key']}/paid", json={})
assert c.post(f"/api/cashier/orders/{o2['id']}", json={"decision": "reject"}, headers=C).status_code == 200
cust = c.get(f"{T}?keys={o2['key']}&since={seen}").json()
assert cust["orders"][0]["status"] == "cancelled" and cust["notifications"][-1]["event"] == "order_cancelled"

# customer cancels before paying; unpaid orders expire
o3 = pay(items=[margherita], expected_total=120000).json()
assert c.post(f"{T}/orders/{o3['key']}/cancel").status_code == 200
o4 = pay(items=[margherita], expected_total=120000).json()
import db, time as _t
with db.tx() as con:
    con.execute("UPDATE orders SET created=? WHERE id=?", (_t.time() - 3600, o4["id"]))
assert c.get(f"{T}?keys={o4['key']}").json()["orders"][0]["status"] == "cancelled"

# stock limits reserve and restore quantities
stock_dish = {"category": "Drinks", "name": "Limited Cola", "price": 1000, "stock_limit": 2}
assert c.post("/api/admin/dishes", json=stock_dish, headers=A).status_code == 200
limited = c.get(T).json()["menu"]
limited = next(d for d in limited if d["name"] == "Limited Cola")
limited_item = {"dish_id": limited["id"], "qty": 2, "choices": []}
o_stock = pay(items=[limited_item], expected_total=2000).json()
assert o_stock["status"] == "pending_payment"
assert c.post(f"{T}/orders/{o_stock['key']}/cancel").status_code == 200
assert pay(items=[limited_item], expected_total=2000).status_code == 200
limited_now = next(d for d in c.get(T).json()["menu"] if d["name"] == "Limited Cola")
assert limited_now["stock_remaining"] == 0
assert pay(items=[{"dish_id": limited["id"], "qty": 1, "choices": []}], expected_total=1000).status_code == 409

# database rule: an unpaid order can never reach the kitchen
import sqlite3
o5 = pay(items=[margherita], expected_total=120000).json()
try:
    with db.tx() as con:
        con.execute("UPDATE orders SET status='new' WHERE id=?", (o5["id"],))
    raise AssertionError("unpaid order reached the kitchen")
except sqlite3.IntegrityError:
    pass
with db.tx() as con:
    hist = [r[0] for r in con.execute("SELECT to_status FROM order_events WHERE order_id=? ORDER BY id", (o["id"],))]
    assert hist == ["pending_payment", "new", "cooking", "ready"], hist
    assert con.execute("SELECT state FROM payments WHERE order_id=?", (o["id"],)).fetchone()[0] == "confirmed"

# ---------- account approval and tenant isolation ----------
platform = TestClient(app.app)
assert anonymous.get("/api/platform/restaurants").status_code == 401
assert c.get("/api/platform/restaurants").status_code == 403
assert platform.post("/api/auth/login", json={"phone": "+998900000001",
                                               "password": "platform-test-password"}).status_code == 200
signup = {
    "restaurant_name": "Second Restaurant",
    "name": "Second Owner",
    "phone": "+998900000003",
    "password": "second-restaurant-password",
}
assert anonymous.post("/api/auth/signup", json=signup).status_code == 202
assert anonymous.post("/api/auth/login", json={"phone": signup["phone"],
                                               "password": signup["password"]}).status_code == 403
pending = platform.get("/api/platform/restaurants").json()["restaurants"]
second = next(r for r in pending if r["owner_phone"] == signup["phone"])
assert second["status"] == "pending"
assert platform.post(f"/api/platform/restaurants/{second['id']}/approve", json={}).status_code == 200
second_owner = TestClient(app.app)
assert second_owner.post("/api/auth/login", json={"phone": signup["phone"],
                                                  "password": signup["password"]}).status_code == 200
second_state = second_owner.get("/api/admin").json()
assert second_state["settings"]["restaurant"] == "Second Restaurant"
assert second_state["menu"] == [] and second_state["tables"] == []
assert second_owner.post("/api/admin/tables", json={"number": "1"}).status_code == 200
assert second_owner.post("/api/admin/dishes", json={"category": "Pasta", "name": "Tenant Two Dish",
                                                    "price": 12345}).status_code == 200
assert second_owner.post("/api/admin/dishes", json={"category": "Pasta", "name": "Foreign Image",
                                                    "price": 1, "image": up.json()["url"]}).status_code == 422
assert [d["name"] for d in second_owner.get("/api/admin").json()["menu"]] == ["Tenant Two Dish"]
assert "Tenant Two Dish" not in [d["name"] for d in c.get("/api/admin").json()["menu"]]
assert c.get("/api/admin").json()["tables"][0]["url"].split("/")[-1] == token
assert second_owner.get("/api/admin").json()["tables"][0]["url"].split("/")[-1] != token
assert second_owner.get(receipt.json()["url"]).status_code == 404
second_token = second_owner.get("/api/admin").json()["tables"][0]["url"].split("/")[-1]
assert platform.post(f"/api/platform/restaurants/{second['id']}/status",
                     json={"status": "suspended"}).status_code == 200
assert second_owner.get("/api/admin").status_code == 403
assert second_owner.get(f"/api/t/{second_token}").status_code == 404
assert platform.post(f"/api/platform/restaurants/{second['id']}/status",
                     json={"status": "active"}).status_code == 200
assert second_owner.get("/api/admin").status_code == 200
assert second_owner.post("/api/auth/logout").status_code == 200
assert second_owner.get("/api/admin").status_code == 401
old_receipt_dir = app.UPLOAD_DIR / "receipts"
old_receipt_dir.mkdir(exist_ok=True)
(old_receipt_dir / "legacy.jpg").write_bytes(jpg)
assert anonymous.get("/uploads/receipts/legacy.jpg").status_code == 401
assert c.get("/uploads/receipts/legacy.jpg").content == jpg


# =====================================================================================
# v3: staff accounts and roles, one login, membership, platform console
# =====================================================================================
def login(client, phone, password):
    return client.post("/api/auth/login", json={"phone": phone, "password": password})

def new_client(phone, password):
    client = TestClient(app.app)
    assert login(client, phone, password).status_code == 200, phone
    return client

# ---- one login page: every role is told where its home is ----
r = login(TestClient(app.app), "+998900000001", "platform-test-password")
assert r.json() == {"ok": True, "role": "platform_admin", "home": "/platform"}, r.json()
r = login(TestClient(app.app), "+998900000002", "restaurant-test-password")
assert r.json()["home"] == "/admin" and r.json()["role"] == "owner"
me = c.get("/api/auth/me").json()
assert me["home"] == "/admin" and me["membership"]["state"] == "unlimited"          # original restaurant: no expiry
assert platform.get("/api/auth/me").json()["membership"] is None

# ---- owner creates staff; public sign-up can never create staff or a platform admin ----
staff_cashier = {"name": "Dilnoza", "phone": "+998901110001", "password": "cashier-long-password", "role": "cashier"}
staff_kitchen = {"name": "Bobur", "phone": "+998901110002", "password": "kitchen-long-password", "role": "kitchen"}
assert anonymous.post("/api/admin/staff", json=staff_cashier).status_code == 401
assert c.post("/api/admin/staff", json={**staff_cashier, "role": "owner"}).status_code == 422
assert c.post("/api/admin/staff", json={**staff_cashier, "role": "platform_admin"}).status_code == 422
assert c.post("/api/admin/staff", json={**staff_cashier, "password": "short"}).status_code == 422
assert c.post("/api/admin/staff", json=staff_cashier).status_code == 201
assert c.post("/api/admin/staff", json=staff_kitchen).status_code == 201
assert c.post("/api/admin/staff", json=staff_cashier).status_code == 409             # phone already used
assert c.post("/api/admin/staff", json={**staff_kitchen, "phone": "+998900000002"}).status_code == 409  # owner's phone

evil = {"restaurant_name": "Evil Cafe", "name": "Eve Hacker", "phone": "+998909990001",
        "password": "evil-long-password-1", "role": "platform_admin", "restaurant_id": 1}
assert anonymous.post("/api/auth/signup", json=evil).status_code == 202
with db.tx() as con:
    eve = con.execute("SELECT role,restaurant_id FROM users WHERE phone='+998909990001'").fetchone()
    assert eve["role"] == "owner" and eve["restaurant_id"] not in (None, 1), dict(eve)

cashier = new_client(staff_cashier["phone"], staff_cashier["password"])
kitchen = new_client(staff_kitchen["phone"], staff_kitchen["password"])
assert login(TestClient(app.app), staff_cashier["phone"], staff_cashier["password"]).json()["home"] == "/cashier"
assert login(TestClient(app.app), staff_kitchen["phone"], staff_kitchen["password"]).json()["home"] == "/kitchen"

# ---- each role reaches only its own screens ----
assert cashier.get("/api/cashier").status_code == 200 and kitchen.get("/api/kitchen").status_code == 200
for client, denied in ((cashier, ["/api/kitchen", "/api/admin", "/api/admin/staff", "/api/platform/restaurants"]),
                       (kitchen, ["/api/cashier", "/api/admin", "/api/admin/staff", "/api/platform/restaurants"])):
    for path in denied:
        assert client.get(path).status_code == 403, path
assert cashier.post("/api/admin/staff", json={**staff_kitchen, "phone": "+998901110009"}).status_code == 403
assert cashier.put("/api/admin/menu", json={"dishes": []}).status_code == 403
assert c.get("/api/cashier").status_code == 200 and c.get("/api/kitchen").status_code == 200   # owner sees all
people = c.get("/api/admin/staff").json()["staff"]
assert [p["role"] for p in people] == ["owner", "cashier", "kitchen"] and people[0]["me"] is True
assert "password_hash" not in str(people)

# ---- cashier and kitchen do real work; history records who did it ----
s_now = c.get("/api/admin", headers=A).json()["settings"]
assert c.put("/api/admin/settings", json={**s_now, "payment_mode": "external", "payment_provider": "Payme",
                                            "payment_link": "https://payme.uz/example"}, headers=A).status_code == 200
dish_now = c.get(T).json()["menu"][0]
item_now = {"dish_id": dish_now["id"], "qty": 1, "choices": []}
o = pay(items=[item_now], expected_total=dish_now["price"]).json()
rcpt = c.post(f"{T}/orders/{o['key']}/receipt", content=jpg).json()["url"]
c.post(f"{T}/orders/{o['key']}/paid", json={"reference": "S-1", "proof_url": rcpt})
assert cashier.get(rcpt).content == jpg                                   # cashier can open the receipt
assert kitchen.get(rcpt).status_code == 403                               # kitchen cannot
assert kitchen.post(f"/api/cashier/orders/{o['id']}", json={"decision": "confirm"}).status_code == 403
assert cashier.post(f"/api/cashier/orders/{o['id']}", json={"decision": "confirm"}).status_code == 200
assert cashier.post(f"/api/kitchen/orders/{o['id']}", json={"status": "cooking"}).status_code == 403
for st in ("cooking", "ready"):
    assert kitchen.post(f"/api/kitchen/orders/{o['id']}", json={"status": st}).status_code == 200
assert c.post(f"/api/kitchen/orders/{o['id']}", json={"status": "done"}).status_code == 200   # owner steps in
with db.tx() as con:
    events = [(r[0], r[1]) for r in con.execute(
        "SELECT to_status,actor FROM order_events WHERE order_id=? ORDER BY id", (o["id"],))]
    assert events == [("pending_payment", "customer"), ("new", "cashier"), ("cooking", "kitchen"),
                      ("ready", "kitchen"), ("done", "admin")], events
    who = con.execute("SELECT decided_by FROM payments WHERE order_id=? AND state='confirmed'", (o["id"],)).fetchone()[0]
    assert who == "Dilnoza (cashier)", who

# ---- deactivate / reactivate / reset password / delete ----
cashier_id = next(p["id"] for p in people if p["role"] == "cashier")
kitchen_id = next(p["id"] for p in people if p["role"] == "kitchen")
assert c.post(f"/api/admin/staff/{cashier_id}/active", json={"active": False}).status_code == 200
assert cashier.get("/api/cashier").status_code == 401                          # signed out at once
r = login(TestClient(app.app), staff_cashier["phone"], staff_cashier["password"])
assert r.status_code == 403 and "deactivated" in r.json()["detail"]
assert c.post(f"/api/admin/staff/{cashier_id}/active", json={"active": True}).status_code == 200
cashier = new_client(staff_cashier["phone"], staff_cashier["password"])
assert cashier.get("/api/cashier").status_code == 200

assert c.post(f"/api/admin/staff/{kitchen_id}/password", json={"password": "short"}).status_code == 422
assert c.post(f"/api/admin/staff/{kitchen_id}/password", json={"password": "brand-new-kitchen-pw"}).status_code == 200
assert kitchen.get("/api/kitchen").status_code == 401
assert login(TestClient(app.app), staff_kitchen["phone"], staff_kitchen["password"]).status_code == 401
kitchen = new_client(staff_kitchen["phone"], "brand-new-kitchen-pw")

# an owner can only manage their own restaurant's staff; the owner account itself is not editable here
owner_id = next(p["id"] for p in people if p["role"] == "owner")
assert second_owner.post("/api/auth/login", json={"phone": signup["phone"], "password": signup["password"]}).status_code == 200
assert second_owner.post(f"/api/admin/staff/{cashier_id}/active", json={"active": False}).status_code == 404
assert second_owner.delete(f"/api/admin/staff/{cashier_id}").status_code == 404
assert second_owner.post(f"/api/admin/staff/{kitchen_id}/password", json={"password": "hijack-long-password"}).status_code == 404
assert c.post(f"/api/admin/staff/{owner_id}/active", json={"active": False}).status_code == 404
assert c.delete(f"/api/admin/staff/{owner_id}").status_code == 404
assert second_owner.get("/api/admin/staff").json()["staff"][0]["name"] == "Second Owner"
assert all(p["name"] != "Dilnoza" for p in second_owner.get("/api/admin/staff").json()["staff"])
# staff are bound to their own restaurant's data
assert [p["role"] for p in c.get("/api/admin/staff").json()["staff"]] == ["owner", "cashier", "kitchen"]
second_cashier = {"name": "Second Cashier", "phone": "+998901110003", "password": "second-cashier-pw-1", "role": "cashier"}
assert second_owner.post("/api/admin/staff", json=second_cashier).status_code == 201
sc = new_client(second_cashier["phone"], second_cashier["password"])
assert sc.get("/api/cashier").json()["waiting"] == [] and sc.get("/api/cashier").json()["restaurant"] == "Second Restaurant"
assert sc.get(rcpt).status_code == 404                                         # not restaurant 1's receipt

assert c.delete(f"/api/admin/staff/{kitchen_id}").status_code == 200
assert kitchen.get("/api/kitchen").status_code == 401
assert login(TestClient(app.app), staff_kitchen["phone"], "brand-new-kitchen-pw").status_code == 401

# ---- change own password ----
me_pw = new_client(staff_cashier["phone"], staff_cashier["password"])
other_session = new_client(staff_cashier["phone"], staff_cashier["password"])
assert me_pw.post("/api/auth/password", json={"current_password": "wrong-password-here", "new_password": "another-long-password"}).status_code == 403
assert me_pw.post("/api/auth/password", json={"current_password": staff_cashier["password"], "new_password": "short"}).status_code == 422
assert me_pw.post("/api/auth/password", json={"current_password": staff_cashier["password"], "new_password": "another-long-password"}).status_code == 200
assert me_pw.get("/api/cashier").status_code == 200 and other_session.get("/api/cashier").status_code == 401
assert login(TestClient(app.app), staff_cashier["phone"], staff_cashier["password"]).status_code == 401
assert login(TestClient(app.app), staff_cashier["phone"], "another-long-password").status_code == 200

# ---- membership: trial on approval, grace days, ordering closes, paying reopens it ----
listing = platform.get("/api/platform/restaurants").json()
rest2 = next(r for r in listing["restaurants"] if r["id"] == second["id"])
assert rest2["membership"]["state"] == "active" and 13 <= rest2["membership"]["days_left"] <= 14, rest2["membership"]
assert listing["summary"]["active"] == 2 and listing["summary"]["pending"] == 1      # Eve's restaurant waits
eve_id = next(r["id"] for r in listing["restaurants"] if r["name"] == "Evil Cafe")
assert next(r for r in listing["restaurants"] if r["id"] == 1)["membership"]["state"] == "unlimited"

second_dish = second_owner.get("/api/admin").json()["menu"][0]
T2 = f"/api/t/{second_token}"
def order2(**kw):
    body = {"request_id": uuid.uuid4().hex, "person": "Guest", "service": "pickup", "expected_total": second_dish["price"],
            "items": [{"dish_id": second_dish["id"], "qty": 1, "choices": []}], **kw}
    return anonymous.post(T2 + "/pay", json=body)
assert anonymous.get(T2).json()["ordering"] == {"open": True, "state": "active"}
placed = order2()
assert placed.status_code == 200, placed.text                                          # open during the trial

def set_paid_until(restaurant_id, ts):
    with db.tx() as con:
        con.execute("UPDATE restaurants SET paid_until=? WHERE id=?", (ts, restaurant_id))

now_ts = _t.time()
set_paid_until(second["id"], now_ts - 1 * 86400)                                       # ended yesterday: grace
assert anonymous.get(T2).json()["ordering"] == {"open": True, "state": "grace"}
assert order2().status_code == 200
assert second_owner.get("/api/admin").json()["membership"]["state"] == "grace"
set_paid_until(second["id"], now_ts - (db.GRACE_DAYS + 1) * 86400)                     # grace used up: closed
assert anonymous.get(T2).json()["ordering"] == {"open": False, "state": "expired"}
r = order2()
assert r.status_code == 403 and "not taking orders" in r.json()["detail"], r.text
assert anonymous.post(T2 + "/cart", json={"dish_id": second_dish["id"], "qty": 1, "choices": [], "person": "Guest"}).status_code == 403
assert second_owner.get("/api/admin").json()["membership"]["state"] == "expired"        # the owner can still open admin
assert second_owner.get("/api/admin").status_code == 200 and sc.get("/api/cashier").status_code == 200  # in-flight work goes on
# an order placed before the shutdown keeps moving through the kitchen while ordering is closed
in_flight = placed.json()
assert in_flight["status"] == "new"
assert second_owner.post(f"/api/kitchen/orders/{in_flight['id']}", json={"status": "cooking"}).status_code == 200
assert anonymous.get(f"{T2}?keys={in_flight['key']}").json()["orders"][0]["status"] == "cooking"

# platform records a payment: extends from now (it was long overdue), reopens ordering
assert platform.post(f"/api/platform/restaurants/{second['id']}/payments", json={"amount": -5, "months": 1}).status_code == 422
assert platform.post(f"/api/platform/restaurants/{second['id']}/payments", json={"amount": 100, "months": 0}).status_code == 422
assert second_owner.post(f"/api/platform/restaurants/{second['id']}/payments", json={"amount": 1, "months": 1}).status_code == 403
assert platform.post(f"/api/platform/restaurants/{eve_id}/payments", json={"amount": 1, "months": 1}).status_code == 409   # still pending
r = platform.post(f"/api/platform/restaurants/{second['id']}/payments",
                  json={"amount": 300000, "months": 2, "note": "Payme transfer"})
assert r.status_code == 200, r.text
days = (r.json()["paid_until"] - _t.time()) / 86400
assert 58 <= days <= 63, days                                                          # two calendar months from now
assert anonymous.get(T2).json()["ordering"]["open"] is True and order2().status_code == 200
# paying early adds to the end date instead of wasting the remaining time
before = r.json()["paid_until"]
after = platform.post(f"/api/platform/restaurants/{second['id']}/payments", json={"amount": 150000, "months": 1}).json()["paid_until"]
assert 28 <= (after - before) / 86400 <= 31
assert platform.post(f"/api/platform/restaurants/{second['id']}/fee", json={"monthly_fee": 150000}).status_code == 200

detail = platform.get(f"/api/platform/restaurants/{second['id']}").json()
assert [p["amount"] for p in detail["payments"]] == [150000, 300000] and detail["payments"][1]["note"] == "Payme transfer"
assert detail["restaurant"]["membership"]["monthly_fee"] == 150000
this_month = __import__("datetime").date.today().isoformat()[:7]
# three orders went through (trial, grace, after renewal); the fourth was refused while ordering was closed
assert detail["months"][0] == {"month": this_month, "orders": 3}, detail["months"]
assert detail["restaurant"]["orders_this_month"] == 3 and detail["restaurant"]["orders_last_month"] == 0
assert [p["role"] for p in detail["people"]] == ["owner", "cashier"]
assert platform.get("/api/platform/restaurants/9999").status_code == 404
legacy = platform.get("/api/platform/restaurants/1").json()
assert legacy["restaurant"]["orders_this_month"] == sum(m["orders"] for m in legacy["months"] if m["month"] == this_month) > 0
assert platform.get("/api/platform/restaurants").json()["summary"]["membership_income_this_month"] == 450000

# ---- platform: status changes, remove / restore, audit log ----
assert platform.post(f"/api/platform/restaurants/{eve_id}/status", json={"status": "suspended"}).status_code == 409   # pending
assert platform.post(f"/api/platform/restaurants/{eve_id}/status", json={"status": "bogus"}).status_code == 422
assert platform.post(f"/api/platform/restaurants/{second['id']}/status", json={"status": "removed"}).status_code == 200
assert second_owner.get("/api/admin").status_code == 403 and sc.get("/api/cashier").status_code == 403
r = login(TestClient(app.app), second_cashier["phone"], second_cashier["password"])
assert r.status_code == 403, r.text
assert anonymous.get(T2).status_code == 404                                            # QR codes stop working
assert platform.post(f"/api/platform/restaurants/{second['id']}/status", json={"status": "active"}).status_code == 409  # restore goes via suspended
assert platform.post(f"/api/platform/restaurants/{second['id']}/status", json={"status": "suspended"}).status_code == 200   # restore
assert platform.post(f"/api/platform/restaurants/{second['id']}/status", json={"status": "active"}).status_code == 200
assert sc.get("/api/cashier").status_code == 200 and anonymous.get(T2).status_code == 200
assert platform.post(f"/api/platform/restaurants/{eve_id}/status", json={"status": "rejected"}).status_code == 200
assert platform.post(f"/api/platform/restaurants/{eve_id}/approve", json={}).status_code == 409

# owner support: temporary password
assert platform.post(f"/api/platform/restaurants/{second['id']}/owner-password", json={"password": "short"}).status_code == 422
assert second_owner.post(f"/api/platform/restaurants/{second['id']}/owner-password", json={"password": "temporary-long-pw-1"}).status_code == 403
assert platform.post(f"/api/platform/restaurants/{second['id']}/owner-password", json={"password": "temporary-long-pw-1"}).status_code == 200
assert second_owner.get("/api/admin").status_code == 401
assert login(TestClient(app.app), signup["phone"], signup["password"]).status_code == 401
assert login(TestClient(app.app), signup["phone"], "temporary-long-pw-1").status_code == 200

actions = [e["action"] for e in platform.get("/api/platform/audit").json()["entries"]]
for expected in ("approved", "payment_recorded", "fee_changed", "removed", "restored", "reactivated", "rejected",
                 "owner_password_reset", "staff_created", "staff_deactivated", "staff_deleted", "staff_password_reset"):
    assert expected in actions, (expected, actions)
assert c.get("/api/platform/audit").status_code == 403 and anonymous.get("/api/platform/audit").status_code == 401
assert "password" not in str(platform.get("/api/platform/audit").json()).lower().replace("password_reset", "")

# ---- pages exist ----
for path in ("/", "/login", "/signup", "/admin", "/cashier", "/kitchen", "/platform"):
    assert anonymous.get(path).status_code == 200, path

print("All tests passed")
