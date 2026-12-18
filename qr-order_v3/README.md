# QR Table Ordering

A multi-restaurant web app for QR table ordering. Each approved restaurant has a separate workspace and SQLite database for its menu, tables, orders, settings, and payment claims. Restaurant owners sign in with a phone number and password; new restaurant accounts need platform-admin approval.

Customer payment remains direct to each restaurant (demo payment, or the restaurant's own QR with manual cashier confirmation). The app does not collect restaurant sales.

## Who uses it (v3)

| Role | Home | Can do |
|---|---|---|
| Platform admin | `/platform` | Approve/reject/suspend/remove/restore restaurants, record monthly membership payments, set fees, see paid orders per month, reset an owner's password, read the activity log |
| Restaurant manager (owner) | `/admin` | Menu, tables/QR, settings, today's sales, **staff accounts**; can also open Kitchen and Cashier |
| Cashier | `/cashier` | Confirm payments |
| Kitchen | `/kitchen` | Cook orders, dish availability |
| Customer | `/t/<table token>` | Scan QR, order, pay (no account) |

Everyone signs in at **`/login`** with phone + password and is sent to their own screen. Restaurants register at `/signup` (owner only). Staff accounts are created by the manager in Admin > Staff. The platform admin is never created through sign-up: it comes from the `PLATFORM_ADMIN_*` variables at first start.

## Membership

Approval starts a trial (`TRIAL_DAYS`, default 14). The platform admin records each payment (amount + months); the end date moves forward by calendar months. After the end date there are `GRACE_DAYS` (default 3) when ordering still works and the manager sees a warning; after that customers cannot place new orders (orders already placed continue). Suspended or removed restaurants are locked out completely; their data is kept. The original restaurant (id 1) has no expiry. This is bookkeeping: the app does not charge cards.

## Upgrading from v2.2

Copy your old `data.db`, `restaurants/`, `uploads/` and `private-receipts/` next to the new files and start the app. The account tables are upgraded automatically and nothing is lost. Cashier/kitchen PIN logins no longer exist: create staff accounts instead.

## Run on Windows

Set bootstrap credentials before the first run. Use unique passwords of at least 12 characters; keep them private and do not commit them:

```powershell
$env:PLATFORM_ADMIN_PHONE = "+998901234567"
$env:PLATFORM_ADMIN_PASSWORD = "replace-with-a-long-unique-password"
$env:LEGACY_OWNER_PHONE = "+998907654321"
$env:LEGACY_OWNER_PASSWORD = "replace-with-another-unique-password"

python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

The platform administrator reviews applications at `http://localhost:8000/platform`. The original restaurant and its existing data stay in `data.db`; set `LEGACY_OWNER_NAME` optionally. On an existing installation, set the legacy owner variables before the first upgraded startup to create its first owner account. These bootstrap credentials are only used when their account does not already exist.

New restaurants register at `http://localhost:8000/signup`. After approval, owners sign in at `/admin`, then add their menu, tables, and restaurant-specific payment settings. New accounts start with an empty menu and no tables.

For production, set `COOKIE_SECURE=true` and serve the app only behind HTTPS. Configure `FORWARDED_ALLOW_IPS` with trusted proxy IPs if using a reverse proxy; never set it to `*`. Configure `QR_DB` if the central database should live at another path. The app creates approved restaurant databases under a `restaurants` directory beside the central database.

## Using a phone

Connect the phone and server to the same Wi-Fi, then open a table QR code. If the generated address is wrong, set the server's public address in the restaurant's Settings page and regenerate/print the table QR codes.

## Restaurant owner features

- Configure restaurant name, service mode, and its own payment QR/link.
- Create menus, tables, and table QR codes.
- Track orders and daily sales.
- Confirm manual QR payments through the cashier screen.
- Use the kitchen screen to manage paid orders and dish availability.

Cashier and kitchen staff have their own accounts (Admin > Staff).

## Payment flow

In restaurant-QR mode, a customer pays to the restaurant's own account, submits a claim and optional receipt, and the owner verifies the payment in the provider's business app before releasing the order to the kitchen. A static QR cannot automatically confirm an order. Automated provider callbacks, fiscal receipts, and refunds are not implemented.

## Storage and backups

- `data.db` contains the platform account/session registry and the original restaurant's data.
- `restaurants/` contains separate SQLite databases for approved restaurants.
- `uploads/` contains public dish photos; `private-receipts/` contains restaurant-scoped payment receipts.

Back up all four, and keep the backups private. Use SQLite's backup API or stop the app before copying active database files.

## Tests

```powershell
.\venv\Scripts\python.exe test_app.py
```

`python test_app.py` checks ordering/payment, roles, staff accounts, tenant isolation, membership and the platform console; `python test_upgrade.py` checks the v2.2 upgrade.

## Before production

- Obtain HTTPS and set `COOKIE_SECURE=true`.
- Configure strong, private platform-admin bootstrap credentials.
- Back up the central database, every restaurant database, and uploads.
- Review local legal, tax, privacy, and fiscal-receipt requirements.
- Use official provider APIs before relying on automatic payment confirmation.
- Do not use the development demo payment mode for live customer transactions.
