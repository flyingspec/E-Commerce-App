# SnatchIt — Dual-Stack E-Commerce Platform (Django & Flask)

SnatchIt is a full-stack e-commerce platform implemented identically across two independent Python web backends — **Django 5.2** (`Snatchit_final/SnatchIt`) and **Flask 3.1** (`flask_final`) — sharing a unified bespoke design system (`green-mat-chocolate` palette, `Bricolage Grotesque` / `Figtree` typography, and responsive multi-viewport layout).

Both applications implement full storefront, cart, atomic checkout, order management, product review, profile, contact, and feedback workflows while running **100% independently** with separate databases (`PostgreSQL` in production via `DATABASE_URL`, or local `SQLite` in development).

---

## Live Deployment Links

| Application | Live Production URL (Vercel + Neon Postgres) | Local Development URL | Health Endpoint |
| :--- | :--- | :--- | :--- |
| **Django Storefront** | https://snatchit-django.vercel.app/ | `http://127.0.0.1:8000/` | [`/health/`](https://snatchit-django.vercel.app/health/) |
| **Flask Storefront** | https://snatchit-flask.vercel.app/ | `http://127.0.0.1:5000/` | [`/health`](https://snatchit-flask.vercel.app/health) |

> Both production services run independently on **Vercel** connected to separate managed **Neon PostgreSQL** databases (`snatchit-django-db` and `snatchit-flask-db`). Blueprint configuration for Render is also included in [`render.yaml`](render.yaml).

---

## How It Works

### 1. System Architecture
```text
Browser (Desktop / Tablet / Mobile)
   ├──► Django App (Snatchit_final/SnatchIt) ──► PostgreSQL (DATABASE_URL) / db.sqlite3
   └──► Flask App  (flask_final)             ──► PostgreSQL (DATABASE_URL) / app1.db
```
- **Zero Cross-Service Single Point of Failure**: Historically Django called Flask on `localhost:5000` for `/feedback` and `/about-us`. Both features are now stored and served natively in each app (with optional `FLASK_API_URL` webhook forwarding in Django when integrated).
- **Environment-Driven Config**: Secrets, debug flags, allowed hosts, CSRF trusted origins, and `DATABASE_URL` (`postgres://` normalized automatically for SQLAlchemy & parsed by `dj-database-url`) are injected via environment variables.

### 2. Authentication & Role-Based Access Control
1. **Registration & Validation**: Validates unique email/username, enforces minimum age (`DOB >= 13 years`), and assigns default shopper role (`Normal User` group in Django; `role="user"` in Flask) inside atomic database transactions.
2. **Sign In & Profiles**: Supports signing in with username or email, handles session + CSRF protection, and allows shoppers to view/edit phone number, DOB, gender, shipping address, and profile avatar photos.
3. **Authorization Tiers**:
   - **Shopper (`Normal User` / `user`)**: Browse catalog, post product reviews (`1–5` rating), manage persistent cart, place orders, view order history, submit contact messages & feedback.
   - **Approved Brand (`brand`)**: Access the **Studio Dashboard** (`/admin_dashboard`) to create, edit, and delete products they created, plus view customer feedback.
   - **Admin (`Admin` / `admin`)**: Full catalog management across all creators, order status progression (`Pending → Processing → Shipped → Delivered / Cancelled`), and feedback review.

### 3. Shopping, Cart & Atomic Checkout Workflow
1. **Discovery**: Users explore curated departments via the landing page (`/`), search across title/description/category in **Storefront** (`/index/`) or **All Products** (`/product` / `/products/`), sort by newest or price, and open product detail pages (`/products/<id>`).
2. **Cart Persistence**: Logged-in shoppers add items to a pending `Order` (`status="Pending"` in Django; `Order` + `OrderItem` in Flask). Quantity updates (`+/-` or numeric input) clamp between `1` and current inventory stock.
3. **Atomic Stock Deduction**: On checkout (`COD`, `Card`, or `UPI` + verified shipping address), the backend runs inside a database transaction (`transaction.atomic()` + `select_for_update()` in Django; transactional commit/rollback in Flask), verifies stock availability for every item, decrements inventory atomically, records itemized totals, and transitions order status from `Pending` → `Processing`.

---

## Visual Walkthrough of Every Section & Page

### Storefront Landing Page (5-Screen Editorial Rhythm)

#### 1. Hero Showcase Stage
High-contrast `Bricolage Grotesque` display typography paired with a full-bleed showroom hero stage and direct catalog call-to-action.
![Hero Showcase](docs/images/01-landing-hero.png)

#### 2. Interactive Department Peek List
Five live catalog departments (`Men`, `Women`, `Kids`, `Shoes`, `Home & Living`) displaying real database item counts on hover/focus while dynamically swapping the featured frame (`[data-peek]`).
![Department Peek List](docs/images/02-landing-departments-peek.png)

#### 3. Featured Stock (Dark Inverse Band)
High-contrast `#2a1d17` espresso band highlighting three diverse in-stock selections across departments with tabular pricing.
![Featured Stock](docs/images/03-landing-featured-stock.png)

