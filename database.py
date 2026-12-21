import hashlib
import os
import secrets
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, MetaData, String, UniqueConstraint, create_engine, event, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship


ROOT = Path(__file__).resolve().parent
from tempfile import gettempdir
DATABASE = Path(gettempdir()).resolve() / "keukenhof-public-demo-v1" / "catalog.sqlite3"
DEMO_DATABASE = ROOT / "demo" / "keukenhof.sqlite3"
DEMO_ENABLED = os.environ.get("KEUKENHOF_DEMO", "1") == "1"
DEMO_CUSTOMER = "buyer@keukenhof.test"
DEMO_ADMIN = "admin@keukenhof.test"
DEMO_SELLER = "seller@keukenhof.test"
DEMO_PASSWORD = "KeukenhofDemo26!"
MAX_DB_ID = 2**63 - 1
SEASONS = {
    "all_year": "Жыл бойы", "spring": "Көктем", "summer": "Жаз", "autumn": "Күз", "winter": "Қыс",
}
WRAPS = {
    "classic": {"label": "Классикалық қаптама", "price": 0},
    "gift": {"label": "Сыйлық қаптамасы", "price": 1000},
}
CUSTOM_BOUQUET_NAME = "Жеке гүл шоғы"

engine = create_engine(URL.create("sqlite", database=str(DATABASE)), connect_args={"timeout": 10})


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _record):
    connection.execute("PRAGMA foreign_keys = ON")
    connection.create_function("casefold", 1, str.casefold, deterministic=True)


@contextmanager
def db(write=False):
    with Session(engine, expire_on_commit=False) as session:
        if write:
            with session.begin():
                # Lock before reading so concurrent checkouts cannot reserve the same stock.
                session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                yield session
        else:
            yield session


def now_utc():
    return datetime.now(timezone.utc)


def session_secret():
    if configured := os.environ.get("KEUKENHOF_SECRET"):
        return configured

    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    path = DATABASE.with_name(f"{DATABASE.name}.secret")
    try:
        with path.open("x", encoding="utf-8") as store:
            store.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    secret = path.read_text(encoding="utf-8").strip()
    if len(secret) < 32:
        raise RuntimeError(f"Invalid session secret in {path}")
    return secret


def hash_password(password):
    salt = secrets.token_hex(16)
    rounds = 600_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), rounds)
    return f"{rounds}:{salt}:{digest.hex()}"


def verify_password(password, encoded):
    rounds, salt, expected = encoded.split(":")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds))
    return secrets.compare_digest(digest.hex(), expected)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('customer', 'admin', 'seller')"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(String(collation="NOCASE"), unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(default="customer")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("price > 0"), CheckConstraint("stock >= 0"))

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    category: Mapped[str] = mapped_column(index=True)
    price: Mapped[int]
    stock: Mapped[int]
    description: Mapped[str]
    composition: Mapped[str]
    image: Mapped[str]
    featured: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity > 0"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    quantity: Mapped[int]
    product: Mapped[Product] = relationship(lazy="joined")

    @property
    def line_total(self):
        return self.product.price * self.quantity


