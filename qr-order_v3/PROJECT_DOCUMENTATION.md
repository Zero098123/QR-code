# QR Table Ordering System - Complete Project Documentation

## 1. Project overview

This project is a multi-restaurant table-ordering web application. Restaurant owners apply for accounts, and a platform administrator approves them. Each restaurant's menu, tables, orders, settings, and payment claims are stored in a separate SQLite database. Customers scan table QR codes, place orders, and follow order status. Owners manage the kitchen and manually verify QR payments.

The project is implemented as:

- A Python/FastAPI server.
- A SQLite database.
- Server-rendered HTML entry pages with vanilla JavaScript interfaces.
- Static CSS and browser-side local storage.
- QR code generation for each table.
- Cloudflare Tunnel for temporary public HTTPS access.

The current public demo address is:

- Customer demo table: `https://painted-live-treat-withdrawal.trycloudflare.com/t/B8wD0s5ir88`
- Admin: `https://painted-live-treat-withdrawal.trycloudflare.com/admin`
- Cashier: `https://painted-live-treat-withdrawal.trycloudflare.com/cashier`
- Kitchen: `https://painted-live-treat-withdrawal.trycloudflare.com/kitchen`

The Cloudflare address is a Quick Tunnel address. It can change when the tunnel process or PC restarts. It is suitable for demonstration, not permanent restaurant operations.

The original restaurant remains in `data.db`. Approved additional restaurants receive separate databases under `restaurants/`. Restaurant sales are paid directly to the restaurant; marketplace settlement and subscription billing are not implemented.

## 2. User roles

### Customer

The customer:

- Opens a table-specific link.
- Enter a name for the order.
- Selects counter pickup or table service.
- Browses dishes by category.
- Selects dish quantity, one-choice options, many-choice options, and a cook note.
- Creates a personal order or adds dishes to the shared table cart.
- Places an order.
- Pays with the restaurant's Payme, Click, Milliy Bank, or bank QR.
- Uploads a JPG, PNG, or PDF transaction receipt.
- Enters an optional receipt or transaction reference.
- Presses "I have paid".
- Follows the order status.

### Cashier

The cashier:

- Opens `/cashier`.
- Signs in using the restaurant owner's account.
- Sees orders awaiting payment confirmation.
- Checks the supplied receipt and reference.
- Checks the restaurant's business payment application.
- Confirms "Money received" to release the order to the kitchen.
- Rejects "Not received" to cancel the order.

The cashier must verify the amount and "Order N" payment comment manually. A static restaurant QR identifies the restaurant account, not an individual order.

### Kitchen

The kitchen:

- Opens `/kitchen`.
- Signs in using the restaurant owner's account.
- Sees only paid orders.
- Changes order status:
  - `new` -> `cooking`
  - `cooking` -> `ready`
  - `ready` -> `done`
- Cancels orders.
- Marks dishes available or unavailable.

### Admin

The restaurant owner:

- Opens `/admin`.
- Sets the restaurant name and service mode.
- Sets the public HTTPS address.
- Sets payment mode and restaurant payment QR details.
- Creates and removes tables.
- Creates, edits, deletes, imports, and exports dishes.
- Uploads dish photos.
- Prints table QR codes.
- Views today's sales and pending payments.

### Platform administrator

The platform administrator:

- Opens `/platform`.
- Reviews restaurant applications.
- Approves, rejects, suspends, and reactivates restaurant accounts.
- Does not see or manage restaurant menus, orders, or payment data.

## 3. Project structure

```text
qr-order v2/
├── app.py
├── db.py
├── data.db
├── restaurants/             # one SQLite database per approved additional restaurant
├── Dockerfile
├── menu.json
├── PROJECT_DOCUMENTATION.md
├── README.md
├── requirements.txt
├── test_app.py
├── static/
│   ├── index.html
│   ├── signup.html
│   ├── platform.html
│   ├── admin.html
│   ├── admin.js
│   ├── cashier.html
│   ├── cashier.js
│   ├── customer.html
│   ├── customer.js
│   ├── kitchen.html
│   ├── kitchen.js
│   ├── common.js
│   └── style.css
├── uploads/
│   ├── ...dish photos...
├── private-receipts/        # receipt files served only to the matching restaurant owner
└── venv/
```

Important project files:

