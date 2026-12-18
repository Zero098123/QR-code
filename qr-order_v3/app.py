"""QR table ordering demo. Run:  python app.py"""
import json
import hashlib
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import time
from datetime import date, datetime, timedelta
from typing import List, Literal

import qrcode
import qrcode.image.svg
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

import db

PORT = int(os.environ.get("PORT", 8000))
CART_TTL = 3 * 3600          # shared-cart items expire, so the next guests start clean
UNPAID_TTL = 30 * 60         # an order nobody paid for is cancelled after 30 minutes
MAX_UPLOAD = 3 * 1024 * 1024
UPLOAD_DIR = db.DB_PATH.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
PRIVATE_RECEIPT_DIR = db.DB_PATH.parent / "private-receipts"
PRIVATE_RECEIPT_DIR.mkdir(exist_ok=True)
MAX_RECEIPT = 5 * 1024 * 1024
db.init()
app = FastAPI(title="QR Table Ordering")
app.mount("/static", StaticFiles(directory=db.BASE / "static"), name="static")


# ---------- models ----------
class Choice(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    price: int = Field(0, ge=0, le=10_000_000)


class OptionGroup(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    type: Literal["one", "many"]
    choices: List[Choice] = Field(min_length=1, max_length=20)


class Dish(BaseModel):
    category: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    price: int = Field(ge=0, le=100_000_000)
    description: str = Field("", max_length=300)
    image: str = Field("", max_length=500)
    options: List[OptionGroup] = Field(default_factory=list, max_length=10)
    stock_limit: int | None = Field(default=None, ge=0, le=100_000)
    stock_remaining: int | None = Field(default=None, ge=0, le=100_000)

    @field_validator("category", "name")
    @classmethod
    def clean(cls, v):
        v = " ".join(v.split())
        if not v:
            raise ValueError("required")
        return v

    @field_validator("image")
    @classmethod
    def image_ok(cls, v):
        if v and not v.startswith(("/uploads/", "http://", "https://")):
            raise ValueError("bad photo")
        return v


class Item(BaseModel):
    dish_id: int
    qty: int = Field(ge=1, le=20)
    choices: List[List[str]] = Field(default_factory=list)  # one list per option group
    note: str = Field("", max_length=120)


class CartItem(Item):
    person: str = Field(min_length=1, max_length=30)


class OrderIn(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)  # stops double orders
    person: str = Field(min_length=1, max_length=30)
    service: Literal["pickup", "waiter"]
    expected_total: int
    shared: bool = False
    items: List[Item] = Field(default_factory=list, max_length=50)  # own order
    cart_ids: List[int] = Field(default_factory=list, max_length=100)  # table order


class PaidIn(BaseModel):
    reference: str = Field("", max_length=100)
    proof_url: str = Field("", max_length=500)


class Settings(BaseModel):
    restaurant: str = Field(min_length=1, max_length=60)
    service_mode: Literal["pickup", "waiter", "both"]
    public_url: str = Field("", max_length=200)
    payment_mode: Literal["demo", "external"] = "demo"
    payment_provider: str = Field("", max_length=60)
    payment_qr: str = Field("", max_length=500)
    payment_link: str = Field("", max_length=500)
    payment_instructions: str = Field("", max_length=300)

    @field_validator("payment_qr")
    @classmethod
    def payment_qr_ok(cls, v):
        if v and not v.startswith(("/uploads/", "http://", "https://")):
            raise ValueError("Payment QR must be an uploaded picture or a web link")
        return v

    @field_validator("payment_link")
    @classmethod
    def payment_link_ok(cls, v):
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("Payment app link must start with https://")
        return v


class TableIn(BaseModel):
    number: str = Field(min_length=1, max_length=10)


class MenuIn(BaseModel):
    dishes: List[Dish] = Field(max_length=500)


class StatusIn(BaseModel):
    status: Literal["cooking", "ready", "done", "cancelled"]


class AvailableIn(BaseModel):
    available: bool
    stock_remaining: int | None = Field(default=None, ge=0, le=100_000)


class DecisionIn(BaseModel):
    decision: Literal["confirm", "reject"]


class SignupIn(BaseModel):
    restaurant_name: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=7, max_length=24)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("restaurant_name", "name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("This field is required")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        normalized = re.sub(r"[\s()-]", "", value)
        digits = normalized[1:] if normalized.startswith("+") else normalized
        if not digits.isascii() or not digits.isdigit() or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a valid phone number")
        return normalized


class LoginIn(BaseModel):
    phone: str = Field(min_length=7, max_length=24)
    password: str = Field(min_length=1, max_length=128)


class RestaurantStatusIn(BaseModel):
    status: Literal["active", "suspended", "rejected", "removed"]


def clean_phone(value):
    normalized = re.sub(r"[\s()-]", "", value)
    digits = normalized[1:] if normalized.startswith("+") else normalized
    if not digits.isascii() or not digits.isdigit() or not 7 <= len(digits) <= 15:
        raise ValueError("Enter a valid phone number")
    return normalized


class StaffIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=7, max_length=24)
    password: str = Field(min_length=12, max_length=128)
    role: Literal["cashier", "kitchen"]

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Enter a name")
        return value

    @field_validator("phone")
    @classmethod
    def phone_ok(cls, value):
        return clean_phone(value)


class ActiveIn(BaseModel):
    active: bool


class NewPasswordIn(BaseModel):
    password: str = Field(min_length=12, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class MembershipPaymentIn(BaseModel):
    amount: int = Field(ge=0, le=1_000_000_000)
    months: int = Field(ge=1, le=24)
    note: str = Field("", max_length=200)


class FeeIn(BaseModel):
    monthly_fee: int = Field(ge=0, le=1_000_000_000)


# ---------- auth ----------
LOGIN_WINDOW = 60
LOGIN_MAX_FAILURES = 10
SESSION_TTL = 30 * 24 * 60 * 60
_login_failures = {}
_signup_attempts = {}


def _session_cookie(response, token):
    response.set_cookie(
        "qr_session", token, max_age=SESSION_TTL, httponly=True,
        secure=os.environ.get("COOKIE_SECURE", "").lower() in ("1", "true", "yes"),
        samesite="lax", path="/",
    )


def current_user(request: Request):
    token = request.cookies.get("qr_session", "")
    if not token:
        raise HTTPException(401, "Please sign in")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with db.tx() as con:
        row = con.execute(
            """SELECT u.id,u.name,u.phone,u.role,u.restaurant_id,r.name AS restaurant_name,
                      r.status AS restaurant_status,r.paid_until,r.monthly_fee,s.expires
               FROM sessions s JOIN users u ON u.id=s.user_id
               LEFT JOIN restaurants r ON r.id=u.restaurant_id
               WHERE s.token_hash=? AND s.expires>? AND u.active=1""", (token_hash, time.time())
        ).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in again")
    return dict(row)


def _restaurant_role(*roles):
    """Dependency: a signed-in user of one of these roles, of a restaurant that is active."""
    def dep(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "Your account does not have access to this page")
        if user["restaurant_status"] != "active":
            raise HTTPException(403, "This restaurant account is not active")
        return user
    return dep


owner_user = _restaurant_role("owner")                 # restaurant manager
cashier_user = _restaurant_role("owner", "cashier")
kitchen_user = _restaurant_role("owner", "kitchen")


def owner_auth(user=Depends(owner_user)):
    return user["restaurant_id"]


def kitchen_auth(user=Depends(kitchen_user)):
    return user["restaurant_id"]


def cashier_auth(user=Depends(cashier_user)):
    return user["restaurant_id"]


def admin_auth(user=Depends(owner_user)):
    return user["restaurant_id"]


def actor_of(user, staff_role):
    """Name stored in the order history: the staff role, or 'admin' when the manager did it."""
    return staff_role if user["role"] == staff_role else "admin"


def image_belongs_to_restaurant(image, restaurant_id):
    if not image.startswith("/uploads/"):
        return True
    parts = image.split("/")
    if len(parts) > 2 and parts[2].isdigit():
        return parts[2] == str(restaurant_id)
    return restaurant_id == 1


def platform_auth(user=Depends(current_user)):
    if user["role"] != "platform_admin":
        raise HTTPException(403, "Platform administrator access is required")
    return user


def _client_ip(request):
    return request.client.host if request.client else "?"


def _login_limited(request):
    ip = _client_ip(request)
    recent = [stamp for stamp in _login_failures.get(ip, [])
              if time.time() - stamp < LOGIN_WINDOW]
    if len(recent) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, "Too many sign-in attempts. Try again in a minute.")
    _login_failures[ip] = recent


def _record_login_failure(request):
    _login_failures.setdefault(_client_ip(request), []).append(time.time())


def _limit_signup(request):
    ip = _client_ip(request)
    recent = [stamp for stamp in _signup_attempts.get(ip, [])
              if time.time() - stamp < 3600]
    if len(recent) >= 10:
        raise HTTPException(429, "Too many registration attempts. Try again later.")
    _signup_attempts[ip] = recent + [time.time()]


# ---------- helpers ----------
def dish_out(r):
    return {**{k: r[k] for k in ("id", "category", "name", "price", "description", "image")},
            "options": json.loads(r["options"]), "available": bool(r["available"]),
            "stock_limit": r["stock_limit"], "stock_remaining": r["stock_remaining"]}


def all_dishes(con):
    return [dish_out(r) for r in con.execute("SELECT * FROM dishes WHERE deleted=0 ORDER BY id")]


def get_table(con, token):
    t = con.execute("SELECT * FROM tables WHERE token=?", (token,)).fetchone()
    if not t:
        raise HTTPException(404, "This table code is not valid. Please ask the staff.")
    return t


def price_item(con, item):
    """Validate one item against the live menu. Prices always come from the server."""
    r = con.execute("SELECT * FROM dishes WHERE id=? AND deleted=0", (item.dish_id,)).fetchone()
    if not r:
        raise HTTPException(409, "A dish in your cart was removed from the menu")
    if not r["available"]:
        raise HTTPException(409, f"Sorry, {r['name']} is not available now")
    if r["stock_remaining"] is not None and r["stock_remaining"] < item.qty:
        raise HTTPException(409, f"Sorry, only {r['stock_remaining']} {r['name']} left")
    groups = json.loads(r["options"])
    picked = item.choices or [[] for _ in groups]
    if len(picked) != len(groups):
        raise HTTPException(409, f"Options for {r['name']} changed. Please add it again.")
    unit, labels = r["price"], []
    for group, names in zip(groups, picked):
        prices = {c["name"]: c["price"] for c in group["choices"]}
        if (len(set(names)) != len(names) or any(n not in prices for n in names)
                or (group["type"] == "one" and len(names) != 1)):
            raise HTTPException(409, f"Please check the options for {r['name']} and add it again")
        unit += sum(prices[n] for n in names)
        labels += names
    return {"dish_id": r["id"], "name": r["name"], "qty": item.qty, "labels": labels,
            "note": item.note.strip(), "unit": unit, "line": unit * item.qty}


def cart_view(con, table_id):
    con.execute("DELETE FROM cart WHERE created < ?", (time.time() - CART_TTL,))
    out = []
    for r in con.execute("SELECT * FROM cart WHERE table_id=? ORDER BY id", (table_id,)).fetchall():
        item = Item(dish_id=r["dish_id"], qty=r["qty"], choices=json.loads(r["choices"]), note=r["note"])
        try:
            row = price_item(con, item)
        except HTTPException as e:
            d = con.execute("SELECT name FROM dishes WHERE id=?", (r["dish_id"],)).fetchone()
            row = {"name": d["name"] if d else "Removed dish", "qty": r["qty"], "labels": [],
                   "note": r["note"], "line": 0, "problem": e.detail}
        out.append({**row, "id": r["id"], "person": r["person"]})
    return out


def order_items(con, order_id):
    return [{"dish_id": i["dish_id"], "name": i["name"], "qty": i["qty"], "labels": json.loads(i["labels"]),
             "note": i["note"], "person": i["person"], "unit": i["unit_price"], "line": i["line_total"]}
            for i in con.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (order_id,))]


