"""SQLite storage. One file (data.db), created on first run.

Tables
  settings        key/value settings set by the admin
  tables          dining tables; token is what the printed QR code points to
  dishes          menu (options stored as JSON, deleted dishes are kept for old orders)
  cart            shared table cart (several people add, one pays)
  orders          one row per order: kitchen status + payment status + timestamps
  order_items     dishes inside an order, with name and price copied at order time
  order_events    every status change (who and when)  -> audit trail, prep-time stats
  payments        payment claims and the cashier's decision
  notifications   messages for the customer, kitchen and cashier screens

Order status:   pending_payment -> new -> cooking -> ready -> done   (or cancelled)
Payment status: unpaid -> awaiting_confirmation -> paid               (or rejected / refunded)
The kitchen only sees an order once it is paid (status 'new' or later).
"""
import calendar
import json
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = Path(os.environ.get("QR_DB", BASE / "data.db"))
SCHEMA_VERSION = 3
_lock = threading.RLock()

DAY = 86400
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", 14))   # free period given when a restaurant is approved
GRACE_DAYS = int(os.environ.get("GRACE_DAYS", 3))    # after paid_until, ordering stays open this long
RESTAURANT_ROLES = ("owner", "cashier", "kitchen")
ROLE_HOME = {"platform_admin": "/platform", "owner": "/admin", "cashier": "/cashier", "kitchen": "/kitchen"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS tables(
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  number TEXT NOT NULL UNIQUE,
  token  TEXT NOT NULL UNIQUE);

CREATE TABLE IF NOT EXISTS dishes(
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  category    TEXT    NOT NULL,
  name        TEXT    NOT NULL,
  price       INTEGER NOT NULL CHECK(price >= 0),
  description TEXT    NOT NULL DEFAULT '',
  image       TEXT    NOT NULL DEFAULT '',
  options     TEXT    NOT NULL DEFAULT '[]',
  stock_limit     INTEGER,
  stock_remaining INTEGER,
  available   INTEGER NOT NULL DEFAULT 1 CHECK(available IN (0,1)),
  deleted     INTEGER NOT NULL DEFAULT 0 CHECK(deleted IN (0,1)));

CREATE TABLE IF NOT EXISTS cart(
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  table_id INTEGER NOT NULL REFERENCES tables(id) ON DELETE CASCADE,
  person   TEXT    NOT NULL,
  dish_id  INTEGER NOT NULL REFERENCES dishes(id),
  qty      INTEGER NOT NULL CHECK(qty > 0),
  choices  TEXT    NOT NULL,
  note     TEXT    NOT NULL,
  created  REAL    NOT NULL);

CREATE TABLE IF NOT EXISTS orders(
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  key               TEXT    NOT NULL UNIQUE,          -- secret id kept by the customer's phone
  request_id        TEXT    NOT NULL UNIQUE,          -- stops double orders on retry
  day               TEXT    NOT NULL,                 -- YYYY-MM-DD
  pickup_no         INTEGER NOT NULL,                 -- number shown to the customer, daily
  table_id          INTEGER NOT NULL,
  table_number      TEXT    NOT NULL,
  person            TEXT    NOT NULL,
  shared            INTEGER NOT NULL CHECK(shared IN (0,1)),
  service           TEXT    NOT NULL CHECK(service IN ('pickup','waiter')),
  total             INTEGER NOT NULL CHECK(total >= 0),
  status            TEXT    NOT NULL DEFAULT 'pending_payment'
                    CHECK(status IN ('pending_payment','new','cooking','ready','done','cancelled')),
  payment_method    TEXT    NOT NULL DEFAULT 'demo'
                    CHECK(payment_method IN ('demo','restaurant_qr','payme','click','cash')),
  payment_status    TEXT    NOT NULL DEFAULT 'unpaid'
                    CHECK(payment_status IN ('unpaid','awaiting_confirmation','paid','rejected','refunded')),
  payment_reference TEXT    NOT NULL DEFAULT '',
  cancel_reason     TEXT    NOT NULL DEFAULT '',
  created           REAL    NOT NULL,
  paid_at           REAL,
  cooking_at        REAL,
  ready_at          REAL,
  done_at           REAL,
  cancelled_at      REAL,
  UNIQUE(day, pickup_no),
  -- the kitchen never gets an unpaid order
  CHECK(status IN ('pending_payment','cancelled') OR payment_status IN ('paid','refunded')));
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status, id);
CREATE INDEX IF NOT EXISTS idx_orders_table  ON orders(day, table_id);

