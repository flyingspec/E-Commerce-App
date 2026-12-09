import os
import sys
import tempfile

import pytest

FLASK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if FLASK_DIR not in sys.path:
    sys.path.insert(0, FLASK_DIR)


@pytest.fixture()
def client():
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

    import app as flask_app_module

    flask_app_module.app.config.update(
        TESTING=True,
        TESTING_SKIP_CSRF=True,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )

    with flask_app_module.app.app_context():
        flask_app_module.db.drop_all()
        flask_app_module._ensure_schema_and_seed()

    with flask_app_module.app.test_client() as test_client:
        yield test_client, flask_app_module

    with flask_app_module.app.app_context():
        flask_app_module.db.session.remove()
        flask_app_module.db.engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def test_public_routes_and_categories(client):
    c, _mod = client
    for route in ("/", "/index", "/about", "/about-us", "/contact", "/health", "/products", "/feedback"):
        res = c.get(route)
        assert res.status_code == 200, f"Route {route} returned {res.status_code}"

    for cat in ("men", "women", "kids", "shoes", "home"):
        res = c.get(f"/products/category/{cat}")
        assert res.status_code == 200, f"Category {cat} returned {res.status_code}"

    res = c.get("/products?q=Canvas")
    assert res.status_code == 200
    assert b"Canvas Court Low Sneakers" in res.data


def test_register_login_and_profile_edit(client):
    c, mod = client
    res = c.post(
        "/register",
        data={
            "full_name": "Karan Mehta",
            "username": "karanm",
            "email": "karan@example.com",
            "phone": "9876543210",
            "dob": "1998-04-12",
            "gender": "Male",
            "address": "Hauz Khas, New Delhi",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Registration successful" in res.data

    # Login via username
    res = c.post(
        "/login",
        data={"username": "karanm", "password": "Password123"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Signed in successfully" in res.data

    # Edit profile
    res = c.post(
        "/edit_profile",
        data={
            "first_name": "Karan M.",
            "email": "karan@example.com",
            "phone": "9999988888",
            "dob": "1998-04-12",
            "gender": "Male",
            "address": "Saket, New Delhi",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Karan M." in res.data
    assert b"Saket, New Delhi" in res.data


def test_cart_checkout_orders_reviews_and_authz(client):
    c, mod = client
    c.post(
        "/login",
        data={"username": "shopper@snatchit.example", "password": "shopper123"},
        follow_redirects=True,
    )

    with mod.app.app_context():
        prod = mod.Product.query.first()
        prod_id = prod.id
        orig_stock = prod.stock

    # Add to cart
    res = c.post(f"/add_to_cart/{prod_id}", data={"quantity": "2"}, follow_redirects=True)
    assert res.status_code == 200
    assert b"Your Cart" in res.data

    # Update quantity +1
    with mod.app.app_context():
        ci = mod.Cart.query.first()
        ci_id = ci.id
        assert ci.quantity == 2

    res = c.post(f"/update_quantity/{ci_id}/increase", follow_redirects=True)
    assert res.status_code == 200
    with mod.app.app_context():
        assert mod.db.session.get(mod.Cart, ci_id).quantity == 3

    # Checkout
    res = c.post(
        "/checkout",
        data={"address": "Indiranagar, Bengaluru", "payment_method": "Card"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"received" in res.data

    with mod.app.app_context():
        prod = mod.db.session.get(mod.Product, prod_id)
        assert prod.stock == orig_stock - 3
        assert mod.Order.query.count() == 1

    # Review
    res = c.post(
        f"/reviews/submit/{prod_id}",
        data={"rating": "5", "review_text": "Excellent build quality."},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Excellent build quality." in res.data

    # Shopper cannot access admin dashboard or view feedbacks
    res = c.get("/admin_dashboard", follow_redirects=True)
    assert b"not authorized" in res.data


def test_admin_and_brand_crud_and_feedback_api(client):
    c, mod = client

    # Feedback API POST
    res = c.post(
        "/api/feedback",
        json={
            "name": "Tester",
            "email": "tester@example.com",
            "order_id": "99",
            "shopping_experience": "5",
            "product_quality": "4",
            "liked_aspects": ["Design"],
            "improvement_areas": ["Navigation"],
            "purchase_frequency": "Sometimes",
            "recommendation": "Definitely",
            "suggestion": "Keep it up",
        },
    )
    assert res.status_code == 200

    # Login as Approved Brand
    c.post(
        "/login",
        data={"username": "brand@snatchit.example", "password": "brand123"},
        follow_redirects=True,
    )

    res = c.get("/admin_dashboard")
    assert res.status_code == 200

    res = c.get("/api/feedback")
    assert res.status_code == 200
    assert len(res.get_json()) >= 1

    # Add product
    res = c.post(
        "/add_product/men",
        data={
            "name": "Studio Chore Coat",
            "description": "Heavy cotton twill coat",
            "price": "4999.00",
            "stock": "8",
            "category": "men",
            "image_url": "/static/assets/img/photo-f194512665-960.webp",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Studio Chore Coat" in res.data