def order_out(con, r):
    o = {k: r[k] for k in ("id", "key", "pickup_no", "table_number", "person", "service", "total", "status",
                           "created", "day", "payment_method", "payment_status", "payment_reference",
                           "cancel_reason", "paid_at", "ready_at")}
    claim = con.execute(
        "SELECT proof_url FROM payments WHERE order_id=? AND state='claimed' ORDER BY id DESC LIMIT 1",
        (r["id"],),
    ).fetchone()
    proof_url = claim["proof_url"] if claim else ""
    return {**o, "shared": bool(r["shared"]), "items": order_items(con, r["id"]), "proof_url": proof_url}


def notify(con, order, recipient, event, message):
    con.execute("INSERT INTO notifications(order_id,recipient,event,message,created) VALUES(?,?,?,?,?)",
                (order["id"], recipient, event, message, time.time()))


def kitchen_message(o):
    where = "counter pickup" if o["service"] == "pickup" else f"bring to table {o['table_number']}"
    return f"New order #{o['pickup_no']} · table {o['table_number']} · {where}"


def reserve_order_stock(con, lines):
    quantities = {}
    for line in lines:
        quantities[line["dish_id"]] = quantities.get(line["dish_id"], 0) + line["qty"]
    for dish_id, qty in quantities.items():
        r = con.execute("SELECT name,stock_remaining,stock_limit FROM dishes WHERE id=?", (dish_id,)).fetchone()
        if r and r["stock_remaining"] is not None:
            if r["stock_remaining"] < qty:
                raise HTTPException(409, f"Sorry, only {r['stock_remaining']} {r['name']} left")
            con.execute("UPDATE dishes SET stock_remaining=stock_remaining-? WHERE id=?", (qty, dish_id))


def restore_order_stock(con, order_id):
    quantities = {}
    for r in con.execute("SELECT dish_id,qty FROM order_items WHERE order_id=?", (order_id,)):
        if r["dish_id"] is not None:
            quantities[r["dish_id"]] = quantities.get(r["dish_id"], 0) + r["qty"]
    for dish_id, qty in quantities.items():
        d = con.execute("SELECT stock_remaining,stock_limit FROM dishes WHERE id=?", (dish_id,)).fetchone()
        if d and d["stock_remaining"] is not None and d["stock_limit"] is not None:
            restored = min(d["stock_limit"], d["stock_remaining"] + qty)
            con.execute("UPDATE dishes SET stock_remaining=? WHERE id=?", (restored, dish_id))


STAMP = {"new": "paid_at", "cooking": "cooking_at", "ready": "ready_at", "done": "done_at",
         "cancelled": "cancelled_at"}


