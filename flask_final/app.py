from datetime import date, datetime, timezone
import logging
import os
import secrets
from functools import wraps
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_bcrypt import Bcrypt
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, or_, text
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"))

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("snatchit.flask")

CATEGORIES = [
    ("men", "Men"),
    ("women", "Women"),
    ("kids", "Kids"),
    ("home", "Home & Living"),
    ("shoes", "Shoes"),
]
CATEGORY_DICT = dict(CATEGORIES)
ORDER_STATUSES = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"]
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif", "avif"}


def _resolve_database_uri():
    uri = (os.environ.get("DATABASE_URL") or "").strip()
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
    if uri:
        return uri
    return "sqlite:///" + os.path.join(basedir, "app1.db")


app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.config["SQLALCHEMY_DATABASE_URI"] = _resolve_database_uri()
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 300}
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "dev-only-snatchit-flask-secret-override-in-prod"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload cap
_default_upload_dir = (
    "/tmp/snatchit_uploads"
    if os.environ.get("VERCEL")
    else os.path.join(basedir, "static", "uploads")
)
app.config["UPLOAD_FOLDER"] = os.environ.get("UPLOAD_FOLDER", _default_upload_dir)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
if (
    os.environ.get("FLASK_ENV") == "production"
    or os.environ.get("RENDER")
    or os.environ.get("VERCEL")
):
    app.config["SESSION_COOKIE_SECURE"] = True

os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "profiles"), exist_ok=True)
os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "products"), exist_ok=True)

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
migrate = Migrate(app, db)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class User(db.Model, UserMixin):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=True)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False, default="user")
    phone = db.Column(db.String(30), nullable=True, default="")
    dob = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(30), nullable=True, default="")
    address = db.Column(db.Text, nullable=True, default="")
    profile_image = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    orders = db.relationship("Order", backref="user", lazy=True)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    @property
    def is_admin_or_brand(self):
        return self.role in ("admin", "brand")

    @property
    def is_full_admin(self):
        return self.role == "admin"

    @property
    def role_label(self):
        return {
            "admin": "Admin",
            "brand": "Approved Brand",
            "user": "Normal User",
        }.get(self.role, self.role.title())

    @property
    def avatar_url(self):
        if self.profile_image:
            return url_for("static", filename=f"uploads/profiles/{self.profile_image}")
        return None


class Product(db.Model):
    __tablename__ = "product"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(30), nullable=False, default="men")
    stock = db.Column(db.Integer, nullable=False, default=10)
    image_url = db.Column(db.String(500), nullable=False, default="")
    image_file = db.Column(db.String(255), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    creator = db.relationship("User", backref=db.backref("products", lazy=True))
    reviews = db.relationship(
        "Review", backref="product", lazy=True, cascade="all, delete-orphan"
    )

    @property
    def title(self):
        return self.name

    @property
    def category_label(self):
        return CATEGORY_DICT.get(self.category, self.category.title())

    @property
    def display_image_url(self):
        if self.image_file:
            return url_for("static", filename=f"uploads/products/{self.image_file}")
        if self.image_url:
            return self.image_url
        return url_for("static", filename="assets/img/photo-f184936789-960.webp")

    @property
    def thumb_image_url(self):
        url = self.display_image_url
        if url.endswith("-960.webp"):
            return url[:-9] + "-500.webp"
        return url

    @property
    def short_summary(self):
        text = (self.description or "").strip()
        first = text.split(". ")[0].rstrip(".")
        if len(first) <= 64:
            return first
        trimmed = first[:62].rsplit(" ", 1)[0].rstrip(",;:-")
        words = trimmed.split()
        while words and words[-1].lower() in {"with", "and", "for", "in", "of", "on", "to", "a", "an", "the", "by", "from"}:
            words.pop()
        return " ".join(words)

    @property
    def average_rating(self):
        if not self.reviews:
            return 0
        return round(sum(r.rating for r in self.reviews) / len(self.reviews), 1)


class Order(db.Model):
    __tablename__ = "order"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(
        db.Integer, db.ForeignKey("product.id", ondelete="SET NULL"), nullable=True
    )
    product = db.relationship(
        "Product", backref=db.backref("legacy_orders", lazy=True, passive_deletes=True)
    )
    quantity = db.Column(db.Integer, nullable=True, default=1)
    address = db.Column(db.String(255), nullable=False, default="")
    payment_method = db.Column(db.String(50), nullable=False, default="COD")
    total = db.Column(db.Float, nullable=False, default=0.0)
    date_ordered = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    status = db.Column(db.String(50), nullable=False, default="Pending")

    items = db.relationship(
        "OrderItem", backref="order", lazy=True, cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Order {self.id}>"


class OrderItem(db.Model):
    __tablename__ = "order_item"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(
        db.Integer, db.ForeignKey("product.id", ondelete="SET NULL"), nullable=True
    )
    product_name = db.Column(db.String(150), nullable=False)
    product_image = db.Column(db.String(500), nullable=False, default="")
    quantity = db.Column(db.Integer, nullable=False, default=1)
    price = db.Column(db.Float, nullable=False, default=0.0)

    product = db.relationship("Product")

    @property
    def total_price(self):
        return round(self.price * self.quantity, 2)


class Cart(db.Model):
    __tablename__ = "cart"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(
        db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False
    )
    user = db.relationship("User", backref=db.backref("cart_items", lazy=True))
    product = db.relationship(
        "Product", backref=db.backref("cart_items", lazy=True, passive_deletes=True)
    )

    @property
    def total_price(self):
        unit = self.product.price if self.product else self.price
        return round(unit * self.quantity, 2)


class Review(db.Model):
    __tablename__ = "review"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    rating = db.Column(db.Integer, nullable=False)
    review_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", backref=db.backref("reviews", lazy=True))


class Feedback(db.Model):
    __tablename__ = "feedback"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100))
    order_id = db.Column(db.String(50))
    shopping_experience = db.Column(db.String(50))
    product_quality = db.Column(db.String(50))
    liked_aspects = db.Column(db.String(250))
    improvement_areas = db.Column(db.String(250), default="")
    purchase_frequency = db.Column(db.String(50))
    recommendation = db.Column(db.String(50))
    suggestion = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class ContactMessage(db.Model):
    __tablename__ = "contact_message"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ---------------------------------------------------------------------------