- `app.py` contains HTTP routes, request validation, payment flow, role authentication, and order logic.
- `db.py` contains schema creation, migrations, database transactions, settings, and initial menu/table creation.
- `data.db` is the persistent SQLite database.
- `static/` contains browser pages and JavaScript.
- `menu.json` is used only to populate a completely new database.
- `test_app.py` is an end-to-end API test suite.
- `Dockerfile` is for container deployment.
- `requirements.txt` contains Python dependencies.

## 4. Technology stack

### Backend

- Python 3.13
- FastAPI
- Uvicorn
- Pydantic
- SQLite
- `qrcode`

### Frontend

- HTML
- CSS
- Vanilla JavaScript
- Browser `fetch` API
- Browser `localStorage`
- Browser Notifications API
- Web Audio API
- Vibration API

### Deployment

- Windows local server
- Cloudflare Quick Tunnel
- Optional Docker deployment
- Optional VPS with Caddy/Nginx and HTTPS

## 5. Backend architecture

`app.py` creates the FastAPI application and mounts:

- `/static` for HTML, CSS, and JavaScript files.
- `/uploads` for dish images and payment receipts.

The server initializes `db.init()` before accepting requests. It creates missing tables, loads default settings, and migrates older database formats.

`app.py` uses Pydantic models to validate:

- Dish data.
- Menu options.
- Cart items.
- Orders.
- Payment claims.
- Status changes.
- Admin settings.
- Cashier decisions.

Server-side price calculation is mandatory. The browser can calculate a preview for the customer, but the server always:

- Loads the live dish price.
- Loads the live option prices.
- Checks that selected options are valid.
- Checks that the dish is available.
- Computes the final total.
- Compares the result to `expected_total`.

This prevents a browser or customer from changing a price sent to the server.

## 6. Database architecture

SQLite is used for storage. `data.db` is the central account/session registry and also retains the original restaurant's data. Each additional approved restaurant has its own database at `restaurants/restaurant-<id>.db`. The central database path can be changed using the `QR_DB` environment variable.

Example:

```powershell
$env:QR_DB="C:\restaurant\data.db"
```

The project uses a lock and transaction context. Central account data uses `db.tx()`; restaurant operations use `db.tenant_tx(restaurant_id)`:

```python
with db.tx() as con:
    ...
```

Every transaction:

- Opens a SQLite connection.
- Enables foreign keys.
- Commits after success.
- Rolls back after an exception.
- Closes the connection.

### Central account registry

The central database contains:

| Table | Purpose |
|---|---|
| `restaurants` | Restaurant name, approval/suspension status, and tenant database path |
| `users` | Owner and platform-admin identities with PBKDF2 password hashes |
| `sessions` | Hashed, expiring session tokens |
| `table_tokens` | Maps each public table QR token to its restaurant |

New signups create a `pending` restaurant account. A platform administrator approves it at `/platform`; only then is its empty restaurant database initialized and customer ordering enabled.

Set `PLATFORM_ADMIN_PHONE` and `PLATFORM_ADMIN_PASSWORD` before starting the app to create the initial platform administrator. To claim the original restaurant database, also set `LEGACY_OWNER_PHONE`, `LEGACY_OWNER_PASSWORD`, and optionally `LEGACY_OWNER_NAME` before first startup. Passwords should be at least 12 characters. Bootstrap accounts are created only when the corresponding account does not already exist. For HTTPS deployments, set `COOKIE_SECURE=true`.

### `settings`

Stores key/value settings:

| Key | Purpose |
|---|---|
| `restaurant` | Restaurant name |
| `service_mode` | `pickup`, `waiter`, or `both` |
| `public_url` | Public HTTPS address used in printed QR codes |
| `payment_mode` | `demo` or `external` |
| `payment_provider` | Payment provider label |
| `payment_qr` | Uploaded restaurant payment QR URL |
| `payment_link` | Optional provider app/web link |
| `payment_instructions` | Extra customer instructions |

Each restaurant database has its own settings. The old PIN settings may remain in migrated databases, but are no longer used for authentication.

### `tables`

Each table row contains:

- `id`
- `number`
- `token`

The token is a secret random value in the table URL. It allows the server to identify the table. Example:

```text
/t/B8wD0s5ir88
```

The table QR contains the public address plus the token.

### `dishes`

Stores menu dishes:

- Category
- Name
- Price
- Description
- Image URL
- Options JSON
- Availability
- Deleted status