#### 4. Brand Philosophy Statement (`word-highlight`)
Interactive editorial statement highlighting SnatchIt's workshop sourcing and pricing approach on scroll.
![Story Statement](docs/images/04-landing-story-statement.png)

#### 5. Closing Callout & Directory Footer
Full-width `SnatchIt` closing wordmark paired with a 4-column category, account, company, and studio link grid.
![Closing Footer](docs/images/05-landing-footer-close.png)

---

### Core E-Commerce Workflows & Inner Pages

#### All Products Catalog (Search, Department Filter & Sorting)
Responsive 4-column catalog grid with category pills, live search bar, sorting (`Newest`, `Price: Low to High`, `Price: High to Low`), stock indicators, and quick **Add to Cart**.
![Catalog Grid](docs/images/06-catalog-products.png)

#### Product Detail, Stock Status & Customer Reviews
Detailed product view displaying pricing, live inventory status, rating average, authenticated quantity selector, verified customer review thread, and related department items.
![Product Detail and Reviews](docs/images/07-product-detail-reviews.png)

#### Authentication (Sign In & Registration)
Accessible card layout supporting username/email login and CSRF-protected form handling.
![Sign In Page](docs/images/10-auth-login.png)

#### Persistent Shopping Cart
Itemized shopping bag with live subtotal calculation, quantity adjustments, item removal, and direct checkout navigation.
![Shopping Cart](docs/images/11-cart-view.png)

#### Checkout (Shipping Address & Payment Methods)
Two-column order review showing bag summary alongside shipping address pre-fill and selectable payment methods (`Cash on Delivery`, `Card`, `UPI`).
![Checkout](docs/images/12-checkout.png)

#### Studio Operations Dashboard (`Admin` & `Approved Brand`)
KPI overview cards (`Listed Products`, `Total Orders`, `Pending Orders`, `Low Stock`), category filters, quick-add department buttons, and full CRUD management table.
![Studio Admin Dashboard](docs/images/13-studio-admin-dashboard.png)

#### Customer Feedback Survey & Staff Responses
Interactive structured survey capturing experience ratings, liked aspects, improvement areas, and suggestions, paired with a manager-only response log and JSON API.
![Feedback Survey](docs/images/09-feedback-survey.png)
![Feedback Responses Table](docs/images/14-feedback-responses.png)

#### About & Engineering Team + Mobile Responsive View
Company overview paired with full mobile adaptability across `390px` viewports.
| About & Team | Mobile Landing (`390x844`) |
| :---: | :---: |
| ![About Team](docs/images/08-about-team.png) | ![Mobile View](docs/images/15-mobile-landing.png) |

---

## Feature Parity Matrix (Django vs. Flask)

| Feature | Django (`Snatchit_final/SnatchIt`) | Flask (`flask_final`) |
| :--- | :---: | :---: |
| Editorial 5-screen landing page + live counts | ✅ | ✅ |
| Category views (`men`, `women`, `kids`, `shoes`, `home`) | ✅ | ✅ |
| Global search, category filter & price sorting | ✅ | ✅ |
| Product detail, stock levels & 1–5 star reviews | ✅ | ✅ |
| Username/Email login, DOB validation, profile & avatar edit | ✅ | ✅ |
| Persistent multi-item cart (`+` / `-` / remove) | ✅ | ✅ |
| Atomic stock decrement checkout (`COD` / `Card` / `UPI`) | ✅ | ✅ |
| Order confirmation, order history & status updates | ✅ | ✅ |
| Role-gated Studio (`Admin` / `Approved Brand` CRUD) | ✅ | ✅ |
| Contact form, Feedback UI + JSON API (`/api/feedback`) | ✅ | ✅ |
| Production PostgreSQL (`DATABASE_URL`) + Health endpoints | ✅ | ✅ |

---

## Local Setup

### 1. Run Flask (`http://127.0.0.1:5000`)

```powershell
cd flask_final
copy .env.example .env
pip install -r requirements.txt
python -m flask --app app run --host 127.0.0.1 --port 5000
```

### 2. Run Django (`http://127.0.0.1:8000`)

```powershell
cd Snatchit_final\SnatchIt
copy .env.example .env
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_store
python manage.py runserver 127.0.0.1:8000
```

### Seeded Local Accounts

| Application | Role | Identifier / Username | Password |
| :--- | :--- | :--- | :--- |
| **Flask** | Admin | `admin@gmail.com` | `admin123` |
| **Flask** | Approved Brand | `brand@snatchit.example` | `brand123` |
| **Flask** | Shopper | `shopper@snatchit.example` | `shopper123` |
| **Django** | Admin | `admin` (`admin@snatchit.example`) | `admin123` |
| **Django** | Approved Brand | `atelier_brand` (`brand@snatchit.example`) | `brand123` |
| **Django** | Normal User | `shopper` (`shopper@snatchit.example`) | `shopper123` |

---

## Verification & Test Commands

```powershell
# Flask integration tests
pytest -v flask_final/tests/test_app.py

# Django system checks, tests & static bundle check
cd Snatchit_final\SnatchIt
python manage.py check
python manage.py test
python manage.py collectstatic --noinput --dry-run
```
