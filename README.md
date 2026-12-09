# E-Commerce Platform: SnatchIt

Hybrid e-commerce platform: Django frontend (`Snatchit_final`) + Flask API (`flask_final`).

## Setup (start Flask FIRST)

```bash
cd flask_final
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
flask run --port=5000
```

Then in a new terminal:

```bash
cd Snatchit_final\SnatchIt
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8000
```

## File Structure

```
.
├── flask_final/          # Flask API
│   ├── app.py
│   ├── requirements.txt
│   └── migrations/
└── Snatchit_final/SnatchIt/   # Django app
    ├── manage.py
    ├── SnatchIt/         # settings/urls
    ├── accounts/
    ├── cart/
    ├── core/
    ├── feedback/
    ├── products/
    └── reviews/
```

## Django Routes (prefix shown)

- `/` dashboard, `/index/`, `/about/`, `/contact/`, `/admin_dashboard/`
- `/products/` — category, product detail, add/edit/delete
- `/cart/` — add_to_cart, view_cart, checkout, update_quantity, remove_item, order-success, order-history, update_order_status
- `/accounts/` — login, register, logout, profile, edit_profile
- `/reviews/` — submit_review
- `/feedback/` — form, submit-feedback, view-feedbacks, success
- `/admin/`

## Flask API Routes

- `/`, `/index`, `/profile`, `/displayproduct`, `/add_product`, `/add_to_cart/<id>`, `/login`, `/register`, `/logout`, `/product`, `/update_product/<id>`, `/delete_product/<id>`, `/cart`, `/update_quantity/<id>/<action>`, `/remove_from_cart/<id>`, `/place_order`, `/order_confirmation`, `/admin/orders`, `/change_order_status/<id>`
- `POST /api/feedback`, `GET /api/feedback`, `GET /api/about-us`