Deleted dishes remain in the database for old order history. They are excluded from the active menu.

Dish options use JSON such as:

```json
[
  {
    "name": "Spice",
    "type": "one",
    "choices": [
      {"name": "Mild", "price": 0},
      {"name": "Hot", "price": 0}
    ]
  },
  {
    "name": "Extras",
    "type": "many",
    "choices": [
      {"name": "Egg", "price": 4000}
    ]
  }
]
```

`type: "one"` requires exactly one choice.
`type: "many"` allows multiple choices.

### `cart`

Stores shared table-cart items before payment.

Cart items:

- Belong to a table.
- Include the person who added them.
- Include dish ID, quantity, choices, note, and creation time.

The shared cart expires after three hours. The next guests at a table do not receive stale dishes.

### `orders`

The `orders` table stores one row per order.

Important fields:

- `key`: secret key kept by the customer browser.
- `request_id`: idempotency key for retry protection.
- `day`: order date.
- `pickup_no`: customer-facing order number.
- `table_id` and `table_number`.
- Customer person name.
- Shared or personal order.
- Pickup or table service.
- Total.
- Kitchen `status`.
- Payment `payment_status`.
- Payment method.
- Payment reference.
- Cancellation reason.
- Created, paid, cooking, ready, done, and cancelled timestamps.

Supported kitchen statuses:

```text
pending_payment -> new -> cooking -> ready -> done
                                  or cancelled
```

Supported payment statuses:

```text
unpaid -> awaiting_confirmation -> paid
                                  or rejected
```

A SQLite check constraint prevents an unpaid order from reaching the kitchen:

```sql
CHECK(status IN ('pending_payment','cancelled') OR payment_status IN ('paid','refunded'))
```

### `order_items`

Stores a copy of each dish at order time.

This is important because later menu changes must not change the historical order. It stores:

- Dish ID.
- Copied dish name.
- Copied unit price.
- Quantity.
- Chosen labels.
- Cook note.
- Person.
- Line total.

### `order_events`

Stores every order status transition:

- Previous status.
- New status.
- Actor:
  - `customer`
  - `kitchen`
  - `cashier`
  - `admin`
  - `system`
- Timestamp.

This provides an audit trail and can support preparation-time reports.

### `payments`

Stores payment claims and decisions.

Fields include:

- Order ID.
- Method.
- Amount.
- Transaction/reference text.
- Receipt/proof URL.
- State:
  - `claimed`
  - `confirmed`
  - `rejected`
- Cashier/admin/system decision actor.
- Created and decision timestamps.

### `notifications`

Stores persistent in-app notifications for:

- Customer.
- Kitchen.
- Cashier.

Fields include:

- Order ID.
- Recipient.
- Event.
- Message.
- Created timestamp.

The browser polls for notifications newer than the last notification ID.

### Schema version

`SCHEMA_VERSION = 3`.

The migration process:

1. Reads `PRAGMA user_version`.
2. Checks whether the old `orders` table contains an `items` JSON column.
3. Renames the old table.
4. Creates the v3 schema.
5. Copies old order data.
6. Copies old JSON order items into `order_items`.
7. Creates `order_events`.
8. Creates `payments`, `notifications`, and indexes.
9. Sets `PRAGMA user_version = 3`.

The migration must be tested with database backups before deployment.

## 7. Application data flow

### Table access

1. Admin creates or loads a table.
2. The server generates a random table token.
3. The admin page generates a QR containing:

   ```text
   https://public-address/t/TABLE-TOKEN
   ```

4. The customer opens the URL.
5. The server validates the token.
6. The customer receives menu, cart, order, payment, and notification data.

### Personal cart

1. The customer chooses a dish.
2. JavaScript adds the dish to browser `localStorage`.
3. The `Orders` button opens the personal order.
4. The server receives only at placement time.
5. The server validates all prices and options.
6. The order is saved.

Personal cart data remains in that customer's browser.

### Shared table cart

1. Several customers add dishes to the table cart.
2. Each item records the person's name.
3. The server stores it in SQLite.
4. Any person can open the Table order tab.
5. One person pays for the complete table order.
6. The server verifies that the submitted cart item IDs match the live cart.
7. On successful placement, the shared cart is cleared.

### Order placement

The order placement endpoint receives:

- `request_id`
- Person name
- Service mode
- Expected total
- Shared/personal flag
- Personal items or shared cart IDs

The server:

1. Checks idempotency by `request_id`.
2. Validates service mode.
3. Loads and prices the cart/dishes.
4. Compares the server total with `expected_total`.
5. Creates the order.
6. Copies items into `order_items`.
7. Creates a `pending_payment` event.
8. Stores payment status as `unpaid`.

For demo payment:

- Payment status becomes `paid`.
- A demo payment row is created.
- The order becomes `new`.
- The kitchen receives it.

For external restaurant QR payment:

- Payment status remains `unpaid`.
- The order remains `pending_payment`.
- The kitchen does not receive it.

### Manual restaurant payment

1. Customer pays through Payme, Click, Milliy Bank, or another restaurant app.
2. Customer writes `Order N` in the payment comment.
3. Customer optionally enters a transaction reference.
4. Customer optionally uploads a JPG, PNG, or PDF proof.
5. The server stores:
   - `payment_status = awaiting_confirmation`
   - Payment reference
   - Receipt URL
   - A `claimed` payment record
6. The cashier receives a payment notification.
7. The cashier checks the real payment app.
8. On confirmation:
   - Payment status becomes `paid`.
   - Payment record becomes `confirmed`.
   - Order status becomes `new`.
   - Kitchen notification is created.
9. The kitchen may begin preparation.

### Rejected payment

1. The cashier presses "Not received".
2. The payment record becomes `rejected`.
3. Order status becomes `cancelled`.
4. Payment status becomes `rejected`.
5. The customer receives a cancellation notification.

### Unpaid order expiry

The server cancels unpaid `pending_payment` orders after 30 minutes.

The expiry check runs when customer, kitchen, or cashier data is requested.

Expired unpaid orders:

- Receive `cancelled` status.
- Receive a cancellation reason.
- Create a status event.
- Never enter the kitchen.

## 8. Receipt and screenshot handling

The customer payment dialog contains:

- Receipt or transaction number input.
- JPG, PNG, or PDF file input.
- Upload progress/status text.

The upload endpoint is:

```text
POST /api/t/{token}/orders/{key}/receipt
```

The server validates:

- The order belongs to the valid table.
- The order is still pending payment.
- The file is no larger than 5 MB.
- The file signature is a valid JPG, PNG, or PDF.

Accepted signatures:

- JPG: `FF D8 FF`
- PNG: `89 50 4E 47 0D 0A 1A 0A`
- PDF: `%PDF-`

New receipts are saved below:

```text
private-receipts/<restaurant-id>/
```

They are served through an authenticated, restaurant-scoped endpoint:

```text
/api/receipts/<restaurant-id>/FILENAME
```

Older receipts already present in `uploads/receipts/` are also served only to the original restaurant owner.

The cashier page:

- Shows a thumbnail for JPG/PNG proofs.
- Provides an "Open payment PDF" link for PDFs.
- Shows "No receipt uploaded" when no proof exists.

The proof URL is attached to the latest claimed payment record and returned with the order/cashier data.

## 9. API reference

### Public pages

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Landing page |
| GET | `/signup` | Restaurant owner registration page |
| GET | `/platform` | Platform administrator account review page |
| GET | `/t/{token}` | Customer table page |
| GET | `/kitchen` | Kitchen page |
| GET | `/cashier` | Cashier page |
| GET | `/admin` | Admin page |

### Customer and table APIs

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/auth/signup` | Submit a restaurant owner registration for approval |
| POST | `/api/auth/login` | Sign in with phone and password; sets an HttpOnly session cookie |
| GET | `/api/auth/me` | Get current account identity |
| POST | `/api/auth/logout` | Revoke the current session |
| GET | `/api/platform/restaurants` | List restaurant applications (platform administrator) |
| POST | `/api/platform/restaurants/{id}/approve` | Approve a pending restaurant |
| POST | `/api/platform/restaurants/{id}/status` | Suspend, reactivate, or reject an account |
| GET | `/api/t/{token}` | Menu, cart, orders, payment settings, notifications |
| POST | `/api/t/{token}/cart` | Add shared table-cart item |
| DELETE | `/api/t/{token}/cart/{item_id}` | Remove shared cart item |
| POST | `/api/t/{token}/pay` | Place personal/shared order |
| POST | `/api/t/{token}/orders/{key}/paid` | Submit payment claim |
| POST | `/api/t/{token}/orders/{key}/cancel` | Cancel before payment |
| POST | `/api/t/{token}/orders/{key}/receipt` | Upload JPG/PNG/PDF receipt |

### Kitchen APIs

The restaurant owner's HttpOnly session cookie is required.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/kitchen?since=N` | Get paid orders and newer notifications |
| POST | `/api/kitchen/orders/{order_id}` | Change order status |
| POST | `/api/kitchen/dishes/{dish_id}` | Set dish availability |