CREATE TABLE IF NOT EXISTS order_items(
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  dish_id    INTEGER,
  name       TEXT    NOT NULL,                   -- copied at order time
  unit_price INTEGER NOT NULL,                   -- copied at order time, options included
  qty        INTEGER NOT NULL CHECK(qty > 0),
  labels     TEXT    NOT NULL DEFAULT '[]',      -- chosen options, JSON list
  note       TEXT    NOT NULL DEFAULT '',
  person     TEXT    NOT NULL DEFAULT '',        -- who added it (table orders)
  line_total INTEGER NOT NULL,
  CHECK(line_total = unit_price * qty));
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);

CREATE TABLE IF NOT EXISTS order_events(
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status   TEXT    NOT NULL,
  actor       TEXT    NOT NULL CHECK(actor IN ('customer','kitchen','cashier','admin','system')),
  created     REAL    NOT NULL);
CREATE INDEX IF NOT EXISTS idx_events_order ON order_events(order_id);

CREATE TABLE IF NOT EXISTS payments(
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  method     TEXT    NOT NULL,
  amount     INTEGER NOT NULL,
  reference  TEXT    NOT NULL DEFAULT '',        -- receipt / transaction id typed by the customer
  proof_url  TEXT    NOT NULL DEFAULT '',        -- uploaded screenshot or PDF receipt
  state      TEXT    NOT NULL CHECK(state IN ('claimed','confirmed','rejected')),
  decided_by TEXT    NOT NULL DEFAULT '',        -- cashier / admin / system
  created    REAL    NOT NULL,
  decided_at REAL);
CREATE INDEX IF NOT EXISTS idx_payments_order ON payments(order_id);

CREATE TABLE IF NOT EXISTS notifications(
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id  INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  recipient TEXT    NOT NULL CHECK(recipient IN ('customer','kitchen','cashier')),
  event     TEXT    NOT NULL,
  message   TEXT    NOT NULL,
  created   REAL    NOT NULL);
CREATE INDEX IF NOT EXISTS idx_notifications ON notifications(recipient, id);
"""

ACCOUNT_SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants(
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL,
  status      TEXT NOT NULL CHECK(status IN ('pending','active','suspended','rejected','removed')),
  db_file     TEXT NOT NULL DEFAULT '',
  created     REAL NOT NULL,
  reviewed    REAL,
  monthly_fee INTEGER NOT NULL DEFAULT 0 CHECK(monthly_fee >= 0),
  paid_until  REAL);                       -- membership end; NULL = no expiry
CREATE TABLE IF NOT EXISTS users(
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  name          TEXT NOT NULL,
  phone         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  password_salt TEXT NOT NULL,
  role          TEXT NOT NULL CHECK(role IN ('platform_admin','owner','cashier','kitchen')),
  restaurant_id INTEGER REFERENCES restaurants(id),
  active        INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
  created       REAL NOT NULL,
  CHECK((role='platform_admin' AND restaurant_id IS NULL) OR
        (role<>'platform_admin' AND restaurant_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires    REAL NOT NULL,
  created    REAL NOT NULL);
CREATE TABLE IF NOT EXISTS table_tokens(
  token         TEXT PRIMARY KEY,
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
  table_id      INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS subscription_payments(
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  restaurant_id    INTEGER NOT NULL REFERENCES restaurants(id),
  amount           INTEGER NOT NULL CHECK(amount >= 0),
  months           INTEGER NOT NULL CHECK(months BETWEEN 1 AND 24),
  paid_until_after REAL    NOT NULL,
  note             TEXT    NOT NULL DEFAULT '',
  recorded_by      TEXT    NOT NULL DEFAULT '',
  created          REAL    NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log(
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  user_name     TEXT    NOT NULL,
  role          TEXT    NOT NULL,
  action        TEXT    NOT NULL,
  restaurant_id INTEGER,
  detail        TEXT    NOT NULL DEFAULT '',
  created       REAL    NOT NULL);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_users_restaurant ON users(restaurant_id, role);
CREATE INDEX IF NOT EXISTS idx_sub_payments ON subscription_payments(restaurant_id, id);
CREATE INDEX IF NOT EXISTS idx_audit ON audit_log(id);
"""