# Helpers, CSRF, and Schema Evolution
# ---------------------------------------------------------------------------


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def _save_upload(file_storage, subfolder):
    if not file_storage or not file_storage.filename:
        return None
    if not _allowed_file(file_storage.filename):
        raise ValueError("Unsupported image format. Use PNG, JPG, JPEG, WEBP, or GIF.")
    safe = secure_filename(file_storage.filename)
    unique_name = f"{secrets.token_hex(8)}_{safe}"
    dest = os.path.join(app.config["UPLOAD_FOLDER"], subfolder, unique_name)
    file_storage.save(dest)
    return unique_name


def _parse_dob(raw_dob):
    if not raw_dob:
        return None
    try:
        parsed = datetime.strptime(raw_dob.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Please enter a valid date of birth (YYYY-MM-DD).")
    today = date.today()
    age = today.year - parsed.year - ((today.month, today.day) < (parsed.month, parsed.day))
    if parsed > today:
        raise ValueError("Date of birth cannot be in the future.")
    if age < 13:
        raise ValueError("You must be at least 13 years old to register.")
    return parsed


def _get_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


def _verify_csrf():
    if app.config.get("WTF_CSRF_ENABLED") is False or app.config.get("TESTING_SKIP_CSRF"):
        return
    token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not token or token != session.get("_csrf_token"):
        abort(403, description="Invalid or missing CSRF token.")


@app.context_processor
def inject_globals():
    cart_count = 0
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return {
        "csrf_token": _get_csrf_token,
        "nav_cart_count": cart_count,
        "categories": CATEGORIES,
        "category_dict": CATEGORY_DICT,
        "order_statuses": ORDER_STATUSES,
    }


def admin_or_brand_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not current_user.is_admin_or_brand:
            flash("You are not authorized to access that area.", "danger")
            return redirect(url_for("index"))
        return fn(*args, **kwargs)

    return wrapper


def _ensure_schema_and_seed():
    """Create missing tables/columns safely on existing SQLite DBs and seed defaults."""
    db.create_all()
    inspector = inspect(db.engine)

    # Safely add new columns to pre-existing SQLite tables if upgrading in place
    alter_columns = {
        "user": [
            ("username", "VARCHAR(80)"),
            ("phone", "VARCHAR(30) DEFAULT ''"),
            ("dob", "DATE"),
            ("gender", "VARCHAR(30) DEFAULT ''"),
            ("address", "TEXT DEFAULT ''"),
            ("profile_image", "VARCHAR(255)"),
            ("created_at", "DATETIME"),
        ],
        "product": [
            ("category", "VARCHAR(30) NOT NULL DEFAULT 'men'"),
            ("stock", "INTEGER NOT NULL DEFAULT 10"),
            ("image_file", "VARCHAR(255)"),
            ("created_by", "INTEGER"),
            ("created_at", "DATETIME"),
        ],
        "order": [
            ("address", "VARCHAR(255) NOT NULL DEFAULT ''"),
            ("payment_method", "VARCHAR(50) NOT NULL DEFAULT 'COD'"),
            ("total", "FLOAT NOT NULL DEFAULT 0.0"),
            ("updated_at", "DATETIME"),
        ],
        "feedback": [
            ("improvement_areas", "VARCHAR(250) DEFAULT ''"),
            ("created_at", "DATETIME"),
        ],
    }

    if db.engine.dialect.name == "sqlite":
        for table_name, cols in alter_columns.items():
            if table_name not in inspector.get_table_names():
                continue
            existing = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_def in cols:
                if col_name not in existing:
                    quoted_table = f'"{table_name}"'
                    db.session.execute(
                        text(f"ALTER TABLE {quoted_table} ADD COLUMN {col_name} {col_def}")
                    )
        db.session.commit()

    # Ensure existing users have usernames
    for u in User.query.filter(or_(User.username.is_(None), User.username == "")).all():
        base = u.email.split("@")[0]
        candidate = base
        suffix = 1
        while User.query.filter(User.username == candidate, User.id != u.id).first():
            candidate = f"{base}{suffix}"
            suffix += 1
        u.username = candidate
    db.session.commit()

    # Seed Admin, Approved Brand, and Demo Shopper if missing
    admin_user = User.query.filter_by(role="admin").first()
    if not admin_user:
        admin_user = User(
            name="SnatchIt Admin",
            username="admin",
            email="admin@gmail.com",
            role="admin",
            phone="9000000001",
            address="Connaught Place, New Delhi",
        )
        admin_user.set_password("admin123")
        db.session.add(admin_user)
        db.session.commit()

    brand_user = User.query.filter_by(email="brand@snatchit.example").first()
    if not brand_user:
        brand_user = User(
            name="Atelier Studio",
            username="atelier_brand",
            email="brand@snatchit.example",
            role="brand",
            phone="9000000002",
            address="Bandra West, Mumbai",
        )
        brand_user.set_password("brand123")
        db.session.add(brand_user)
        db.session.commit()

    if not User.query.filter_by(email="shopper@snatchit.example").first():
        shopper = User(
            name="Riya Sharma",
            username="shopper",
            email="shopper@snatchit.example",
            role="user",
            phone="9000000003",
            gender="Female",
            address="Indiranagar, Bengaluru",
        )
        shopper.set_password("shopper123")
        db.session.add(shopper)
        db.session.commit()

    # Seed products if empty
    if Product.query.count() == 0:
        seed_items = [
            ("Canvas Court Low Sneakers", "Heavyweight 12 oz organic cotton canvas upper on a vulcanized natural rubber sole. Built for daily city wear with breathable twill lining.", 3499.0, "shoes", 24, "/static/assets/img/photo-f184936789-960.webp"),
            ("Trail Ridge Running Shoes", "Responsive dual-density midsole with engineered mesh ventilation and high-traction lugged outsole for road and light trail runs.", 5299.0, "shoes", 16, "/static/assets/img/photo-f54842206-960.webp"),
            ("Retro Trainer 84", "Heritage suede and nylon panels paired with a cushioned EVA footbed. Lightweight everyday runner with timeless proportions.", 4199.0, "shoes", 19, "/static/assets/img/photo-f156796419-960.webp"),
            ("Selvedge Indigo Denim Jacket", "13.5 oz rinsed selvedge denim cut in a relaxed boxy silhouette with reinforced bar-tack seams and matte shank buttons.", 4599.0, "men", 14, "/static/assets/img/photo-f194512665-960.webp"),
            ("Tailored Pure Cotton Shirt & Chinos", "Combed long-staple cotton poplin shirt paired with structured twill trousers. Breathable weave for office-to-weekend dressing.", 2899.0, "men", 28, "/static/assets/img/photo-f175170422-500.webp"),
            ("Raw Tapered Indigo Jeans", "Mid-rise tapered fit woven from ring-spun cotton denim. Five-pocket construction with copper rivets and chain-stitched hem.", 3199.0, "men", 22, "/static/assets/img/photo-f22024871-960.webp"),
            ("Ribbed Merino Knit Sweater", "Soft mid-gauge wool knit with raglan sleeves and ribbed cuffs. Warm layering piece that holds its shape season after season.", 3699.0, "women", 15, "/static/assets/img/photo-f128695951-960.webp"),
            ("Draped Linen Summer Dress", "Airy midi silhouette in garment-washed linen-cotton blend with clean bias cut and concealed side-seam pockets.", 3299.0, "women", 18, "/static/assets/img/photo-f173893325-960.webp"),
            ("Junior Striped Cotton Pullover", "Combed organic cotton knit built for active play, with soft shoulder seams and easy machine-wash durability.", 1499.0, "kids", 30, "/static/assets/img/photo-f43468280-960.webp"),
            ("Cozy Kids Fleece Set", "Brushed cotton-blend fleece pullover with soft ribbed trim, keeping kids comfortable through cool mornings.", 1799.0, "kids", 20, "/static/assets/img/photo-f139561247-960.webp"),
            ("Kanazawa Stoneware Vase", "Wheel-thrown glazed stoneware vessel with subtle matte ash finish. Sized for dried botanicals or fresh seasonal stems.", 2199.0, "home", 12, "/static/assets/img/photo-f86470730-960.webp"),
            ("Sculpted Ceramic Table Vessel", "Hand-finished ceramic centerpiece fired at high temperature for watertight durability on dining tables and shelving.", 1899.0, "home", 14, "/static/assets/img/photo-f147143061-960.webp"),
        ]
        for idx, (name, desc, price, cat, stock, img) in enumerate(seed_items):
            owner_id = admin_user.id if idx % 2 == 0 else brand_user.id
            db.session.add(
                Product(
                    name=name,
                    description=desc,
                    price=price,
                    category=cat,
                    stock=stock,
                    image_url=img,
                    created_by=owner_id,
                )
            )
        db.session.commit()


with app.app_context():
    _ensure_schema_and_seed()


# ---------------------------------------------------------------------------
# Storefront & Info Routes
# ---------------------------------------------------------------------------


@app.route("/")
def home():
    all_recent = Product.query.order_by(Product.created_at.desc(), Product.id.desc()).all()
    featured_products = []
    seen_cats = set()
    for prod in all_recent:
        if prod.category in ("men", "women", "kids", "shoes") and prod.category not in seen_cats:
            featured_products.append(prod)
            seen_cats.add(prod.category)
        if len(featured_products) == 4:
            break
    if len(featured_products) < 4:
        for prod in all_recent:
            if prod not in featured_products:
                featured_products.append(prod)
            if len(featured_products) == 4:
                break
    category_counts = {
        cat: Product.query.filter_by(category=cat).count() for cat, _ in CATEGORIES
    }
    return render_template(
        "dashboard.html",
        featured_products=featured_products,
        category_counts=category_counts,
    )


@app.route("/index")
@app.route("/index/")
def index():
    query = (request.args.get("q") or "").strip()
    products_q = Product.query
    if query:
        like = f"%{query}%"
        products_q = products_q.filter(
            or_(
                Product.name.ilike(like),
                Product.description.ilike(like),
                Product.category.ilike(like),
            )
        )
    products = products_q.order_by(Product.created_at.desc()).limit(12).all()
    new_arrivals = Product.query.order_by(Product.created_at.desc()).limit(4).all()
    return render_template(
        "index.html", products=products, new_arrivals=new_arrivals, query=query
    )


@app.route("/about")
@app.route("/about-us")
def about():
    return render_template("about.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        _verify_csrf()
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()

        if not name or not email or not subject or not message:
            flash("Please fill in all fields before sending.", "danger")
            return redirect(url_for("contact"))

        db.session.add(
            ContactMessage(name=name, email=email, subject=subject, message=message)
        )
        db.session.commit()
        flash("Your message has been sent. We reply within one business day.", "success")
        return redirect(url_for("contact"))

    return render_template("contact.html")


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "snatchit-flask"})