Allowed kitchen status transitions:

- `new` -> `cooking` or `cancelled`
- `cooking` -> `ready` or `cancelled`
- `ready` -> `done`

### Cashier APIs

The restaurant owner's HttpOnly session cookie is required.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/cashier?since=N` | Get waiting/confirmed payments and notifications |
| POST | `/api/cashier/orders/{order_id}` | Confirm or reject a payment |

Cashier decision body:

```json
{"decision": "confirm"}
```

or:

```json
{"decision": "reject"}
```

### Admin APIs

The restaurant owner's HttpOnly session cookie is required.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/admin` | Get settings, menu, tables, sales |
| PUT | `/api/admin/settings` | Update settings |
| POST | `/api/admin/upload` | Upload dish or QR image |
| POST | `/api/admin/dishes` | Create dish |
| PUT | `/api/admin/dishes/{dish_id}` | Update dish |
| DELETE | `/api/admin/dishes/{dish_id}` | Soft-delete dish |
| PUT | `/api/admin/menu` | Replace menu |
| POST | `/api/admin/tables` | Create table |
| DELETE | `/api/admin/tables/{table_id}` | Delete table |

## 10. Authentication

Restaurant owners sign in with a phone number and password. Passwords are stored as PBKDF2-HMAC-SHA256 hashes with individual salts. Sessions use random bearer tokens stored in the central database as SHA-256 hashes, expire after 30 days, and are sent in an HttpOnly, SameSite=Lax cookie. Set `COOKIE_SECURE=true` when serving the application over HTTPS.

Platform administrators use a separate role and can manage restaurant account states but cannot access tenant menus, orders, or settings. Their first account is provisioned from `PLATFORM_ADMIN_PHONE` and `PLATFORM_ADMIN_PASSWORD`.

Restaurant signup does not grant access immediately. New accounts remain pending until an administrator approves them. The original restaurant's data is preserved; provision its first owner using `LEGACY_OWNER_PHONE`, `LEGACY_OWNER_PASSWORD`, and optionally `LEGACY_OWNER_NAME` before the first upgraded startup.

There is no customer account/login. A customer is identified only by:

- Table token.
- Browser-stored order keys.
- Personal name input.

Customer table links remain public bearer links. The current owner-only access choice means the same restaurant owner account can open the admin, cashier, and kitchen pages; separate staff accounts and roles are not yet implemented. Sign-in attempts are rate-limited in application memory by IP.

## 11. Frontend architecture

### Common JavaScript

`static/common.js` provides:

- DOM query helper `$()`.
- HTML escaping `esc()`.
- UZS currency formatting.
- `localStorage` wrapper.
- Toast messages.
- REST API helper.
- Restaurant owner session and logout helper.
- Notification bar.
- Notification sound.
- Vibration.
- System Notification permission handling.

Browser notifications require:

- HTTPS or localhost.
- Notification permission.
- A browser that supports the Notification API.

### Customer JavaScript

`customer.js` manages:

- Table token.
- Personal cart.
- Shared table refresh.
- Menu category filtering.
- Option dialogs.
- Payment dialog.
- Receipt upload.
- Order status.
- Notification polling.
- Retry protection.
- Payment proof submission.

The browser polls every three seconds.

Payment polling does not replace the payment dialog while it is open, preventing the receipt page from disappearing during refresh.

### Cashier JavaScript

`cashier.js`:

- Authenticates the cashier.
- Polls every three seconds.
- Displays waiting and confirmed orders.
- Shows references and uploaded receipts.
- Confirms or rejects payments.
- Displays notification bars and sounds.

### Kitchen JavaScript

`kitchen.js`:

- Authenticates the cook.
- Polls every three seconds.
- Groups paid orders as new, cooking, and ready.
- Changes order status.
- Changes dish availability.

### Admin JavaScript

`admin.js`:

- Authenticates the admin.
- Manages settings, dishes, tables, QR codes, and sales.
- Resizes phone photos before uploading.
- Uploads restaurant payment QR images.
- Exports/imports JSON menus.

## 12. Cloudflare quick tunnel setup

Cloudflare Quick Tunnel exposes a local server through HTTPS.

Current setup:

```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://localhost:8000
```

Current generated address:

```text
https://painted-live-treat-withdrawal.trycloudflare.com
```

The server and tunnel need to remain running.

### Why it works

The customer connects to Cloudflare:

```text
Customer Internet -> Cloudflare HTTPS -> cloudflared -> localhost:8000
```

The customer does not connect directly to the PC or use the restaurant Wi-Fi.

### App public URL setting

Set this in Admin -> Settings -> Public address:

```text
https://painted-live-treat-withdrawal.trycloudflare.com
```

The server uses that value when generating printed table QR codes.

### Limitations

- Quick Tunnel addresses can change after restart.
- Quick Tunnel has no uptime guarantee.
- Cloudflare can restrict or discontinue a Quick Tunnel.
- The local PC must remain powered on.
- The local internet must remain connected.
- The database and uploads remain on the local PC.
- Customer internet browser data is not stored in Cloudflare Tunnel itself.

For printed restaurant tables, use a named tunnel and fixed domain.

## 13. Running locally on Windows

Create and activate a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open:

```text
http://localhost:8000/admin
http://localhost:8000/kitchen
http://localhost:8000/cashier
```

Before the first startup, configure `PLATFORM_ADMIN_PHONE` and `PLATFORM_ADMIN_PASSWORD`. For the original restaurant, configure `LEGACY_OWNER_PHONE` and `LEGACY_OWNER_PASSWORD` as well. Use passwords with at least 12 characters. These variables bootstrap accounts only once; changing them later does not change existing passwords. For production HTTPS, set `COOKIE_SECURE=true`. If using a reverse proxy, configure `FORWARDED_ALLOW_IPS` with only the trusted proxy addresses; do not use `*`.

The owner portal is `/admin`, the platform account review page is `/platform`, and restaurant applications are submitted at `/signup`.

Customer URL:

```text
http://localhost:8000/t/TABLE-TOKEN
```

## 14. Running Docker

Build:

```powershell
docker build -t qr-order .
```

Run:

```powershell
docker run --name qr-order -p 8000:8000 ^
  -v qr-order-data:/data ^
  -e QR_DB=/data/data.db ^
  -e PLATFORM_ADMIN_PHONE=+998901234567 ^
  -e PLATFORM_ADMIN_PASSWORD=replace-with-a-long-unique-password ^
  -e LEGACY_OWNER_PHONE=+998907654321 ^
  -e LEGACY_OWNER_PASSWORD=replace-with-another-unique-password ^
  -e COOKIE_SECURE=true ^
  qr-order
```

The Docker volume should contain:

- `data.db`
- `restaurants/`
- `uploads/`
- `private-receipts/`

The Dockerfile does not copy an existing `data.db` or existing `uploads` directory. They must be mounted or created at runtime.

## 15. Permanent online deployment options

### Named Cloudflare Tunnel

Use this for a PC/server with:

- Fixed domain.
- Persistent database.
- Stable public URL.
- HTTPS managed by Cloudflare.

This is simpler than exposing the PC to public port forwarding.

### VPS

Recommended for restaurants that require uptime:

- Rent a Linux VPS.
- Install Python.
- Clone/deploy the project.
- Configure the process manager.
- Configure Caddy or Nginx.
- Attach a fixed domain and HTTPS certificate.
- Mount or periodically back up `data.db`, `restaurants/`, and `uploads/`.

Example server address:

```text
https://order.yourrestaurant.uz
```

Set the public URL in Admin -> Settings.

## 16. Backup and restore

### What to back up

Always back up:

- `data.db`
- `restaurants/`
- `uploads/`

The database contains:

- Dishes.
- Tables.
- Cart.
- Orders.
- Payment claims.
- Receipts.
- Notifications.
- Platform users and sessions.
- Restaurant settings.

### Backup on Windows

Stop the server before copying the database files:

```powershell
Copy-Item data.db "C:\backups\qr-order-2026-12-11.db"
Copy-Item restaurants "C:\backups\restaurants-2026-12-11" -Recurse
Copy-Item uploads "C:\backups\uploads-2026-12-11" -Recurse
Copy-Item private-receipts "C:\backups\private-receipts-2026-12-11" -Recurse
```

For a running server, use SQLite backup rather than an uncontrolled copy if there is heavy traffic.

### Restore

1. Stop the server.
2. Restore `data.db` and the complete `restaurants/` directory.
3. Restore `uploads/` and `private-receipts/`.
4. Restart the server.

Do not restore a database from a newer schema into an older application.

## 17. Testing

Run:

```powershell
.\venv\Scripts\python.exe test_app.py
```

The test suite uses a temporary SQLite database.

The suite verifies:

- Personal orders.
- Server-side prices.
- Idempotent retries.
- Shared table orders.
- Account approval and tenant isolation.
- Dish availability.
- Kitchen status transitions.
- Service mode restrictions.
- Menu replacement.
- Category normalization.
- Dish photo upload.
- Restaurant QR payments.
- Cashier confirmation.
- Cashier rejection.
- Customer cancellation.
- Unpaid order expiry.
- Database enforcement against unpaid kitchen orders.
- Audit event history.
- Receipt upload.
- Receipt URL attachment.

Test limitations:

- It does not test a real Payme/Click merchant API.
- It does not test real banking transactions.
- It does not test a browser notification UI.
- It does not test Cloudflare public traffic over an external mobile network.

## 18. Manual release checklist

Before a real restaurant opens:

- Configure and verify platform-admin and restaurant-owner accounts.
- Set the public HTTPS address.
- Upload the restaurant payment QR.
- Enter the actual provider name.
- Enter payment instructions.
- Add and verify every dish.
- Verify every option price.
- Verify images and categories.
- Print and test every table QR.
- Test customer personal orders.
- Test shared table orders.
- Test the 30-minute unpaid expiry.
- Test cashier confirm.
- Test cashier reject.
- Test JPG, PNG, and PDF receipts.
- Test kitchen status transitions.
- Test customer ready notifications.
- Back up `data.db` and `restaurants/`.
- Back up `uploads/`.
- Verify HTTPS works from mobile internet.
- Verify the server stays powered on.
- Set a fixed public domain or stable tunnel.

## 19. Security considerations

### Account security

Owner passwords are hashed with PBKDF2-HMAC-SHA256, and the random session token is stored only as a SHA-256 hash. The cookie is HttpOnly and SameSite=Lax. For production:

- Serve only over HTTPS and set `COOKIE_SECURE=true`.
- Keep platform bootstrap credentials out of source control and logs.
- Use a persistent central database and back up every tenant database.
- Add verified phone ownership, password reset, and stronger distributed rate limiting before open public signup.
- Add separate staff identities and permissions before sharing access with restaurant employees.

### Customer table links

Anyone with a saved table link can open it. This project currently does not authenticate customers.

Mitigation:

- Rotate table tokens.
- Remove old tables.
- Limit unpaid orders.
- Use short-lived signed table URLs.
- Apply rate limits.

### Payment security

The application does not automatically verify a bank payment.

The cashier must verify:

- Amount.
- Restaurant account.
- Order number.
- Payment comment.
- Receipt or transaction reference.
- Transaction screenshot/PDF.

Do not mark an order paid solely because a customer presses "I have paid".

### Receipt security

Receipts may contain personal financial information. New receipts are stored outside the public uploads directory and served only to the matching restaurant owner. Legacy receipts under `uploads/receipts/` are also protected by the upload route.

Further production improvements:

- Add receipt retention limits.
- Encrypt backups if required.
- Avoid logging sensitive fields.
- Apply malware scanning to uploaded files.
- Remove receipts for rejected/cancelled orders after a documented retention period.

### File upload security

The backend checks file signatures and limits receipt size. Production systems should also:

- Store uploads outside public document roots or use signed URLs.
- Rename uploaded files.
- Prevent execution/MIME abuse.
- Scan files for malware.
- Serve PDF/JPG/PNG through a content-security policy.

## 20. Known limitations