def change_status(con, order_id, new, actor, reason=""):
    """The only place an order's status changes: saves the time, the history and the notifications."""
    o = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    now = time.time()
    stamp = STAMP[new]
    con.execute(f"UPDATE orders SET status=?, {stamp}=COALESCE({stamp}, ?), cancel_reason=? WHERE id=?",
                (new, now, reason or o["cancel_reason"], order_id))
    con.execute("INSERT INTO order_events(order_id,from_status,to_status,actor,created) VALUES(?,?,?,?,?)",
                (order_id, o["status"], new, actor, now))
    if new == "cancelled" and o["status"] != "cancelled":
        restore_order_stock(con, order_id)
    n = o["pickup_no"]
    if new == "new":
        notify(con, o, "kitchen", "new_order", kitchen_message(o))      # kitchen: only new paid orders
        notify(con, o, "customer", "order_accepted",
               f"Payment received. Order #{n} was sent to the kitchen." if o["payment_method"] != "demo"
               else f"Order #{n} was sent to the kitchen.")
    elif new == "cooking":
        notify(con, o, "customer", "order_cooking", f"Order #{n} is being cooked.")
    elif new == "ready":
        notify(con, o, "customer", "order_ready",
               f"Order #{n} is ready. Please collect it at the counter." if o["service"] == "pickup"
               else f"Order #{n} is ready and is being brought to your table.")
    elif new == "cancelled":
        notify(con, o, "customer", "order_cancelled", f"Order #{n} was cancelled. {reason}".strip())


def expire_unpaid(con):
    """Cancel orders that were never paid, so they do not wait forever."""
    for r in con.execute("SELECT id FROM orders WHERE status='pending_payment' AND payment_status='unpaid' "
                         "AND created < ?", (time.time() - UNPAID_TTL,)).fetchall():
        change_status(con, r["id"], "cancelled", "system", "It was not paid within 30 minutes.")


def notifications_since(con, recipient, since, order_ids=None):
    """since = -1 means 'just tell me the newest id' (a screen that was just opened)."""
    last = con.execute("SELECT COALESCE(MAX(id),0) FROM notifications").fetchone()[0]
    if since < 0:
        return [], last
    sql, args = "SELECT * FROM notifications WHERE recipient=? AND id>?", [recipient, since]
    if order_ids is not None:
        if not order_ids:
            return [], last
        sql += f" AND order_id IN ({','.join('?' * len(order_ids))})"
        args += order_ids
    rows = con.execute(sql + " ORDER BY id LIMIT 50", args).fetchall()
    return [{"id": r["id"], "order_id": r["order_id"], "event": r["event"], "message": r["message"],
             "created": r["created"]} for r in rows], last


def lan_url():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # sends nothing; only picks the network card
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return f"http://{ip}:{PORT}"


def site_url(request):
    """Address customers should scan. On a laptop this is the Wi-Fi address; behind a host such as
    Render it is the public website address taken from the request the owner is making."""
    host = (request.headers.get("host") or "").strip()
    name = host.split(":")[0].lower()
    if not host or name in ("localhost", "127.0.0.1", "::1", "[::1]") or name.startswith(("10.", "192.168.", "172.")):
        return lan_url()
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    if proto not in ("http", "https"):
        proto = "https"
    return f"{proto}://{host}"


# ---------- pages ----------
def page(name):
    return FileResponse(db.BASE / "static" / name, headers={"Cache-Control": "no-cache"})


@app.get("/")
def home():
    return page("index.html")


@app.get("/signup")
def signup_page():
    return page("signup.html")


@app.api_route("/healthz", methods=["GET", "HEAD"], include_in_schema=False)
def healthz():
    return {"ok": True}


@app.get("/login")
def login_page():
    return page("login.html")


@app.get("/platform")
def platform_page():
    return page("platform.html")


@app.post("/api/auth/signup", status_code=202)
def signup(body: SignupIn, request: Request):
    _limit_signup(request)
    with db.tx() as con:
        try:
            cur = con.execute(
                "INSERT INTO restaurants(name,status,created) VALUES(?,'pending',?)",
                (body.restaurant_name, time.time()),
            )
            restaurant_id = cur.lastrowid
            password_hash, salt = db.hash_password(body.password)
            con.execute(
                "INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) "
                "VALUES(?,?,?,?,'owner',?,?)",
                (body.name, body.phone, password_hash, salt, restaurant_id, time.time()),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "An account with this phone number already exists")
    return {"status": "pending", "message": "Your request was submitted for approval."}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    phone = re.sub(r"[\s()-]", "", body.phone)
    _login_limited(request)
    with db.tx() as con:
        row = con.execute(
            """SELECT u.id,u.password_hash,u.password_salt,u.role,u.restaurant_id,u.active,
                      r.status AS restaurant_status
               FROM users u LEFT JOIN restaurants r ON r.id=u.restaurant_id WHERE u.phone=?""",
            (phone,),
        ).fetchone()
    candidate, _ = db.hash_password(body.password, row["password_salt"] if row else "00" * 16)
    if not row or not secrets.compare_digest(candidate, row["password_hash"]):
        _record_login_failure(request)
        raise HTTPException(401, "Phone number or password is incorrect")
    if not row["active"]:
        raise HTTPException(403, "This account was deactivated. Please ask your restaurant manager.")
    if row["role"] != "platform_admin" and row["restaurant_status"] != "active":
        if row["restaurant_status"] == "pending":
            raise HTTPException(403, "Your restaurant account is awaiting approval")
        if row["restaurant_status"] == "suspended":
            raise HTTPException(403, "This restaurant account is suspended. Please contact the platform administrator.")
        raise HTTPException(403, "Your restaurant account is not active")
    token = secrets.token_urlsafe(32)
    with db.tx() as con:
        previous = request.cookies.get("qr_session", "")
        if previous:
            con.execute("DELETE FROM sessions WHERE token_hash=?",
                        (hashlib.sha256(previous.encode()).hexdigest(),))
        con.execute("INSERT INTO sessions(token_hash,user_id,expires,created) VALUES(?,?,?,?)",
                    (hashlib.sha256(token.encode()).hexdigest(), row["id"], time.time() + SESSION_TTL, time.time()))
        con.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
    _session_cookie(response, token)
    return {"ok": True, "role": row["role"], "home": db.ROLE_HOME[row["role"]]}


@app.get("/api/auth/me")
def auth_me(user=Depends(current_user)):
    return {"name": user["name"], "phone": user["phone"], "role": user["role"],
            "home": db.ROLE_HOME[user["role"]],
            "restaurant_id": user["restaurant_id"], "restaurant_name": user["restaurant_name"],
            "restaurant_status": user["restaurant_status"],
            "membership": (db.membership_info(user["paid_until"], user["monthly_fee"])
                           if user["restaurant_id"] else None)}