# ---------------------------------------------------------------------------
# Auth & Profile Routes
# ---------------------------------------------------------------------------


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(
            url_for("admin_dashboard") if current_user.is_admin_or_brand else url_for("index")
        )

    if request.method == "POST":
        _verify_csrf()
        identifier = (
            request.form.get("username") or request.form.get("email") or ""
        ).strip()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        user = User.query.filter(
            or_(
                db.func.lower(User.email) == identifier.lower(),
                db.func.lower(User.username) == identifier.lower(),
            )
        ).first()

        if user and user.check_password(password):
            login_user(user, remember=remember)
            flash("Signed in successfully.", "success")
            next_url = request.args.get("next") or request.form.get("next")
            if next_url and urlparse(next_url).netloc == "" and next_url.startswith("/"):
                return redirect(next_url)
            if user.is_admin_or_brand:
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("index"))

        flash("Invalid username/email or password.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        _verify_csrf()
        full_name = (
            request.form.get("full_name") or request.form.get("name") or ""
        ).strip()
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip()
        raw_dob = (request.form.get("dob") or "").strip()
        gender = (request.form.get("gender") or "").strip()
        address = (request.form.get("address") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not username and email:
            username = email.split("@")[0]

        if not full_name or not email or not password:
            flash("Full name, email, and password are required.", "danger")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "danger")
            return redirect(url_for("register"))

        if User.query.filter(db.func.lower(User.email) == email).first():
            flash("Email already exists.", "danger")
            return redirect(url_for("register"))

        if User.query.filter(db.func.lower(User.username) == username.lower()).first():
            flash("Username already exists.", "danger")
            return redirect(url_for("register"))

        try:
            dob = _parse_dob(raw_dob)
            profile_filename = _save_upload(request.files.get("profile_image"), "profiles")
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("register"))

        new_user = User(
            name=full_name,
            username=username,
            email=email,
            phone=phone,
            dob=dob,
            gender=gender,
            address=address,
            profile_image=profile_filename,
            role="user",
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        flash("Registration successful. Please sign in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("home"))


@app.route("/profile")
@login_required
def profile():
    order_count = Order.query.filter_by(user_id=current_user.id).count()
    return render_template("profile.html", order_count=order_count)


@app.route("/edit_profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    if request.method == "POST":
        _verify_csrf()
        full_name = (
            request.form.get("first_name") or request.form.get("name") or ""
        ).strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip()
        raw_dob = (request.form.get("dob") or "").strip()
        gender = (request.form.get("gender") or "").strip()
        address = (request.form.get("address") or "").strip()

        if not full_name or not email:
            flash("Full name and email are required.", "danger")
            return redirect(url_for("edit_profile"))

        if (
            User.query.filter(
                db.func.lower(User.email) == email, User.id != current_user.id
            ).first()
        ):
            flash("Another account is already using that email.", "danger")
            return redirect(url_for("edit_profile"))

        try:
            dob = _parse_dob(raw_dob)
            uploaded = _save_upload(request.files.get("profile_image"), "profiles")
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("edit_profile"))

        current_user.name = full_name
        current_user.email = email
        current_user.phone = phone
        current_user.dob = dob
        current_user.gender = gender
        current_user.address = address
        if uploaded:
            current_user.profile_image = uploaded

        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("profile"))

    return render_template("edit_profile.html")


# ---------------------------------------------------------------------------
# Products, Categories & Reviews
# ---------------------------------------------------------------------------


@app.route("/products")
@app.route("/displayproduct")
@app.route("/product")
def product():
    category = (request.args.get("category") or "").strip()
    query = (request.args.get("q") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()

    products_q = Product.query
    if category and category in CATEGORY_DICT:
        products_q = products_q.filter_by(category=category)
    if query:
        like = f"%{query}%"
        products_q = products_q.filter(
            or_(
                Product.name.ilike(like),
                Product.description.ilike(like),
                Product.category.ilike(like),
            )
        )

    if sort == "price_asc":
        products_q = products_q.order_by(Product.price.asc(), Product.created_at.desc())
    elif sort == "price_desc":
        products_q = products_q.order_by(Product.price.desc(), Product.created_at.desc())
    else:
        products_q = products_q.order_by(Product.created_at.desc())

    return render_template(
        "displayproduct.html",
        products=products_q.all(),
        selected_category=category,
        selected_category_label=CATEGORY_DICT.get(category, "All Products"),
        query=query,
        sort=sort,
    )


@app.route("/products/category/<category>")
def category_view(category):
    if category not in CATEGORY_DICT:
        abort(404)
    query = (request.args.get("q") or "").strip()
    products_q = Product.query.filter_by(category=category)
    if query:
        like = f"%{query}%"
        products_q = products_q.filter(
            or_(Product.name.ilike(like), Product.description.ilike(like))
        )
    products = products_q.order_by(Product.created_at.desc()).all()
    return render_template(
        "category.html",
        products=products,
        category=category,
        category_label=CATEGORY_DICT[category],
        query=query,
    )


@app.route("/products/<int:product_id>", methods=["GET", "POST"])
@app.route("/product/<int:product_id>", methods=["GET", "POST"])
def product_detail(product_id):
    item = db.session.get(Product, product_id)
    if not item:
        abort(404)

    if request.method == "POST":
        if not current_user.is_authenticated:
            flash("Please sign in to add items to your cart.", "info")
            return redirect(url_for("login", next=request.path))
        _verify_csrf()
        return add_to_cart(product_id)

    reviews = (
        Review.query.filter_by(product_id=item.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    related_products = (
        Product.query.filter(Product.category == item.category, Product.id != item.id)
        .order_by(Product.created_at.desc())
        .limit(4)
        .all()
    )
    return render_template(
        "product_detail.html",
        product=item,
        reviews=reviews,
        avg_rating=item.average_rating,
        review_count=len(reviews),
        related_products=related_products,
    )


@app.route("/reviews/submit/<int:product_id>", methods=["POST"])
@login_required
def submit_review(product_id):
    _verify_csrf()
    item = db.session.get(Product, product_id)
    if not item:
        abort(404)

    raw_rating = (request.form.get("rating") or "").strip()
    review_text = (request.form.get("review_text") or "").strip()
    try:
        rating = int(raw_rating)
    except (TypeError, ValueError):
        rating = 0

    if rating < 1 or rating > 5:
        flash("Please select a star rating between 1 and 5.", "danger")
        return redirect(url_for("product_detail", product_id=item.id))

    if not review_text:
        flash("Please write a review before submitting.", "danger")
        return redirect(url_for("product_detail", product_id=item.id))

    db.session.add(
        Review(
            product_id=item.id,
            user_id=current_user.id,
            rating=rating,
            review_text=review_text,
        )
    )
    db.session.commit()
    flash("Thank you! Your review has been published.", "success")
    return redirect(url_for("product_detail", product_id=item.id))


# ---------------------------------------------------------------------------
# Admin & Approved Brand Product / Order Management
# ---------------------------------------------------------------------------


@app.route("/admin_dashboard")
@admin_or_brand_required
def admin_dashboard():
    category = (request.args.get("category") or "").strip()
    products_q = (
        Product.query
        if current_user.is_full_admin
        else Product.query.filter_by(created_by=current_user.id)
    )
    if category and category in CATEGORY_DICT:
        products_q = products_q.filter_by(category=category)
    products = products_q.order_by(Product.created_at.desc()).all()

    total_orders = Order.query.count()
    pending_orders = Order.query.filter_by(status="Pending").count()
    low_stock_count = sum(1 for p in products if p.stock <= 5)
    feedback_count = Feedback.query.count()

    return render_template(
        "admin_dashboard.html",
        products=products,
        selected_category=category,
        total_orders=total_orders,
        pending_orders=pending_orders,
        low_stock_count=low_stock_count,
        feedback_count=feedback_count,
    )


@app.route("/add_product", methods=["GET", "POST"])
@app.route("/add_product/<category>", methods=["GET", "POST"])
@admin_or_brand_required
def add_product(category="men"):
    if category not in CATEGORY_DICT:
        category = "men"

    if request.method == "POST":
        _verify_csrf()
        name = (request.form.get("name") or request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        raw_price = (request.form.get("price") or "").strip()
        raw_stock = (request.form.get("stock") or "10").strip()
        chosen_category = (request.form.get("category") or category).strip()
        image_url = (request.form.get("image_url") or "").strip()

        if chosen_category not in CATEGORY_DICT:
            chosen_category = category

        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError("Price must be greater than zero.")
            stock = int(raw_stock)
            if stock < 0:
                raise ValueError("Stock cannot be negative.")
            image_file = _save_upload(request.files.get("image"), "products")
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("add_product", category=chosen_category))

        if not name or not description:
            flash("Product name and description are required.", "danger")
            return redirect(url_for("add_product", category=chosen_category))

        new_product = Product(
            name=name,
            description=description,
            price=price,
            stock=stock,
            category=chosen_category,
            image_url=image_url,
            image_file=image_file,
            created_by=current_user.id,
        )
        db.session.add(new_product)
        db.session.commit()
        flash(f'"{new_product.name}" added successfully.', "success")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "add_product.html",
        category=category,
        category_label=CATEGORY_DICT[category],
    )


@app.route("/update_product/<int:product_id>", methods=["GET", "POST"])
@admin_or_brand_required
def update_product(product_id):
    item = db.session.get(Product, product_id)
    if not item:
        abort(404)

    if item.created_by != current_user.id and not current_user.is_full_admin:
        flash("You can only edit products you created.", "danger")
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        _verify_csrf()
        name = (request.form.get("name") or request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        raw_price = (request.form.get("price") or "").strip()
        raw_stock = (request.form.get("stock") or str(item.stock)).strip()
        chosen_category = (request.form.get("category") or item.category).strip()
        image_url = (request.form.get("image_url") or "").strip()

        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError("Price must be greater than zero.")
            stock = int(raw_stock)
            if stock < 0:
                raise ValueError("Stock cannot be negative.")
            image_file = _save_upload(request.files.get("image"), "products")
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("update_product", product_id=item.id))

        if not name or not description:
            flash("Product name and description are required.", "danger")
            return redirect(url_for("update_product", product_id=item.id))

        item.name = name
        item.description = description
        item.price = price
        item.stock = stock
        if chosen_category in CATEGORY_DICT:
            item.category = chosen_category
        item.image_url = image_url
        if image_file:
            item.image_file = image_file

        db.session.commit()
        flash(f'"{item.name}" updated successfully.', "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("update_product.html", product=item)


@app.route("/delete_product/<int:product_id>", methods=["POST"])
@admin_or_brand_required
def delete_product(product_id):
    _verify_csrf()
    item = db.session.get(Product, product_id)
    if not item:
        abort(404)

    if item.created_by != current_user.id and not current_user.is_full_admin:
        flash("You can only delete products you created.", "danger")
        return redirect(url_for("admin_dashboard"))

    Cart.query.filter_by(product_id=product_id).delete()
    title = item.name
    db.session.delete(item)
    db.session.commit()
    flash(f'"{title}" deleted successfully.', "success")
    return redirect(url_for("admin_dashboard"))


# ---------------------------------------------------------------------------
# Cart, Checkout & Orders
# ---------------------------------------------------------------------------


@app.route("/add_to_cart/<int:product_id>", methods=["GET", "POST"])
@login_required
def add_to_cart(product_id):
    if request.method == "POST":
        _verify_csrf()
    item = db.session.get(Product, product_id)
    if not item:
        abort(404)

    try:
        quantity = max(int(request.form.get("quantity", 1)), 1)
    except (TypeError, ValueError):
        quantity = 1

    if item.stock <= 0:
        flash(f'"{item.name}" is currently out of stock.', "danger")
        return redirect(url_for("product_detail", product_id=item.id))

    existing_item = Cart.query.filter_by(
        user_id=current_user.id, product_id=product_id
    ).first()
    current_qty = existing_item.quantity if existing_item else 0

    if current_qty + quantity > item.stock:
        flash(
            f"Only {item.stock} unit(s) available. You already have {current_qty} in your cart.",
            "danger",
        )
        return redirect(url_for("product_detail", product_id=item.id))

    if existing_item:
        existing_item.quantity += quantity
        existing_item.price = item.price
        existing_item.name = item.name
    else:
        db.session.add(
            Cart(
                name=item.name,
                price=item.price,
                quantity=quantity,
                user_id=current_user.id,
                product_id=item.id,
            )
        )

    db.session.commit()
    flash(f"Added {quantity} x {item.name} to your cart.", "success")
    return redirect(url_for("cart"))


@app.route("/cart")
@login_required
def cart():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    total_cost = round(sum(ci.total_price for ci in cart_items), 2)
    return render_template("cart.html", cart_items=cart_items, total_cost=total_cost)


@app.route("/update_quantity/<int:cart_item_id>/<action>", methods=["POST"])
@login_required
def update_quantity(cart_item_id, action):
    _verify_csrf()
    cart_item = db.session.get(Cart, cart_item_id)
    if not cart_item:
        abort(404)
    if cart_item.user_id != current_user.id:
        flash("You are not authorized to update this item.", "danger")
        return redirect(url_for("cart"))

    product_obj = cart_item.product
    if action == "increase":
        if product_obj and cart_item.quantity + 1 > product_obj.stock:
            flash(f"Only {product_obj.stock} item(s) available in stock.", "danger")
            return redirect(url_for("cart"))
        cart_item.quantity += 1
    elif action == "decrease" and cart_item.quantity > 1:
        cart_item.quantity -= 1
    elif action == "set":
        try:
            qty = max(int(request.form.get("quantity", 1)), 1)
        except (TypeError, ValueError):
            flash("Invalid quantity.", "danger")
            return redirect(url_for("cart"))
        if product_obj and qty > product_obj.stock:
            flash(f"Only {product_obj.stock} item(s) available in stock.", "danger")
            return redirect(url_for("cart"))
        cart_item.quantity = qty

    db.session.commit()
    flash("Cart updated.", "success")
    return redirect(url_for("cart"))


@app.route("/remove_from_cart/<int:cart_item_id>", methods=["POST"])
@login_required
def remove_from_cart(cart_item_id):
    _verify_csrf()
    cart_item = db.session.get(Cart, cart_item_id)
    if not cart_item:
        abort(404)
    if cart_item.user_id != current_user.id:
        flash("You are not authorized to remove this item.", "danger")
        return redirect(url_for("cart"))

    db.session.delete(cart_item)
    db.session.commit()
    flash("Item removed from cart.", "info")
    return redirect(url_for("cart"))


def _finalize_checkout(address, payment_method):
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    if not cart_items:
        raise ValueError("Your cart is empty. Add items before placing an order.")

    ordered_summary = []
    total_cost = 0.0
    for ci in cart_items:
        prod = db.session.get(Product, ci.product_id)
        if not prod:
            raise ValueError(f'Product "{ci.name}" is no longer available.')
        if ci.quantity > prod.stock:
            raise ValueError(f"Not enough stock for {prod.name}. Available: {prod.stock}")
        item_total = round(prod.price * ci.quantity, 2)
        total_cost += item_total
        ordered_summary.append(
            {
                "title": prod.name,
                "image": prod.display_image_url,
                "quantity": ci.quantity,
                "price": prod.price,
                "total_price": item_total,
            }
        )

    order = Order(
        user_id=current_user.id,
        product_id=cart_items[0].product_id,
        quantity=sum(ci.quantity for ci in cart_items),
        address=address,
        payment_method=payment_method,
        total=round(total_cost, 2),
        status="Pending",
    )
    db.session.add(order)
    db.session.flush()

    for ci in cart_items:
        prod = db.session.get(Product, ci.product_id)
        prod.stock -= ci.quantity
        db.session.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                product_name=prod.name,
                product_image=prod.display_image_url,
                quantity=ci.quantity,
                price=prod.price,
            )
        )
        db.session.delete(ci)

    db.session.commit()
    session["order_summary"] = {
        "order_id": order.id,
        "items": ordered_summary,
        "address": address,
        "payment_method": payment_method,
        "total": round(total_cost, 2),
    }
    return order


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    if not cart_items:
        flash("Your cart is empty. Add items before checking out.", "info")
        return redirect(url_for("cart"))

    total_cost = round(sum(ci.total_price for ci in cart_items), 2)

    if request.method == "POST":
        _verify_csrf()
        address = (request.form.get("address") or "").strip()
        payment_method = (request.form.get("payment_method") or "").strip()

        if not address:
            flash("Please enter a shipping address.", "danger")
            return render_template("checkout.html", cart_items=cart_items, total_cost=total_cost)

        if payment_method not in ("COD", "Card", "UPI"):
            flash("Please select a valid payment method.", "danger")
            return render_template("checkout.html", cart_items=cart_items, total_cost=total_cost)

        try:
            _finalize_checkout(address, payment_method)
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return redirect(url_for("cart"))

        return redirect(url_for("order_confirmation"))

    return render_template("checkout.html", cart_items=cart_items, total_cost=total_cost)


@app.route("/place_order", methods=["POST"])
@login_required
def place_order():
    _verify_csrf()
    address = (
        request.form.get("address") or current_user.address or "Standard Delivery Address"
    ).strip()
    payment_method = (request.form.get("payment_method") or "COD").strip()
    if payment_method not in ("COD", "Card", "UPI"):
        payment_method = "COD"

    try:
        _finalize_checkout(address, payment_method)
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("cart"))

    flash("Your order has been placed successfully!", "success")
    return redirect(url_for("order_confirmation"))


@app.route("/order_confirmation")
@app.route("/order_success")
@login_required
def order_confirmation():
    order_summary = session.get("order_summary")
    if order_summary:
        return render_template("order_confirmation.html", order=order_summary)
    return redirect(url_for("orders"))


@app.route("/orders")
@login_required
def orders():
    if current_user.is_admin_or_brand:
        order_list = Order.query.order_by(Order.date_ordered.desc()).all()
    else:
        order_list = (
            Order.query.filter_by(user_id=current_user.id)
            .order_by(Order.date_ordered.desc())
            .all()
        )
    return render_template("orders.html", orders=order_list)


@app.route("/admin/orders")
@admin_or_brand_required
def admin_orders():
    order_list = Order.query.order_by(Order.date_ordered.desc()).all()
    return render_template("admin_orders.html", orders=order_list)


@app.route("/change_order_status/<int:order_id>", methods=["POST"])
@admin_or_brand_required
def change_order_status(order_id):
    _verify_csrf()
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)

    new_status = (request.form.get("status") or "").strip()
    if new_status not in ORDER_STATUSES:
        flash("Invalid order status.", "danger")
        return redirect(url_for("admin_orders"))

    order.status = new_status
    db.session.commit()
    flash(f"Order #{order.id} status updated to {new_status}.", "success")
    next_target = request.form.get("next")
    if next_target == "orders":
        return redirect(url_for("orders"))
    return redirect(url_for("admin_orders"))