DEFAULTS = {
    "restaurant": "Beef Noodle House",
    "service_mode": "both",      # pickup | waiter | both
    "public_url": "",            # empty = detect the PC's Wi-Fi address
    "payment_mode": "demo",      # demo | external (restaurant's own Payme / Click / bank QR)
    "payment_provider": "",
    "payment_qr": "",            # uploaded QR picture
    "payment_link": "",          # link inside the QR: lets a phone open the payment app directly
    "payment_instructions": "",
    "kitchen_pin": "1111",
    "cashier_pin": "2222",
    "admin_pin": "9999",
}


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 310_000)
    return digest.hex(), salt


def normalize_phone(phone):
    normalized = re.sub(r"[\s()-]", "", phone)
    digits = normalized[1:] if normalized.startswith("+") else normalized
    if not digits.isascii() or not digits.isdigit() or not 7 <= len(digits) <= 15:
        raise RuntimeError("Bootstrap phone numbers must contain 7 to 15 digits.")
    return normalized


@contextmanager
def tx():
    """One locked transaction: commits on success, rolls back on error."""
    with _lock:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()


def tenant_db_path(restaurant_id):
    with tx() as con:
        row = con.execute("SELECT db_file,status FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
    if not row:
        raise LookupError("Restaurant account not found")
    if not row["db_file"]:
        return DB_PATH
    path = DB_PATH.parent / row["db_file"]
    if not path.is_file():
        raise RuntimeError(f"Restaurant database is missing: {path}")
    return path


@contextmanager
def tenant_tx(restaurant_id):
    path = tenant_db_path(restaurant_id)
    with _lock:
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()


def restaurant_for_table(token):
    with tx() as con:
        row = con.execute(
            """SELECT r.id,r.status FROM table_tokens t
               JOIN restaurants r ON r.id=t.restaurant_id WHERE t.token=?""", (token,)
        ).fetchone()
    if not row or row["status"] != "active":
        return None
    return row["id"]


def register_table_token(restaurant_id, token, table_id):
    with tx() as con:
        con.execute(
            "INSERT OR REPLACE INTO table_tokens(token,restaurant_id,table_id) VALUES(?,?,?)",
            (token, restaurant_id, table_id),
        )


def unregister_table_token(restaurant_id, table_id):
    with tx() as con:
        con.execute("DELETE FROM table_tokens WHERE restaurant_id=? AND table_id=?",
                    (restaurant_id, table_id))


def create_restaurant_database(restaurant_id, name):
    path = DB_PATH.parent / "restaurants" / f"restaurant-{restaurant_id}.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        con = sqlite3.connect(path)
        try:
            con.executescript(SCHEMA)
            for key, value in DEFAULTS.items():
                if key.endswith("_pin"):
                    value = secrets.token_urlsafe(12)
                elif key == "restaurant":
                    value = name
                con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()
    with tx() as con:
        con.execute("UPDATE restaurants SET db_file=? WHERE id=?", (str(path.relative_to(DB_PATH.parent)), restaurant_id))


def approve_restaurant(restaurant_id):
    with tx() as con:
        row = con.execute("SELECT name,status,db_file FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
        if not row:
            raise LookupError("Restaurant account not found")
        if row["status"] != "pending":
            raise ValueError("This restaurant cannot be approved")
        name, db_file = row["name"], row["db_file"]
    if not db_file or not (DB_PATH.parent / db_file).is_file():
        create_restaurant_database(restaurant_id, name)
    with tx() as con:
        now = time.time()
        con.execute("UPDATE restaurants SET status='active',reviewed=?,paid_until=? WHERE id=?",
                    (now, now + TRIAL_DAYS * DAY, restaurant_id))


# ---------- membership (subscription) ----------
def add_months(ts, n):
    """Calendar months, keeping the day of month where possible (31 Jan + 1 month = 28/29 Feb)."""
    d = datetime.fromtimestamp(ts)
    m = d.month - 1 + n
    year, month = d.year + m // 12, m % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day).timestamp()


def subscription_state(paid_until, now=None):
    """unlimited: no expiry set | active: paid | grace: expired, still ordering | expired: ordering closed."""
    if paid_until is None:
        return "unlimited"
    now = time.time() if now is None else now
    if now <= paid_until:
        return "active"
    if now <= paid_until + GRACE_DAYS * DAY:
        return "grace"
    return "expired"


def membership_info(paid_until, monthly_fee=0):
    state = subscription_state(paid_until)
    days_left = None if paid_until is None else int((paid_until - time.time()) // DAY)
    return {"state": state, "paid_until": paid_until, "days_left": days_left,
            "monthly_fee": monthly_fee, "grace_days": GRACE_DAYS}


def restaurant_membership(restaurant_id):
    with tx() as con:
        row = con.execute("SELECT paid_until,monthly_fee FROM restaurants WHERE id=?",
                          (restaurant_id,)).fetchone()
    if not row:
        raise LookupError("Restaurant account not found")
    return membership_info(row["paid_until"], row["monthly_fee"])


def record_subscription_payment(restaurant_id, amount, months, note, recorded_by):
    """The platform admin received a membership payment: extend paid_until by whole months.
    The extension starts from the later of 'now' and the current end, so paying early loses nothing."""
    with tx() as con:
        row = con.execute("SELECT status,paid_until FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
        if not row:
            raise LookupError("Restaurant account not found")
        if row["status"] not in ("active", "suspended"):
            raise ValueError("Only active or suspended restaurants can be billed")
        now = time.time()
        new_until = add_months(max(now, row["paid_until"] or now), months)
        con.execute("UPDATE restaurants SET paid_until=? WHERE id=?", (new_until, restaurant_id))
        con.execute(
            """INSERT INTO subscription_payments(restaurant_id,amount,months,paid_until_after,note,recorded_by,created)
               VALUES(?,?,?,?,?,?,?)""", (restaurant_id, amount, months, new_until, note, recorded_by, now))
    return new_until


def audit(con, user, action, restaurant_id=None, detail=""):
    """user is the logged-in user dict (or None for the system)."""
    con.execute("INSERT INTO audit_log(user_name,role,action,restaurant_id,detail,created) VALUES(?,?,?,?,?,?)",
                (user["name"] if user else "system", user["role"] if user else "system", action,
                 restaurant_id, detail, time.time()))


def monthly_orders(restaurant_id, months=12):
    """{'2026-12': 42, ...}: paid, not cancelled orders per month, newest first, read from the
    restaurant's own database. Restaurants that have no database yet return {}."""
    with tx() as con:
        row = con.execute("SELECT db_file FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
    if not row or (not row["db_file"] and restaurant_id != 1):
        return {}
    try:
        with tenant_tx(restaurant_id) as con:
            rows = con.execute(
                """SELECT substr(day,1,7) AS month, COUNT(*) AS n FROM orders
                   WHERE payment_status='paid' AND status<>'cancelled'
                   GROUP BY month ORDER BY month DESC LIMIT ?""", (months,)).fetchall()
    except (LookupError, RuntimeError, sqlite3.Error):
        return {}
    return {r["month"]: r["n"] for r in rows}


def get_settings(con):
    return {r["key"]: r["value"] for r in con.execute("SELECT * FROM settings")}


def add_table(con, number):
    con.execute("INSERT INTO tables(number, token) VALUES(?,?)", (number, secrets.token_urlsafe(16)))


def insert_dish(con, d):
    con.execute(
        "INSERT INTO dishes(category,name,price,description,image,options,stock_limit,stock_remaining) VALUES(?,?,?,?,?,?,?,?)",
        (d["category"], d["name"], d["price"], d.get("description", ""), d.get("image", ""),
         json.dumps(d.get("options", [])),
         d.get("stock_limit"), d.get("stock_remaining") if d.get("stock_remaining") is not None else d.get("stock_limit")))


def _migrate_old_orders(con):
    """Older versions kept the dishes of an order as JSON in orders.items. Move them to order_items."""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(orders)")}
    if "items" not in cols:
        return
    con.execute("ALTER TABLE orders RENAME TO orders_old")
    for idx in ("idx_orders_status", "idx_orders_table"):
        con.execute(f"DROP INDEX IF EXISTS {idx}")
    con.executescript(SCHEMA)
    for r in con.execute("SELECT * FROM orders_old ORDER BY id").fetchall():
        r = dict(r)
        method = r.get("payment_method") or "demo"
        pay = r.get("payment_status") or "paid"
        method = "restaurant_qr" if method == "external" else ("demo" if method not in
                 ("demo", "restaurant_qr", "payme", "click", "cash") else method)
        pay = "awaiting_confirmation" if pay == "pending" else pay
        status = r["status"]
        if pay != "paid" and status not in ("done", "cancelled"):
            status = "pending_payment"     # unpaid orders must leave the kitchen
        if pay != "paid" and status == "done":
            pay = "paid"                   # old data: it was served, so it was settled
        con.execute(
            """INSERT INTO orders(id,key,request_id,day,pickup_no,table_id,table_number,person,shared,service,
               total,status,payment_method,payment_status,payment_reference,created,paid_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (r["id"], r["key"], r["request_id"], r["day"], r["pickup_no"], r["table_id"], r["table_number"],
             r["person"], r["shared"], r["service"], r["total"], status, method, pay,
             r.get("payment_reference") or "", r["created"], r["created"] if pay == "paid" else None))
        for line in json.loads(r["items"] or "[]"):
            con.execute(
                """INSERT INTO order_items(order_id,dish_id,name,unit_price,qty,labels,note,person,line_total)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (r["id"], line.get("dish_id"), line["name"], line["unit"], line["qty"],
                 json.dumps(line.get("labels", [])), line.get("note", ""), line.get("person", ""),
                 line["unit"] * line["qty"]))
        con.execute("INSERT INTO order_events(order_id,from_status,to_status,actor,created) VALUES(?,?,?,?,?)",
                    (r["id"], None, status, "system", r["created"]))
    con.execute("DROP TABLE orders_old")


def _table_sql(con, name):
    row = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row[0] if row else None


def migrate_accounts():
    """Upgrade an older data.db (v2.2: roles owner/platform_admin only, no membership fields).
    SQLite cannot change a CHECK rule, so the two account tables are rebuilt with the documented
    copy-and-rename procedure. Nothing is lost; a fresh database skips this."""
    probe = sqlite3.connect(DB_PATH)
    try:
        users_sql, rest_sql = _table_sql(probe, "users"), _table_sql(probe, "restaurants")
    finally:
        probe.close()
    if not users_sql or not rest_sql:
        return                                           # fresh database
    if "'kitchen'" in users_sql and "monthly_fee" in rest_sql:
        return                                           # already upgraded
    con = sqlite3.connect(DB_PATH, isolation_level=None)  # we control BEGIN/COMMIT ourselves
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("BEGIN IMMEDIATE")
        schema = ACCOUNT_SCHEMA
        def create_sql(name):
            start = schema.index(f"CREATE TABLE IF NOT EXISTS {name}(")
            return schema[start:schema.index(");", start) + 2].replace(
                f"CREATE TABLE IF NOT EXISTS {name}(", f"CREATE TABLE {name}_new(", 1)
        con.execute(create_sql("restaurants"))
        con.execute("""INSERT INTO restaurants_new(id,name,status,db_file,created,reviewed)
                       SELECT id,name,status,db_file,created,reviewed FROM restaurants""")
        con.execute("DROP TABLE restaurants")
        con.execute("ALTER TABLE restaurants_new RENAME TO restaurants")
        con.execute(create_sql("users"))
        con.execute("""INSERT INTO users_new(id,name,phone,password_hash,password_salt,role,restaurant_id,created)
                       SELECT id,name,phone,password_hash,password_salt,role,restaurant_id,created FROM users""")
        con.execute("DROP TABLE users")
        con.execute("ALTER TABLE users_new RENAME TO users")
        # the original restaurant (id 1) stays free of expiry; every other active restaurant gets a trial
        con.execute("UPDATE restaurants SET paid_until=? WHERE status='active' AND id<>1",
                    (time.time() + TRIAL_DAYS * DAY,))
        broken = con.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise RuntimeError(f"Account upgrade would break references: {len(broken)} rows")
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def init():
    migrate_accounts()
    with tx() as con:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        has_orders = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='orders'").fetchone()
        if has_orders and version < SCHEMA_VERSION:
            _migrate_old_orders(con)
        con.executescript(SCHEMA)
        con.executescript(ACCOUNT_SCHEMA)
        payment_columns = {r["name"] for r in con.execute("PRAGMA table_info(payments)")}
        if "proof_url" not in payment_columns:
            con.execute("ALTER TABLE payments ADD COLUMN proof_url TEXT NOT NULL DEFAULT ''")
        dish_columns = {r["name"] for r in con.execute("PRAGMA table_info(dishes)")}
        if "stock_limit" not in dish_columns:
            con.execute("ALTER TABLE dishes ADD COLUMN stock_limit INTEGER")
        if "stock_remaining" not in dish_columns:
            con.execute("ALTER TABLE dishes ADD COLUMN stock_remaining INTEGER")
        con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        first_run = not get_settings(con)
        for k, v in DEFAULTS.items():
            con.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
        if first_run:
            for n in range(1, 7):
                add_table(con, str(n))
            for d in json.loads((BASE / "menu.json").read_text(encoding="utf-8"))["dishes"]:
                insert_dish(con, d)
        settings = get_settings(con)
        con.execute(
            "INSERT OR IGNORE INTO restaurants(id,name,status,db_file,created) VALUES(1,?,'active','',?)",
            (settings["restaurant"], time.time()),
        )
        con.execute("UPDATE restaurants SET name=? WHERE id=1", (settings["restaurant"],))
        con.execute("INSERT OR IGNORE INTO table_tokens(token,restaurant_id,table_id) "
                    "SELECT token,1,id FROM tables")
        platform_phone = os.environ.get("PLATFORM_ADMIN_PHONE", "").strip()
        platform_password = os.environ.get("PLATFORM_ADMIN_PASSWORD", "")
        owner_phone = os.environ.get("LEGACY_OWNER_PHONE", "").strip()
        owner_password = os.environ.get("LEGACY_OWNER_PASSWORD", "")
        owner_name = os.environ.get("LEGACY_OWNER_NAME", "Restaurant owner").strip() or "Restaurant owner"
        platform_exists = con.execute(
            "SELECT 1 FROM users WHERE role='platform_admin' LIMIT 1"
        ).fetchone()
        owner_exists = con.execute(
            "SELECT 1 FROM users WHERE restaurant_id=1 AND role='owner' LIMIT 1"
        ).fetchone()
        if not platform_exists:
            if not platform_phone or not platform_password:
                raise RuntimeError("Configure PLATFORM_ADMIN_PHONE and PLATFORM_ADMIN_PASSWORD before startup.")
            if len(platform_password) < 12:
                raise RuntimeError("PLATFORM_ADMIN_PASSWORD must be at least 12 characters.")
            platform_phone = normalize_phone(platform_phone)
        if not owner_exists:
            if not owner_phone or not owner_password:
                raise RuntimeError("Configure LEGACY_OWNER_PHONE and LEGACY_OWNER_PASSWORD before startup.")
            if len(owner_password) < 12:
                raise RuntimeError("LEGACY_OWNER_PASSWORD must be at least 12 characters.")
            owner_phone = normalize_phone(owner_phone)
        if platform_phone and not platform_exists:
            password_hash, salt = hash_password(platform_password)
            con.execute(
                "INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) "
                "VALUES(?,?,?,?,'platform_admin',NULL,?)",
                ("Platform administrator", platform_phone, password_hash, salt, time.time()),
            )
        if owner_phone and not owner_exists:
            password_hash, salt = hash_password(owner_password)
            con.execute(
                "INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) "
                "VALUES(?,?,?,?,'owner',1,?)",
                (owner_name, owner_phone, password_hash, salt, time.time()),
            )