@app.post("/api/auth/password")
def change_password(body: ChangePasswordIn, request: Request, user=Depends(current_user)):
    """Any signed-in user changes their own password. Their other sessions are signed out."""
    _login_limited(request)
    with db.tx() as con:
        row = con.execute("SELECT password_hash,password_salt FROM users WHERE id=?", (user["id"],)).fetchone()
        candidate, _ = db.hash_password(body.current_password, row["password_salt"])
        if not secrets.compare_digest(candidate, row["password_hash"]):
            _record_login_failure(request)
            raise HTTPException(403, "Your current password is incorrect")
        new_hash, salt = db.hash_password(body.new_password)
        con.execute("UPDATE users SET password_hash=?,password_salt=? WHERE id=?", (new_hash, salt, user["id"]))
        keep = hashlib.sha256(request.cookies.get("qr_session", "").encode()).hexdigest()
        con.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user["id"], keep))
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get("qr_session", "")
    if token:
        with db.tx() as con:
            con.execute("DELETE FROM sessions WHERE token_hash=?",
                        (hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie("qr_session", path="/", httponly=True, samesite="lax")
    return {"ok": True}


@app.get("/uploads/{file_path:path}")
def uploaded_file(file_path: str, request: Request):
    parts = Path(file_path).parts
    if (not parts or Path(file_path).is_absolute()
            or not re.fullmatch(r"[A-Za-z0-9._/-]+", file_path)
            or any(part in ("", ".", "..") for part in parts)):
        raise HTTPException(404, "File not found")
    path = (UPLOAD_DIR / Path(*parts)).resolve()
    try:
        inside_uploads = os.path.commonpath((str(UPLOAD_DIR.resolve()), str(path))) == str(UPLOAD_DIR.resolve())
    except ValueError:
        inside_uploads = False
    if not inside_uploads:
        raise HTTPException(404, "File not found")
    suffix = path.suffix.lower()
    media_type = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                  ".webp": "image/webp", ".pdf": "application/pdf"}.get(suffix)
    if not media_type or not path.is_file():
        raise HTTPException(404, "File not found")
    private_receipt = "receipts" in [part.lower() for part in parts]
    if private_receipt:
        user = current_user(request)
        expected_restaurant = int(parts[0]) if parts[0].isdigit() else 1
        if (user["role"] not in ("owner", "cashier") or user["restaurant_status"] != "active"
                or user["restaurant_id"] != expected_restaurant):
            raise HTTPException(404, "File not found")
    return Response(path.read_bytes(), media_type=media_type,
                    headers={"Cache-Control": "private, no-store" if private_receipt else "public, max-age=3600",
                             "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline"})


def _restaurant_row(row):
    """One restaurant as the platform console shows it."""
    this_month = date.today().isoformat()[:7]
    previous = (date.today().replace(day=1) - timedelta(days=1)).isoformat()[:7]
    months = db.monthly_orders(row["id"], 2)
    return {"id": row["id"], "name": row["name"], "status": row["status"], "created": row["created"],
            "reviewed": row["reviewed"], "owner_name": row["owner_name"], "owner_phone": row["owner_phone"],
            "staff_count": row["staff_count"],
            "membership": db.membership_info(row["paid_until"], row["monthly_fee"]),
            "orders_this_month": months.get(this_month, 0), "orders_last_month": months.get(previous, 0)}


RESTAURANT_LIST_SQL = """SELECT r.id,r.name,r.status,r.created,r.reviewed,r.paid_until,r.monthly_fee,
          o.name AS owner_name,o.phone AS owner_phone,
          (SELECT COUNT(*) FROM users s WHERE s.restaurant_id=r.id AND s.role IN ('cashier','kitchen')) AS staff_count
   FROM restaurants r LEFT JOIN users o ON o.restaurant_id=r.id AND o.role='owner'"""


@app.get("/api/platform/restaurants")
def platform_restaurants(user=Depends(platform_auth)):
    with db.tx() as con:
        rows = con.execute(
            RESTAURANT_LIST_SQL + """ ORDER BY CASE r.status WHEN 'pending' THEN 0 WHEN 'active' THEN 1
               WHEN 'suspended' THEN 2 ELSE 3 END, r.created DESC""").fetchall()
        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
        income = con.execute("SELECT COALESCE(SUM(amount),0) FROM subscription_payments WHERE created>=?",
                             (month_start,)).fetchone()[0]
    restaurants = [_restaurant_row(row) for row in rows]
    live = [r for r in restaurants if r["status"] == "active"]
    summary = {
        "active": len(live),
        "pending": sum(r["status"] == "pending" for r in restaurants),
        "suspended": sum(r["status"] == "suspended" for r in restaurants),
        "needs_attention": sum(r["membership"]["state"] in ("grace", "expired")
                               or (r["membership"]["days_left"] is not None and r["membership"]["days_left"] <= 7)
                               for r in live),
        "orders_this_month": sum(r["orders_this_month"] for r in restaurants),
        "membership_income_this_month": income,
    }
    return {"restaurants": restaurants, "summary": summary}


@app.get("/api/platform/restaurants/{restaurant_id}")
def platform_restaurant(restaurant_id: int, user=Depends(platform_auth)):
    with db.tx() as con:
        row = con.execute(RESTAURANT_LIST_SQL + " WHERE r.id=?", (restaurant_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Restaurant account not found")
        payments = con.execute(
            """SELECT amount,months,paid_until_after,note,recorded_by,created FROM subscription_payments
               WHERE restaurant_id=? ORDER BY id DESC LIMIT 24""", (restaurant_id,)).fetchall()
        staff = con.execute(
            """SELECT name,phone,role,active FROM users WHERE restaurant_id=?
               ORDER BY role<>'owner', id""", (restaurant_id,)).fetchall()
    return {"restaurant": _restaurant_row(row),
            "months": [{"month": m, "orders": n} for m, n in db.monthly_orders(restaurant_id, 12).items()],
            "payments": [dict(r) for r in payments], "people": [dict(r) for r in staff]}


@app.post("/api/platform/restaurants/{restaurant_id}/approve")
def platform_approve(restaurant_id: int, user=Depends(platform_auth)):
    try:
        db.approve_restaurant(restaurant_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    with db.tx() as con:
        db.audit(con, user, "approved", restaurant_id, f"{db.TRIAL_DAYS}-day trial started")
    return {"ok": True}


# status changes the platform administrator may make: new status -> allowed current statuses
STATUS_FROM = {"active": ("suspended",), "suspended": ("active", "removed"),
               "rejected": ("pending",), "removed": ("active", "suspended")}
STATUS_ACTION = {("suspended", "active"): "reactivated", ("active", "suspended"): "suspended",
                 ("pending", "rejected"): "rejected", ("active", "removed"): "removed",
                 ("suspended", "removed"): "removed", ("removed", "suspended"): "restored"}


@app.post("/api/platform/restaurants/{restaurant_id}/status")
def platform_set_status(restaurant_id: int, body: RestaurantStatusIn, user=Depends(platform_auth)):
    with db.tx() as con:
        row = con.execute("SELECT status FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Restaurant account not found")
        if row["status"] not in STATUS_FROM[body.status]:
            raise HTTPException(409, f"A {row['status']} restaurant cannot be changed to {body.status}")
        con.execute("UPDATE restaurants SET status=?,reviewed=? WHERE id=?",
                    (body.status, time.time(), restaurant_id))
        db.audit(con, user, STATUS_ACTION[(row["status"], body.status)], restaurant_id)
    return {"ok": True}


@app.post("/api/platform/restaurants/{restaurant_id}/payments")
def platform_record_payment(restaurant_id: int, body: MembershipPaymentIn, user=Depends(platform_auth)):
    """Record a membership payment received from a restaurant and extend its paid-until date."""
    try:
        paid_until = db.record_subscription_payment(restaurant_id, body.amount, body.months,
                                                    body.note.strip(), user["name"])
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    with db.tx() as con:
        db.audit(con, user, "payment_recorded", restaurant_id,
                 f"{body.amount:,} UZS for {body.months} month(s); paid until "
                 f"{datetime.fromtimestamp(paid_until).date().isoformat()}")
    return {"ok": True, "paid_until": paid_until}


@app.post("/api/platform/restaurants/{restaurant_id}/fee")
def platform_set_fee(restaurant_id: int, body: FeeIn, user=Depends(platform_auth)):
    with db.tx() as con:
        cur = con.execute("UPDATE restaurants SET monthly_fee=? WHERE id=?", (body.monthly_fee, restaurant_id))
        if not cur.rowcount:
            raise HTTPException(404, "Restaurant account not found")
        db.audit(con, user, "fee_changed", restaurant_id, f"{body.monthly_fee:,} UZS per month")
    return {"ok": True}


@app.post("/api/platform/restaurants/{restaurant_id}/owner-password")
def platform_reset_owner_password(restaurant_id: int, body: NewPasswordIn, user=Depends(platform_auth)):
    """Support tool: the owner forgot the password. Give them this temporary one; they should change it."""
    with db.tx() as con:
        owner = con.execute("SELECT id FROM users WHERE restaurant_id=? AND role='owner'", (restaurant_id,)).fetchone()
        if not owner:
            raise HTTPException(404, "This restaurant has no owner account")
        password_hash, salt = db.hash_password(body.password)
        con.execute("UPDATE users SET password_hash=?,password_salt=? WHERE id=?", (password_hash, salt, owner["id"]))
        con.execute("DELETE FROM sessions WHERE user_id=?", (owner["id"],))
        db.audit(con, user, "owner_password_reset", restaurant_id)
    return {"ok": True}


@app.get("/api/platform/audit")
def platform_audit(user=Depends(platform_auth)):
    with db.tx() as con:
        rows = con.execute(
            """SELECT a.id,a.user_name,a.role,a.action,a.restaurant_id,r.name AS restaurant_name,a.detail,a.created
               FROM audit_log a LEFT JOIN restaurants r ON r.id=a.restaurant_id
               ORDER BY a.id DESC LIMIT 60""").fetchall()
    return {"entries": [dict(r) for r in rows]}


@app.get("/t/{token}")
def customer_page(token: str):
    return page("customer.html")


@app.get("/kitchen")
def kitchen_page():
    return page("kitchen.html")


@app.get("/cashier")
def cashier_page():
    return page("cashier.html")


@app.get("/admin")
def admin_page():
    return page("admin.html")


# ---------- customer ----------
def own_order(con, token, key):
    t = get_table(con, token)
    o = con.execute("SELECT * FROM orders WHERE key=? AND table_id=?", (key, t["id"])).fetchone()
    if not o:
        raise HTTPException(404, "Order not found")
    return o


def customer_restaurant_id(token):
    restaurant_id = db.restaurant_for_table(token)
    if restaurant_id is None:
        raise HTTPException(404, "This table code is not valid. Please ask the staff.")
    return restaurant_id


def ordering_status(restaurant_id):
    """Ordering closes when the restaurant's membership ran out (after the grace days).
    Orders already placed can still be paid, cooked and collected."""
    state = db.restaurant_membership(restaurant_id)["state"]
    return {"open": state != "expired", "state": state}


def require_ordering_open(restaurant_id):
    if not ordering_status(restaurant_id)["open"]:
        raise HTTPException(403, "This restaurant is not taking orders right now. Please ask the staff.")


@app.get("/api/t/{token}")
def table_state(token: str, keys: str = "", since: int = -1):
    mine = [k for k in keys.split(",") if k][:30]
    restaurant_id = customer_restaurant_id(token)
    ordering = ordering_status(restaurant_id)
    with db.tenant_tx(restaurant_id) as con:
        expire_unpaid(con)
        t = get_table(con, token)
        s = db.get_settings(con)
        marks = ",".join("?" * len(mine)) or "''"
        # active shared orders of this table, plus this phone's own orders from today
        rows = con.execute(
            f"""SELECT * FROM orders WHERE day=? AND table_id=? AND
                ((shared=1 AND status NOT IN ('done','cancelled')) OR key IN ({marks}))
                ORDER BY id DESC""", (date.today().isoformat(), t["id"], *mine)).fetchall()
        my_ids = [r["id"] for r in con.execute(f"SELECT id FROM orders WHERE key IN ({marks})", mine)]
        notes, last = notifications_since(con, "customer", since, my_ids)
        return {"restaurant": s["restaurant"], "service_mode": s["service_mode"], "table": t["number"],
                "ordering": ordering,
                "menu": all_dishes(con), "cart": cart_view(con, t["id"]),
                "payment": {"mode": s["payment_mode"], "provider": s["payment_provider"], "qr": s["payment_qr"],
                            "link": s["payment_link"], "instructions": s["payment_instructions"]},
                "orders": [order_out(con, r) for r in rows],
                "notifications": notes, "last_notification": last}


@app.post("/api/t/{token}/cart")
def cart_add(token: str, item: CartItem):
    restaurant_id = customer_restaurant_id(token)
    require_ordering_open(restaurant_id)
    with db.tenant_tx(restaurant_id) as con:
        t = get_table(con, token)
        price_item(con, item)
        if con.execute("SELECT COUNT(*) FROM cart WHERE table_id=?", (t["id"],)).fetchone()[0] >= 100:
            raise HTTPException(409, "The table cart is full")
        con.execute("INSERT INTO cart(table_id,person,dish_id,qty,choices,note,created) VALUES(?,?,?,?,?,?,?)",
                    (t["id"], item.person.strip(), item.dish_id, item.qty, json.dumps(item.choices),
                     item.note, time.time()))
    return {"ok": True}


@app.delete("/api/t/{token}/cart/{item_id}")
def cart_remove(token: str, item_id: int):
    restaurant_id = customer_restaurant_id(token)
    with db.tenant_tx(restaurant_id) as con:
        t = get_table(con, token)
        con.execute("DELETE FROM cart WHERE id=? AND table_id=?", (item_id, t["id"]))
    return {"ok": True}


@app.post("/api/t/{token}/pay")
def place_order(token: str, body: OrderIn):
    """Creates the order and gives it a number.
    demo mode:     paid at once, goes straight to the kitchen.
    external mode: waits for payment (restaurant QR); the cashier confirms, then the kitchen gets it."""
    restaurant_id = customer_restaurant_id(token)
    require_ordering_open(restaurant_id)
    with db.tenant_tx(restaurant_id) as con:
        t = get_table(con, token)
        old = con.execute("SELECT * FROM orders WHERE request_id=?", (body.request_id,)).fetchone()
        if old:
            if old["table_id"] != t["id"]:
                raise HTTPException(409, "Please try again")
            return order_out(con, old)
        settings = db.get_settings(con)
        mode = settings["service_mode"]
        if mode != "both" and body.service != mode:
            raise HTTPException(409, "That service option was just changed. Please check and pay again.")
        if body.shared:
            rows = con.execute("SELECT * FROM cart WHERE table_id=? ORDER BY id", (t["id"],)).fetchall()
            if sorted(r["id"] for r in rows) != sorted(body.cart_ids):
                raise HTTPException(409, "The table order changed. Please check it and pay again.")
            lines = [{**price_item(con, Item(dish_id=r["dish_id"], qty=r["qty"],
                                              choices=json.loads(r["choices"]), note=r["note"])),
                      "person": r["person"]} for r in rows]
        else:
            lines = [{**price_item(con, i), "person": body.person.strip()} for i in body.items]
        if not lines:
            raise HTTPException(409, "Your cart is empty")
        total = sum(line["line"] for line in lines)
        if total != body.expected_total:
            raise HTTPException(409, "Prices changed. Please check your cart and pay again.")
        reserve_order_stock(con, lines)
        today = date.today().isoformat()
        number = con.execute("SELECT COALESCE(MAX(pickup_no),0)+1 FROM orders WHERE day=?", (today,)).fetchone()[0]
        method = "restaurant_qr" if settings["payment_mode"] == "external" else "demo"
        now = time.time()
        cur = con.execute(
            """INSERT INTO orders(key,request_id,day,pickup_no,table_id,table_number,person,shared,service,
               total,status,payment_method,payment_status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (secrets.token_urlsafe(12), body.request_id, today, number, t["id"], t["number"],
             body.person.strip(), int(body.shared), body.service, total, "pending_payment", method, "unpaid", now))
        oid = cur.lastrowid
        for line in lines:
            con.execute(
                """INSERT INTO order_items(order_id,dish_id,name,unit_price,qty,labels,note,person,line_total)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (oid, line["dish_id"], line["name"], line["unit"], line["qty"], json.dumps(line["labels"]),
                 line["note"], line["person"], line["line"]))
        con.execute("INSERT INTO order_events(order_id,from_status,to_status,actor,created) VALUES(?,?,?,?,?)",
                    (oid, None, "pending_payment", "customer", now))
        if body.shared:
            con.execute("DELETE FROM cart WHERE table_id=?", (t["id"],))
        if method == "demo":
            con.execute("UPDATE orders SET payment_status='paid' WHERE id=?", (oid,))
            con.execute("INSERT INTO payments(order_id,method,amount,state,decided_by,created,decided_at) "
                        "VALUES(?,?,?,?,?,?,?)", (oid, "demo", total, "confirmed", "system", now, now))
            change_status(con, oid, "new", "system")
        return order_out(con, con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone())


@app.post("/api/t/{token}/orders/{key}/paid")
def customer_says_paid(token: str, key: str, body: PaidIn):
    """Customer paid with the restaurant's QR in Payme / Click / bank app. The cashier must check it."""
    restaurant_id = customer_restaurant_id(token)
    with db.tenant_tx(restaurant_id) as con:
        o = own_order(con, token, key)
        if o["status"] != "pending_payment" or o["payment_status"] not in ("unpaid", "awaiting_confirmation"):
            return order_out(con, o)  # already handled (double tap)
        ref = body.reference.strip()
        expected_proof_pattern = rf"/api/receipts/{restaurant_id}/[a-f0-9]{{24}}\.(jpg|png|pdf)"
        if body.proof_url and not re.fullmatch(expected_proof_pattern, body.proof_url):
            raise HTTPException(422, "Invalid payment receipt upload")
        con.execute("UPDATE orders SET payment_status='awaiting_confirmation', payment_reference=? WHERE id=?",
                    (ref, o["id"]))
        con.execute(
            "INSERT INTO payments(order_id,method,amount,reference,proof_url,state,created) VALUES(?,?,?,?,?,?,?)",
            (o["id"], o["payment_method"], o["total"], ref, body.proof_url, "claimed", time.time()),
        )
        notify(con, o, "cashier", "payment_to_check",
               f"Check payment: order #{o['pickup_no']} · {o['total']:,} UZS · table {o['table_number']}"
               + (f" · ref {ref}" if ref else ""))
        return order_out(con, con.execute("SELECT * FROM orders WHERE id=?", (o["id"],)).fetchone())


@app.post("/api/t/{token}/orders/{key}/cancel")
def customer_cancel(token: str, key: str):
    restaurant_id = customer_restaurant_id(token)
    with db.tenant_tx(restaurant_id) as con:
        o = own_order(con, token, key)
        if o["status"] != "pending_payment" or o["payment_status"] != "unpaid":
            raise HTTPException(409, "This order can no longer be cancelled here. Please ask the staff.")
        change_status(con, o["id"], "cancelled", "customer", "Cancelled by you.")
    return {"ok": True}


@app.post("/api/t/{token}/orders/{key}/receipt")
async def upload_payment_receipt(token: str, key: str, request: Request):
    restaurant_id = customer_restaurant_id(token)
    with db.tenant_tx(restaurant_id) as con:
        o = own_order(con, token, key)
        if o["status"] != "pending_payment" or o["payment_status"] not in ("unpaid", "awaiting_confirmation"):
            raise HTTPException(409, "This payment claim can no longer accept a receipt")
    if int(request.headers.get("content-length") or 0) > MAX_RECEIPT:
        raise HTTPException(413, "The receipt is larger than 5 MB")
    data = await request.body()
    if len(data) > MAX_RECEIPT:
        raise HTTPException(413, "The receipt is larger than 5 MB")
    if data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif data.startswith(b"%PDF-"):
        ext = "pdf"
    else:
        raise HTTPException(422, "Please upload a JPG, PNG, or PDF receipt")
    name = secrets.token_hex(12) + "." + ext
    receipt_dir = PRIVATE_RECEIPT_DIR / str(restaurant_id)
    receipt_dir.mkdir(parents=True, exist_ok=True)
    (receipt_dir / name).write_bytes(data)
    return {"url": f"/api/receipts/{restaurant_id}/{name}"}


@app.get("/api/receipts/{receipt_restaurant_id}/{filename}")
def get_receipt(receipt_restaurant_id: int, filename: str,
                restaurant_id: int = Depends(cashier_auth)):
    if receipt_restaurant_id != restaurant_id or not re.fullmatch(r"[a-f0-9]{24}\.(jpg|png|pdf)", filename):
        raise HTTPException(404, "Receipt not found")
    path = PRIVATE_RECEIPT_DIR / str(restaurant_id) / filename
    if not path.is_file():
        raise HTTPException(404, "Receipt not found")
    media_type = {"jpg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}[filename.rsplit(".", 1)[1]]
    return Response(path.read_bytes(), media_type=media_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                             "Content-Disposition": "inline"})


# ---------- cashier ----------
@app.get("/api/cashier")
def cashier_state(since: int = -1, restaurant_id: int = Depends(cashier_auth)):
    with db.tenant_tx(restaurant_id) as con:
        expire_unpaid(con)
        s = db.get_settings(con)
        waiting = con.execute("SELECT * FROM orders WHERE status='pending_payment' ORDER BY "
                              "payment_status='awaiting_confirmation' DESC, id").fetchall()
        today = date.today().isoformat()
        confirmed = con.execute("SELECT * FROM orders WHERE day=? AND payment_method='restaurant_qr' "
                                "AND payment_status='paid' ORDER BY paid_at DESC LIMIT 20", (today,)).fetchall()
        notes, last = notifications_since(con, "cashier", since)
        return {"restaurant": s["restaurant"], "provider": s["payment_provider"],
                "waiting": [order_out(con, r) for r in waiting],
                "confirmed": [order_out(con, r) for r in confirmed],
                "notifications": notes, "last_notification": last}


@app.post("/api/cashier/orders/{order_id}")
def cashier_decide(order_id: int, body: DecisionIn, user=Depends(cashier_user)):
    restaurant_id = user["restaurant_id"]
    actor = actor_of(user, "cashier")
    decided_by = f"{user['name']} ({user['role']})"
    with db.tenant_tx(restaurant_id) as con:
        o = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o:
            raise HTTPException(404, "Order not found")
        if o["status"] != "pending_payment":
            raise HTTPException(409, "This order was already handled")
        now = time.time()
        if body.decision == "confirm":
            con.execute("UPDATE orders SET payment_status='paid' WHERE id=?", (order_id,))
            claim = con.execute("SELECT id FROM payments WHERE order_id=? AND state='claimed' ORDER BY id DESC",
                                (order_id,)).fetchone()
            if claim:
                con.execute("UPDATE payments SET state='confirmed', decided_by=?, decided_at=? WHERE id=?",
                            (decided_by, now, claim["id"]))
            else:  # customer paid but did not press "I have paid"
                con.execute("INSERT INTO payments(order_id,method,amount,state,decided_by,created,decided_at) "
                            "VALUES(?,?,?,?,?,?,?)", (order_id, o["payment_method"], o["total"], "confirmed",
                                                      decided_by, now, now))
            change_status(con, order_id, "new", actor)
        else:
            con.execute("UPDATE orders SET payment_status='rejected' WHERE id=?", (order_id,))
            con.execute("UPDATE payments SET state='rejected', decided_by=?, decided_at=? "
                        "WHERE order_id=? AND state='claimed'", (decided_by, now, order_id))
            change_status(con, order_id, "cancelled", actor,
                          "The payment was not found. Please talk to the staff.")
    return {"ok": True}


# ---------- kitchen (cook) ----------
@app.get("/api/kitchen")
def kitchen_state(since: int = -1, restaurant_id: int = Depends(kitchen_auth)):
    with db.tenant_tx(restaurant_id) as con:
        # unpaid orders (pending_payment) never appear here
        rows = con.execute("SELECT * FROM orders WHERE status IN ('new','cooking','ready') ORDER BY id").fetchall()
        notes, last = notifications_since(con, "kitchen", since)
        return {"restaurant": db.get_settings(con)["restaurant"],
                "orders": [order_out(con, r) for r in rows], "menu": all_dishes(con),
                "notifications": notes, "last_notification": last}


NEXT = {"new": {"cooking", "cancelled"}, "cooking": {"ready", "cancelled"}, "ready": {"done"}}


@app.post("/api/kitchen/orders/{order_id}")
def set_status(order_id: int, body: StatusIn, user=Depends(kitchen_user)):
    restaurant_id = user["restaurant_id"]
    actor = actor_of(user, "kitchen")
    with db.tenant_tx(restaurant_id) as con:
        r = con.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        if not r:
            raise HTTPException(404, "Order not found")
        if body.status not in NEXT.get(r["status"], set()):
            raise HTTPException(409, "This order was already updated")
        change_status(con, order_id, body.status, actor,
                      "Sorry, the kitchen cancelled it. Please ask the staff for your refund."
                      if body.status == "cancelled" else "")
    return {"ok": True}


@app.post("/api/kitchen/dishes/{dish_id}")
def set_available(dish_id: int, body: AvailableIn, restaurant_id: int = Depends(kitchen_auth)):
    """The kitchen controls manual availability and the remaining quantity."""
    with db.tenant_tx(restaurant_id) as con:
        r = con.execute("SELECT stock_limit FROM dishes WHERE id=? AND deleted=0", (dish_id,)).fetchone()
        if not r:
            raise HTTPException(404, "Dish not found")
        if body.stock_remaining is not None:
            cur = con.execute(
                "UPDATE dishes SET available=?,stock_limit=?,stock_remaining=? WHERE id=? AND deleted=0",
                (int(body.available), body.stock_remaining, body.stock_remaining, dish_id))
        else:
            cur = con.execute("UPDATE dishes SET available=? WHERE id=? AND deleted=0",
                              (int(body.available), dish_id))
        if not cur.rowcount:
            raise HTTPException(404, "Dish not found")
    return {"ok": True}


# ---------- admin (owner) ----------
@app.get("/api/admin")
def admin_state(request: Request, restaurant_id: int = Depends(admin_auth)):
    membership = db.restaurant_membership(restaurant_id)
    with db.tenant_tx(restaurant_id) as con:
        expire_unpaid(con)
        s = db.get_settings(con)
        base = (s["public_url"] or site_url(request)).rstrip("/")
        tables = []
        for t in con.execute("SELECT * FROM tables ORDER BY id").fetchall():
            url = f"{base}/t/{t['token']}"
            svg = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage).to_string().decode()
            tables.append({"id": t["id"], "number": t["number"], "url": url, "qr": svg})
        today = date.today().isoformat()
        one = lambda sql: con.execute(sql, (today,)).fetchone()[0]
        sold = con.execute(
            """SELECT i.name, SUM(i.qty) FROM order_items i JOIN orders o ON o.id=i.order_id
               WHERE o.day=? AND o.payment_status='paid' AND o.status!='cancelled'
               GROUP BY i.name ORDER BY SUM(i.qty) DESC""", (today,)).fetchall()
        avg = one("""SELECT AVG(ready_at - paid_at) FROM orders WHERE day=? AND ready_at IS NOT NULL""")
        sales = {
            "orders": one("SELECT COUNT(*) FROM orders WHERE day=? AND payment_status='paid' AND status!='cancelled'"),
            "revenue": one("SELECT COALESCE(SUM(total),0) FROM orders WHERE day=? AND payment_status='paid' "
                           "AND status!='cancelled'"),
            "refunds": one("SELECT COALESCE(SUM(total),0) FROM orders WHERE day=? AND status='cancelled' "
                           "AND payment_status='paid'"),
            "pending": one("SELECT COALESCE(SUM(total),0) FROM orders WHERE day=? AND status='pending_payment'"),
            "avg_minutes": round(avg / 60, 1) if avg else None,
            "dishes": [[r[0], r[1]] for r in sold]}
        safe_settings = {key: value for key, value in s.items()
                         if key not in ("kitchen_pin", "cashier_pin", "admin_pin")}
        membership["orders_this_month"] = con.execute(
            "SELECT COUNT(*) FROM orders WHERE substr(day,1,7)=? AND payment_status='paid' AND status<>'cancelled'",
            (today[:7],)).fetchone()[0]
        return {"settings": safe_settings, "menu": all_dishes(con), "tables": tables, "sales": sales,
                "membership": membership}


# ---------- admin (owner): staff accounts ----------
MAX_STAFF = 30


def _own_staff(con, restaurant_id, user_id):
    row = con.execute("SELECT id,name,role FROM users WHERE id=? AND restaurant_id=? AND role IN ('cashier','kitchen')",
                      (user_id, restaurant_id)).fetchone()
    if not row:
        raise HTTPException(404, "Staff account not found")
    return row


@app.get("/api/admin/staff")
def staff_list(user=Depends(owner_user)):
    with db.tx() as con:
        rows = con.execute(
            """SELECT id,name,phone,role,active,created FROM users WHERE restaurant_id=?
               ORDER BY role<>'owner', role, id""", (user["restaurant_id"],)).fetchall()
    return {"staff": [{**dict(r), "active": bool(r["active"]), "me": r["id"] == user["id"]} for r in rows]}


@app.post("/api/admin/staff", status_code=201)
def staff_create(body: StaffIn, user=Depends(owner_user)):
    with db.tx() as con:
        count = con.execute("SELECT COUNT(*) FROM users WHERE restaurant_id=? AND role IN ('cashier','kitchen')",
                            (user["restaurant_id"],)).fetchone()[0]
        if count >= MAX_STAFF:
            raise HTTPException(409, f"You can have at most {MAX_STAFF} staff accounts")
        password_hash, salt = db.hash_password(body.password)
        try:
            con.execute(
                "INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) "
                "VALUES(?,?,?,?,?,?,?)",
                (body.name, body.phone, password_hash, salt, body.role, user["restaurant_id"], time.time()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "An account with this phone number already exists")
        db.audit(con, user, "staff_created", user["restaurant_id"], f"{body.role}: {body.name}")
    return {"ok": True}


@app.post("/api/admin/staff/{user_id}/active")
def staff_set_active(user_id: int, body: ActiveIn, user=Depends(owner_user)):
    with db.tx() as con:
        member = _own_staff(con, user["restaurant_id"], user_id)
        con.execute("UPDATE users SET active=? WHERE id=?", (int(body.active), user_id))
        if not body.active:
            con.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))   # signed out at once
        db.audit(con, user, "staff_activated" if body.active else "staff_deactivated",
                 user["restaurant_id"], f"{member['role']}: {member['name']}")
    return {"ok": True}


@app.post("/api/admin/staff/{user_id}/password")
def staff_set_password(user_id: int, body: NewPasswordIn, user=Depends(owner_user)):
    with db.tx() as con:
        member = _own_staff(con, user["restaurant_id"], user_id)
        password_hash, salt = db.hash_password(body.password)
        con.execute("UPDATE users SET password_hash=?,password_salt=? WHERE id=?", (password_hash, salt, user_id))
        con.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        db.audit(con, user, "staff_password_reset", user["restaurant_id"], f"{member['role']}: {member['name']}")
    return {"ok": True}


@app.delete("/api/admin/staff/{user_id}")
def staff_delete(user_id: int, user=Depends(owner_user)):
    with db.tx() as con:
        member = _own_staff(con, user["restaurant_id"], user_id)
        con.execute("DELETE FROM users WHERE id=?", (user_id,))
        db.audit(con, user, "staff_deleted", user["restaurant_id"], f"{member['role']}: {member['name']}")
    return {"ok": True}


@app.put("/api/admin/settings")
def save_settings(body: Settings, restaurant_id: int = Depends(admin_auth)):
    if body.public_url and not body.public_url.startswith(("http://", "https://")):
        raise HTTPException(422, "Public address must start with http:// or https://")
    if body.payment_mode == "external" and not (body.payment_qr or body.payment_link):
        raise HTTPException(422, "Upload the restaurant's payment QR or enter its payment link first")
    if not image_belongs_to_restaurant(body.payment_qr, restaurant_id):
        raise HTTPException(422, "Choose a payment QR uploaded by this restaurant")
    with db.tenant_tx(restaurant_id) as con:
        for k, v in body.model_dump().items():
            con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (k, v))
    with db.tx() as con:
        con.execute("UPDATE restaurants SET name=? WHERE id=?", (body.restaurant, restaurant_id))
    return {"ok": True}


def canon(con, d):
    """Reuse the existing spelling of a category, so Drinks and drinks stay one tab."""
    row = con.execute("SELECT category FROM dishes WHERE deleted=0 AND lower(category)=lower(?) LIMIT 1",
                      (d["category"],)).fetchone()
    if row:
        d["category"] = row["category"]
    return d


@app.post("/api/admin/upload")
async def upload_photo(request: Request, restaurant_id: int = Depends(admin_auth)):
    """Receives a photo already shrunk to JPEG by the admin page (dish photos and the payment QR)."""
    if int(request.headers.get("content-length") or 0) > MAX_UPLOAD:
        raise HTTPException(413, "The photo is too large")
    data = await request.body()
    if len(data) > MAX_UPLOAD or not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(422, "Please choose a photo (JPG or PNG)")
    name = secrets.token_hex(8) + ".jpg"
    if restaurant_id == 1:
        upload_dir = UPLOAD_DIR
        url = "/uploads/" + name
    else:
        upload_dir = UPLOAD_DIR / str(restaurant_id)
        url = f"/uploads/{restaurant_id}/{name}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / name).write_bytes(data)
    return {"url": url}


@app.post("/api/admin/dishes")
def dish_create(body: Dish, restaurant_id: int = Depends(admin_auth)):
    if not image_belongs_to_restaurant(body.image, restaurant_id):
        raise HTTPException(422, "Choose an image uploaded by this restaurant")
    with db.tenant_tx(restaurant_id) as con:
        db.insert_dish(con, canon(con, body.model_dump()))
    return {"ok": True}


@app.put("/api/admin/dishes/{dish_id}")
def dish_update(dish_id: int, body: Dish, restaurant_id: int = Depends(admin_auth)):
    if not image_belongs_to_restaurant(body.image, restaurant_id):
        raise HTTPException(422, "Choose an image uploaded by this restaurant")
    d = body.model_dump()
    with db.tenant_tx(restaurant_id) as con:
        d = canon(con, d)
        stock_remaining = d["stock_limit"] if d["stock_limit"] is not None else None
        cur = con.execute(
            """UPDATE dishes SET category=?,name=?,price=?,description=?,image=?,options=?,
               stock_limit=?,stock_remaining=? WHERE id=? AND deleted=0""",
            (d["category"], d["name"], d["price"], d["description"], d["image"], json.dumps(d["options"]),
             d["stock_limit"], stock_remaining, dish_id))
        if not cur.rowcount:
            raise HTTPException(404, "Dish not found")
    return {"ok": True}


@app.delete("/api/admin/dishes/{dish_id}")
def dish_delete(dish_id: int, restaurant_id: int = Depends(admin_auth)):
    with db.tenant_tx(restaurant_id) as con:
        con.execute("UPDATE dishes SET deleted=1 WHERE id=?", (dish_id,))
    return {"ok": True}


@app.put("/api/admin/menu")
def menu_replace(body: MenuIn, restaurant_id: int = Depends(admin_auth)):
    """Load another restaurant's menu in one step."""
    if any(not image_belongs_to_restaurant(dish.image, restaurant_id) for dish in body.dishes):
        raise HTTPException(422, "Menu images must be uploaded by this restaurant")
    with db.tenant_tx(restaurant_id) as con:
        con.execute("UPDATE dishes SET deleted=1")
        con.execute("DELETE FROM cart")
        for d in body.dishes:
            db.insert_dish(con, d.model_dump())
    return {"ok": True}


@app.post("/api/admin/tables")
def table_create(body: TableIn, restaurant_id: int = Depends(admin_auth)):
    try:
        with db.tenant_tx(restaurant_id) as con:
            db.add_table(con, body.number.strip())
            created = con.execute("SELECT id,token FROM tables ORDER BY id DESC LIMIT 1").fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That table number already exists")
    db.register_table_token(restaurant_id, created["token"], created["id"])
    return {"ok": True}


@app.delete("/api/admin/tables/{table_id}")
def table_delete(table_id: int, restaurant_id: int = Depends(admin_auth)):
    with db.tenant_tx(restaurant_id) as con:
        row = con.execute("SELECT id FROM tables WHERE id=?", (table_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Table not found")
        con.execute("DELETE FROM cart WHERE table_id=?", (table_id,))
        con.execute("DELETE FROM tables WHERE id=?", (table_id,))
    db.unregister_table_token(restaurant_id, table_id)
    return {"ok": True}


if __name__ == "__main__":
    print(f"\n  Sign in (everyone): http://localhost:{PORT}/login")
    print(f"  New restaurant:     http://localhost:{PORT}/signup")
    print(f"  Phones on the same Wi-Fi use: {lan_url()}\n")
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=PORT, log_level="warning",
                proxy_headers=True,
                forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1,::1"))