# ---------------------------------------------------------------------------
# Feedback UI & API
# ---------------------------------------------------------------------------


@app.route("/feedback", methods=["GET", "POST"])
@app.route("/feedback/form", methods=["GET", "POST"])
def feedback_form():
    if request.method == "POST":
        _verify_csrf()
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        order_id = (request.form.get("order_id") or "").strip()
        shopping_experience = (request.form.get("shopping_experience") or "").strip()
        product_quality = (request.form.get("product_quality") or "").strip()
        liked_aspects = ", ".join(request.form.getlist("liked_aspects"))
        improvement_areas = ", ".join(request.form.getlist("improvement_areas"))
        purchase_frequency = (request.form.get("purchase_frequency") or "").strip()
        recommendation = (request.form.get("recommendation") or "").strip()
        suggestion = (request.form.get("suggestion") or "").strip()

        if not name or not email or not shopping_experience or not product_quality or not suggestion:
            flash("Please complete all required feedback fields.", "danger")
            return redirect(url_for("feedback_form"))

        db.session.add(
            Feedback(
                name=name,
                email=email,
                order_id=order_id,
                shopping_experience=shopping_experience,
                product_quality=product_quality,
                liked_aspects=liked_aspects,
                improvement_areas=improvement_areas,
                purchase_frequency=purchase_frequency,
                recommendation=recommendation,
                suggestion=suggestion,
            )
        )
        db.session.commit()
        flash("Thank you! Your feedback has been submitted.", "success")
        return redirect(url_for("feedback_success"))

    return render_template("feedback_form.html")