class Stem(Base):
    __tablename__ = "stems"
    __table_args__ = (
        CheckConstraint("price > 0"), CheckConstraint("stock >= 0"),
        CheckConstraint("season IN ('all_year', 'spring', 'summer', 'autumn', 'winter')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str]
    season: Mapped[str]
    price: Mapped[int]
    stock: Mapped[int]
    image: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)


class CustomCartItem(Base):
    __tablename__ = "custom_cart_items"
    __table_args__ = (CheckConstraint("quantity > 0"), CheckConstraint("wrap IN ('classic', 'gift')"))

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    combination: Mapped[dict[str, int]] = mapped_column(JSON)
    wrap: Mapped[str]
    quantity: Mapped[int]


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("status IN ('new', 'preparing', 'delivering', 'delivered', 'cancelled')"),
        CheckConstraint("subtotal > 0 AND shipping >= 0 AND total = subtotal + shipping"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recipient: Mapped[str]
    phone: Mapped[str]
    address: Mapped[str]
    delivery_date: Mapped[date] = mapped_column(Date)
    card_message: Mapped[str] = mapped_column(default="")
    subtotal: Mapped[int]
    shipping: Mapped[int]
    total: Mapped[int]
    status: Mapped[str] = mapped_column(default="new", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    customer: Mapped[User] = relationship(lazy="joined")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", lazy="selectin", order_by="OrderItem.product_id")
    custom_items: Mapped[list["CustomOrderItem"]] = relationship(
        back_populates="order", lazy="selectin", order_by="CustomOrderItem.id",
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0"), CheckConstraint("unit_price > 0"))

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]
    order: Mapped[Order] = relationship(back_populates="items")

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class CustomOrderItem(Base):
    __tablename__ = "custom_order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0"), CheckConstraint("unit_price > 0 AND wrap_price >= 0"),
        CheckConstraint("wrap IN ('classic', 'gift')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    quantity: Mapped[int]
    unit_price: Mapped[int]
    wrap: Mapped[str]
    wrap_label: Mapped[str]
    wrap_price: Mapped[int]
    order: Mapped[Order] = relationship(back_populates="custom_items")
    components: Mapped[list["CustomOrderComponent"]] = relationship(
        back_populates="custom_order_item", lazy="selectin", order_by="CustomOrderComponent.stem_id",
    )

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class CustomOrderComponent(Base):
    __tablename__ = "custom_order_components"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price > 0"), UniqueConstraint("custom_order_item_id", "stem_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    custom_order_item_id: Mapped[int] = mapped_column(ForeignKey("custom_order_items.id", ondelete="CASCADE"), index=True)
    stem_id: Mapped[int] = mapped_column(ForeignKey("stems.id"))
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str]
    quantity: Mapped[int]
    unit_price: Mapped[int]
    image: Mapped[str]
    custom_order_item: Mapped[CustomOrderItem] = relationship(back_populates="components")


class SeedState(Base):
    __tablename__ = "seed_state"

    name: Mapped[str] = mapped_column(primary_key=True)


def migrate_user_roles():
    schema_query = "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    with engine.connect() as connection:
        schema = connection.exec_driver_sql(schema_query).scalar_one_or_none()
        if not schema or "'seller'" in schema:
            return
        connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
        connection.commit()
        try:
            with connection.begin():
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                if "'seller'" in connection.exec_driver_sql(schema_query).scalar_one():
                    return
                User.__table__.to_metadata(MetaData(), name="users_with_seller").create(connection)
                connection.exec_driver_sql(
                    "INSERT INTO users_with_seller (id, name, email, password_hash, role) "
                    "SELECT id, name, email, password_hash, role FROM users"
                )
                connection.exec_driver_sql("DROP TABLE users")
                connection.exec_driver_sql("ALTER TABLE users_with_seller RENAME TO users")
                if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                    raise RuntimeError("SQLite foreign-key check failed after migrating account roles")
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            connection.commit()


def seed_demo_seller(session):
    from seed_stems import STEM_ROWS

    seller = session.scalar(select(User).where(User.email == DEMO_SELLER))
    if seller is None:
        seller = User(name="Демо сатушы", email=DEMO_SELLER, role="seller", password_hash=hash_password(DEMO_PASSWORD))
        session.add(seller)
        session.flush()
    if seller.role == "seller":
        session.add_all(
            Stem(seller_id=seller.id, name=name, season=season, price=price, stock=stock, image=image)
            for image, name, season, price, stock in STEM_ROWS
        )
        session.add(SeedState(name="demo_seller"))


def install_demo_database():
    if not DEMO_ENABLED or DATABASE.exists() or not DEMO_DATABASE.is_file():
        return
    with TemporaryDirectory(dir=DATABASE.parent) as directory:
        staged = Path(directory) / DEMO_DATABASE.name
        copyfile(DEMO_DATABASE, staged)
        try:
            # Publish the complete copy only if another startup has not created the database.
            if os.name == "nt":
                staged.rename(DATABASE)
            else:
                DATABASE.hardlink_to(staged)
        except FileExistsError:
            pass


def init_db():
    from seed_catalog import PRODUCTS

    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    # New showcase DB: never import a bundled or local user database.
    Base.metadata.create_all(engine)
    with db(write=True) as session:
        if session.get(SeedState, "catalog") is None:
            session.add_all(Product(**record) for record in PRODUCTS)
            session.add(SeedState(name="catalog"))
        if DEMO_ENABLED and session.get(SeedState, "accounts") is None:
            for name, email, role in (
                ("Демо сатып алушы", DEMO_CUSTOMER, "customer"),
                ("Демо әкімші", DEMO_ADMIN, "admin"),
            ):
                if session.scalar(select(User.id).where(User.email == email)) is None:
                    session.add(User(name=name, email=email, password_hash=hash_password(DEMO_PASSWORD), role=role))
            session.add(SeedState(name="accounts"))
        if DEMO_ENABLED and session.get(SeedState, "demo_seller") is None:
            seed_demo_seller(session)