- No real Payme, Click, or Milliy Bank merchant API integration.
- No automatic payment confirmation.
- No fiscal receipt integration.
- No automatic refund processing.
- No customer authentication.
- No separate staff accounts or role permissions.
- No phone ownership verification or account recovery flow.
- Login rate limits are process-local and are not shared across multiple workers.
- Session cookies require HTTPS and `COOKIE_SECURE=true` for secure transport.
- The Quick Tunnel URL is temporary.
- The server may be single-process and local.
- SQLite is suitable for a small restaurant but not horizontal scaling.
- Receipt files under `private-receipts/` are separate from database backups.
- Customer browser keys can be lost or cleared.

## 21. Recommended future improvements

### Merchant payment integration

Integrate official provider APIs:

- Payme Merchant API.
- Click Merchant API.
- Milliy Bank/Uzcard/Humo merchant API.

The integration should:

- Create an order-specific payment invoice.
- Use signed callbacks.
- Verify provider signatures.
- Verify amount and order ID.
- Mark paid only after provider confirmation.
- Record provider transaction IDs.
- Prevent duplicate settlement.
- Support refunds and fiscal receipts.

### Staff accounts

Add separate cashier, kitchen, and manager identities with role-based permissions, session management, account recovery, and activity logs. At present, only the restaurant owner account can access those screens.

### Production database

Migrate to PostgreSQL when required for:

- Multiple server instances.
- Higher concurrency.
- Better backup tooling.
- Strong relational integrity.
- Replication.

### Real-time communication

Replace polling with WebSockets or Server-Sent Events for:

- Immediate cashier notifications.
- Immediate kitchen notifications.
- Immediate customer status updates.

### Cloud deployment

Use:

- VPS or cloud container.
- Managed HTTPS.
- Persistent database disk.
- Persistent object storage for uploads.
- Scheduled database backups.
- Centralized logs.
- Monitoring and alerting.

### Reporting

Add:

- Daily/weekly/monthly sales.
- Average preparation time.
- Cancellation reports.
- Dish sales reports.
- Cashier confirmation metrics.
- Rejected-payment reports.
- Revenue by payment method.

## 22. Troubleshooting

### Customer page cannot load

Check:

- The app server is running.
- Port `8000` is listening.
- The table token is correct.
- The public URL is correct.
- Cloudflared is running.
- The QR was regenerated after changing the public URL.

### Cashier page cannot log in

Check:

- The owner account has been approved and is active.
- The owner phone number and password are correct.
- `PLATFORM_ADMIN_PHONE` and `PLATFORM_ADMIN_PASSWORD` were configured before first startup.
- The public or local page is connected to the correct server.
- The browser loaded the latest JavaScript.

### Kitchen does not receive an order

Check:

- Cashier has confirmed the payment.
- Payment status is `paid`.
- Order status is `new`.
- The owner account is active and signed in.
- The kitchen page is still polling.

### Payment dialog disappears

Ensure the customer JavaScript is the latest version and the browser is reloaded.

The app prevents the 3-second refresh from replacing the payment dialog. If the problem persists:

1. Reload with a cache-busted URL.
2. Clear browser cache.
3. Check browser console errors.
4. Verify `customer.js` is the latest file.

### QR opens the wrong address

Set a public address in Admin -> Settings. Reprint or regenerate table QR codes.

For Quick Tunnels, the address changes after restarting Cloudflared.

### Receipt upload fails

Check:

- File format is JPG, PNG, or PDF.
- File size is below 5 MB.
- Browser can read the file.
- The order is still pending.
- The server has not expired the order after 30 minutes.

### Server migration fails

1. Stop the server.
2. Restore the backup.
3. Verify `data.db` is not locked.
4. Start the server.
5. Check `PRAGMA user_version`.

## 23. Current implementation summary

The current project includes:

- Customer table ordering.
- Personal and shared carts.
- Server-side price validation.
- Dish and category management.
- Dish availability.
- Table QR generation.
- Demo payment mode.
- External restaurant QR/manual payment mode.
- Cashier payment confirmation.
- Receipt screenshot/PDF upload.
- Payment reference.
- Kitchen paid-order queue.
- Kitchen status flow.
- Customer, cashier, and kitchen notifications.
- Persistent notification IDs.
- 30-minute unpaid order expiry.
- SQLite schema migration.
- Payment and order audit events.
- Sales reporting.
- Public HTTPS access through Cloudflare Quick Tunnel.
- Docker deployment support.

The current manual payment workflow is suitable for a controlled pilot, while real public/paid restaurant operation requires stronger authentication, production hosting, official payment APIs, fiscal compliance, and regular backups.