@app.route("/feedback/success")
def feedback_success():
    return render_template("feedback_success.html")


@app.route("/feedback/view")
@admin_or_brand_required
def view_feedbacks():
    feedbacks = Feedback.query.order_by(Feedback.id.desc()).all()
    return render_template("feedback_view.html", feedbacks=feedbacks)


@app.route("/api/feedback", methods=["POST"])
def receive_feedback():
    payload = request.get_json(silent=True) if request.is_json else request.form
    if not payload:
        return jsonify({"error": "Empty payload"}), 400

    if request.is_json:
        liked = payload.get("liked_aspects") or []
        if isinstance(liked, list):
            liked = ", ".join(str(x) for x in liked)
        improved = payload.get("improvement_areas") or []
        if isinstance(improved, list):
            improved = ", ".join(str(x) for x in improved)
    else:
        liked = ", ".join(request.form.getlist("liked_aspects"))
        improved = ", ".join(request.form.getlist("improvement_areas"))

    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    suggestion = (payload.get("suggestion") or "").strip()
    if not name or not email:
        return jsonify({"error": "Name and email are required"}), 400

    try:
        fb = Feedback(
            name=name,
            email=email,
            order_id=(payload.get("order_id") or "").strip(),
            shopping_experience=str(payload.get("shopping_experience") or ""),
            product_quality=str(payload.get("product_quality") or ""),
            liked_aspects=liked,
            improvement_areas=improved,
            purchase_frequency=(payload.get("purchase_frequency") or "").strip(),
            recommendation=(payload.get("recommendation") or "").strip(),
            suggestion=suggestion,
        )
        db.session.add(fb)
        db.session.commit()
        return jsonify({"message": "Feedback received successfully", "id": fb.id}), 200
    except Exception:
        logger.exception("Failed to save API feedback")
        db.session.rollback()
        return jsonify({"error": "Failed to save feedback"}), 500


