"""Upgrade check:  python test_upgrade.py
Builds a database in the v2.2 layout (owner / platform_admin only, no membership fields),
starts the new app code on it, and checks that nothing is lost and the new rules work."""
import os, sqlite3, tempfile, time
folder = tempfile.mkdtemp()
os.environ["QR_DB"] = os.path.join(folder, "data.db")

OLD_ACCOUNTS = """
CREATE TABLE restaurants(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','active','suspended','rejected')),
  db_file TEXT NOT NULL DEFAULT '', created REAL NOT NULL, reviewed REAL);
CREATE TABLE users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, password_salt TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('owner','platform_admin')),
  restaurant_id INTEGER REFERENCES restaurants(id), created REAL NOT NULL,
  CHECK((role='owner' AND restaurant_id IS NOT NULL) OR (role='platform_admin' AND restaurant_id IS NULL)));
CREATE TABLE sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires REAL NOT NULL, created REAL NOT NULL);
CREATE TABLE table_tokens(token TEXT PRIMARY KEY, restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
  table_id INTEGER NOT NULL);
"""
con = sqlite3.connect(os.environ["QR_DB"])
con.executescript(OLD_ACCOUNTS)
con.execute("INSERT INTO restaurants(id,name,status,db_file,created) VALUES(1,'Old Restaurant','active','',1)")
con.execute("INSERT INTO restaurants(id,name,status,db_file,created) VALUES(2,'Second','active','restaurants/restaurant-2.db',2)")
con.execute("INSERT INTO restaurants(id,name,status,db_file,created) VALUES(3,'Waiting','pending','',3)")
for i, (name, phone, role, rid) in enumerate([("Admin", "+998900000001", "platform_admin", None),
                                              ("Owner1", "+998900000002", "owner", 1),
                                              ("Owner2", "+998900000004", "owner", 2),
                                              ("Owner3", "+998900000005", "owner", 3)], 1):
    con.execute("INSERT INTO users(id,name,phone,password_hash,password_salt,role,restaurant_id,created) "
                "VALUES(?,?,?,?,?,?,?,?)", (i, name, phone, f"hash{i}", f"salt{i}", role, rid, 1))
con.execute("INSERT INTO sessions VALUES('abc',2,?,1)", (time.time() + 1000,))
con.commit(); con.close()
os.makedirs(os.path.join(folder, "restaurants"))
sqlite3.connect(os.path.join(folder, "restaurants", "restaurant-2.db")).close()   # placeholder tenant file

os.environ.pop("PLATFORM_ADMIN_PHONE", None); os.environ.pop("LEGACY_OWNER_PHONE", None)
import db
db.init(); db.init()                                      # the second start changes nothing

con = sqlite3.connect(os.environ["QR_DB"]); con.row_factory = sqlite3.Row
users = {r["id"]: dict(r) for r in con.execute("SELECT * FROM users")}
assert [users[i]["password_hash"] for i in (1, 2, 3, 4)] == ["hash1", "hash2", "hash3", "hash4"]
assert all(u["active"] == 1 for u in users.values())
assert con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
rest = {r["id"]: dict(r) for r in con.execute("SELECT * FROM restaurants")}
assert rest[1]["paid_until"] is None                                    # the original restaurant never expires
assert rest[2]["paid_until"] and 13 <= (rest[2]["paid_until"] - time.time()) / 86400 <= 14.1   # other active ones get a trial
assert rest[3]["paid_until"] is None and rest[3]["status"] == "pending"                        # trial starts at approval
assert all(r["monthly_fee"] == 0 for r in rest.values())
assert con.execute("PRAGMA foreign_key_check").fetchall() == [] and con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
# new rules work on the upgraded tables
con.execute("INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) VALUES('c','+1','x','y','cashier',1,0)")
for bad in ("('c','+2','x','y','boss',1,0)", "('c','+3','x','y','cashier',NULL,0)", "('c','+4','x','y','platform_admin',1,0)"):
    try:
        con.execute("INSERT INTO users(name,phone,password_hash,password_salt,role,restaurant_id,created) VALUES" + bad)
        raise AssertionError("accepted " + bad)
    except sqlite3.IntegrityError:
        pass
con.execute("UPDATE restaurants SET status='removed' WHERE id=3")
print("Upgrade test passed")