@app.route("/api/feedback", methods=["GET"])
@admin_or_brand_required
def get_feedback():
    feedbacks = Feedback.query.order_by(Feedback.id.desc()).all()
    return jsonify(
        [
            {
                "id": fb.id,
                "name": fb.name,
                "email": fb.email,
                "order_id": fb.order_id,
                "shopping_experience": fb.shopping_experience,
                "product_quality": fb.product_quality,
                "liked_aspects": fb.liked_aspects,
                "improvement_areas": fb.improvement_areas,
                "purchase_frequency": fb.purchase_frequency,
                "recommendation": fb.recommendation,
                "suggestion": fb.suggestion,
            }
            for fb in feedbacks
        ]
    )


@app.route("/api/about-us", methods=["GET"])
def about_us_api():
    return render_template("about.html")


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(403)
def forbidden(_err):
    return render_template("error.html", code=403, title="Access denied", message="You do not have permission to perform this action."), 403


@app.errorhandler(404)
def not_found(_err):
    return render_template("error.html", code=404, title="Page not found", message="The page or product you requested could not be found."), 404


@app.errorhandler(500)
def server_error(_err):
    logger.exception("Unhandled server error")
    return render_template("error.html", code=500, title="Server error", message="Something went wrong on our side. Please try again."), 500


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "True").lower() == "true")
