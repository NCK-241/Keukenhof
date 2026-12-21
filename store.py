import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlencode, urlsplit
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, or_, select

from existing_auth import existing, session_scope
from database import (
    CUSTOM_BOUQUET_NAME, DEMO_ADMIN, DEMO_CUSTOMER, DEMO_ENABLED, DEMO_SELLER, MAX_DB_ID, WRAPS, CartItem,
    CustomCartItem, CustomOrderComponent, CustomOrderItem, Order, OrderItem, Product, Stem, User, db,
)


LOCAL_TZ = timezone(timedelta(hours=5))
DELIVERY_FEE = 1500
FREE_DELIVERY_FROM = 30000
MAX_CART_LINES = 25
MAX_GUEST_CART_BYTES = 2300
MIN_STEMS = 3
MAX_STEMS = 101
CUSTOM_LINE_KEY = re.compile(r"[a-f0-9]{32}\Z")
STATUS_LABELS = {
    "new": "Жаңа",
    "preparing": "Дайындалып жатыр",
    "delivering": "Жеткізілуде",
    "delivered": "Жеткізілді",
    "cancelled": "Бас тартылды",
}
STATUS_TRANSITIONS = {
    "new": ("preparing", "cancelled"),
    "preparing": ("delivering", "cancelled"),
    "delivering": ("delivered", "cancelled"),
    "delivered": (),
    "cancelled": (),
}
SORT_OPTIONS = {
    "featured": "Ұсынылған",
    "price_asc": "Бағасы өсу ретімен",
    "price_desc": "Бағасы кему ретімен",
    "newest": "Жаңалары алдымен",
}


def delivery_today():
    return datetime.now(LOCAL_TZ).date()


def money(value):
    return f"{int(value or 0):,} ₸".replace(",", "\u00a0")


def display_date(value):
    if isinstance(value, datetime):
        value = value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(LOCAL_TZ)
    return value.strftime("%d.%m.%Y")


def safe_next(value, fallback="/catalog"):
    decoded = unquote(value)
    if (not decoded.startswith("/") or decoded.startswith("//") or "\\" in decoded
            or any(ord(char) < 32 for char in decoded)):
        return fallback
    path = urlsplit(decoded).path
    allowed = {"/", "/catalog", "/cart", "/delivery", "/checkout", "/orders", "/admin", "/builder", "/seller", "/seller/stems/new"}
    if path in allowed or re.fullmatch(r"/bouquets/[a-z0-9-]+|/seller/stems/[0-9]+/edit", path):
        return value
    return fallback


def login_path(next_url):
    return "/login?" + urlencode({"next": next_url})


def current_user(request):
    if not hasattr(request.state, "user"):
        with db() as session:
            user = session.get(User, request.session.get("user_id")) if "user_id" in request.session else None
        if request.session.get("login_scope") != session_scope():
            user = None
        if existing.active:
            if not existing.permits(user):
                user = None
        elif user and not DEMO_ENABLED and user.email in (DEMO_CUSTOMER, DEMO_ADMIN, DEMO_SELLER):
            user = None
        request.state.user = user
    return request.state.user


def catalog_query(q="", category="", sort="featured", max_price=None):
    query = select(Product).where(Product.active.is_(True))
    if category:
        query = query.where(Product.category == category)
    if max_price:
        query = query.where(Product.price <= max_price)
    if q:
        pattern = q.strip().casefold()
        query = query.where(or_(
            func.casefold(Product.name).contains(pattern, autoescape=True),
            func.casefold(Product.description).contains(pattern, autoescape=True),
            func.casefold(Product.composition).contains(pattern, autoescape=True),
        ))
    sort_expressions = {
        "featured": (Product.featured.desc(), Product.id),
        "price_asc": (Product.price, Product.id),
        "price_desc": (Product.price.desc(), Product.id),
        "newest": (Product.id.desc(),),
    }
    return query.order_by(*sort_expressions.get(sort, sort_expressions["featured"]))


def guest_cart(request):
    return request.session.get("cart", {})


def guest_custom_cart(request):
    return request.session.get("custom_cart", {})


def cart_unit_count(request, user):
    if user and user.role == "customer":
        with db() as session:
            return sum(session.scalar(select(func.coalesce(func.sum(model.quantity), 0)).where(model.user_id == user.id))
                       for model in (CartItem, CustomCartItem))
    return sum(guest_cart(request).values()) + sum(record[2] for record in guest_custom_cart(request).values())


def cart_items(session, request, user):
    if user:
        return list(session.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.product_id)))
    basket = guest_cart(request)
    if not basket:
        return []
    products = session.scalars(select(Product).where(Product.id.in_([int(key) for key in basket])).order_by(Product.id))
    return [CartItem(product_id=product.id, product=product, quantity=basket[str(product.id)]) for product in products]


def custom_cart_records(session, request, user):
    if user:
        return list(session.scalars(select(CustomCartItem).where(CustomCartItem.user_id == user.id).order_by(CustomCartItem.id)))
    return [CustomCartItem(id=line_id, combination=record[0], wrap=record[1], quantity=record[2])
            for line_id, record in guest_custom_cart(request).items()]


def stem_demand(records):
    demand = Counter()
    for record in records:
        for stem_id, quantity in record.combination.items():
            demand[int(stem_id)] += quantity * record.quantity
    return demand


@dataclass(frozen=True)
class StemPortion:
    stem_id: int
    quantity: int
    stem: Stem | None

    @property
    def name(self):
        return self.stem.name if self.stem else "Гүл қолжетімсіз"

    @property
    def image(self):
        return self.stem.image if self.stem else "stem-red-rose.webp"

    @property
    def unit_price(self):
        return self.stem.price if self.stem else 0


@dataclass(frozen=True)
class CustomBouquetLine:
    id: str
    quantity: int
    wrap: str
    components: tuple[StemPortion, ...]
    max_quantity: int

    name = CUSTOM_BOUQUET_NAME

    @property
    def image(self):
        return self.components[0].image

    @property
    def wrap_label(self):
        return WRAPS[self.wrap]["label"]

    @property
    def wrap_price(self):
        return WRAPS[self.wrap]["price"]

    @property
    def unit_price(self):
        return sum(component.unit_price * component.quantity for component in self.components) + self.wrap_price

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    @property
    def available(self):
        return self.quantity <= self.max_quantity


def custom_cart_items(session, records):
    demand = stem_demand(records)
    if not demand:
        return []
    stems = {stem.id: stem for stem in session.scalars(select(Stem).where(Stem.id.in_(demand)))}
    lines = []
    for record in records:
        components = tuple(StemPortion(int(key), amount, stems.get(int(key))) for key, amount in record.combination.items())
        max_quantity = min(
            (part.stem.stock - demand[part.stem_id]) // part.quantity + record.quantity
            if part.stem and part.stem.active else 0
            for part in components
        )
        lines.append(CustomBouquetLine(record.id, record.quantity, record.wrap, components, max(0, max_quantity)))
    return lines


def custom_basket(session, request, user):
    return custom_cart_items(session, custom_cart_records(session, request, user))


def merge_guest_cart(session, request, user):
    if user.role != "customer":
        return
    existing = {item.product_id: item for item in cart_items(session, request, user)}
    custom_existing = custom_cart_records(session, request, user)
    for incoming in cart_items(session, request, None):
        if not incoming.product.active or not incoming.product.stock:
            continue
        current = existing.get(incoming.product_id)
        if current:
            current.quantity = min(incoming.product.stock, current.quantity + incoming.quantity)
        elif len(existing) + len(custom_existing) < MAX_CART_LINES:
            item = CartItem(user_id=user.id, product_id=incoming.product_id, quantity=min(incoming.product.stock, incoming.quantity))
            session.add(item)
            existing[item.product_id] = item
    for incoming in custom_cart_records(session, request, None):
        matching = next((line for line in custom_existing if line.combination == incoming.combination and line.wrap == incoming.wrap), None)
        if matching is not None:
            matching.quantity += incoming.quantity
        elif len(existing) + len(custom_existing) < MAX_CART_LINES:
            record = CustomCartItem(id=uuid4().hex, user_id=user.id, combination=incoming.combination,
                                    wrap=incoming.wrap, quantity=incoming.quantity)
            session.add(record)
            custom_existing.append(record)


def set_cart_quantity(session, request, user, product_id, quantity, *, add=False):
    guest = guest_cart(request)
    item = session.get(CartItem, (user.id, product_id)) if user else None
    current = (item.quantity if item else 0) if user else guest.get(str(product_id), 0)
    new_quantity = current + quantity if add else quantity
    if new_quantity < 0 or (add and quantity < 1):
        raise HTTPException(400, "Гүл шоғының санын тексеріңіз.")
    if new_quantity == 0:
        if item:
            session.delete(item)
        elif not user:
            guest.pop(str(product_id), None)
            request.session["cart"] = guest
        return
    product = session.get(Product, product_id)
    if product is None or not product.active or product.stock < new_quantity:
        raise HTTPException(400, "Қоймада гүл шоғының қажетті саны жоқ.")
    if not current and len(cart_items(session, request, user)) + len(custom_cart_records(session, request, user)) >= MAX_CART_LINES:
        raise HTTPException(400, f"Себетке {MAX_CART_LINES} түрлі гүл шоғын қосуға болады.")
    if item:
        item.quantity = new_quantity
    elif user:
        session.add(CartItem(user_id=user.id, product_id=product_id, quantity=new_quantity))
    else:
        updated = {**guest, str(product_id): new_quantity}
        validate_guest_size(updated, guest_custom_cart(request))
        request.session["cart"] = updated


def validate_guest_size(regular, custom):
    if len(json.dumps([regular, custom])) > MAX_GUEST_CART_BYTES:
        raise HTTPException(400, "Себетке тағы гүл қосу үшін тіркелгіңізге кіріңіз.")


def get_custom_record(records, line_id):
    if CUSTOM_LINE_KEY.fullmatch(line_id):
        for record in records:
            if record.id == line_id:
                return record
    raise HTTPException(404, "Себеттегі гүл шоғы табылмады.")


def validate_combination(combination, wrap):
    if wrap not in WRAPS:
        raise HTTPException(400, "Қаптама түрін таңдаңыз.")
    if (any(not 0 < int(stem_id) <= MAX_DB_ID or not 1 <= quantity <= MAX_STEMS for stem_id, quantity in combination.items())
            or not MIN_STEMS <= sum(combination.values()) <= MAX_STEMS):
        raise HTTPException(400, f"Бір гүл шоғына {MIN_STEMS} пен {MAX_STEMS} аралығында гүл таңдаңыз.")


def persist_custom_record(session, request, user, existing, candidate):
    if user:
        if existing:
            existing.combination = candidate.combination
            existing.wrap = candidate.wrap
            existing.quantity = candidate.quantity
        else:
            candidate.user_id = user.id
            session.add(candidate)
    else:
        payload = {**guest_custom_cart(request), candidate.id: [candidate.combination, candidate.wrap, candidate.quantity]}
        validate_guest_size(guest_cart(request), payload)
        request.session["custom_cart"] = payload


def put_custom_bouquet(session, request, user, combination, wrap, edit=""):
    validate_combination(combination, wrap)
    records = custom_cart_records(session, request, user)
    if edit:
        existing = get_custom_record(records, edit)
    else:
        existing = next((record for record in records if record.combination == combination and record.wrap == wrap), None)

    if existing is None and len(cart_items(session, request, user)) + len(records) >= MAX_CART_LINES:
        raise HTTPException(400, f"Себетке {MAX_CART_LINES} түрлі гүл шоғын қосуға болады.")
    quantity = (existing.quantity if existing else 0) + (0 if edit else 1)
    candidate = CustomCartItem(id=existing.id if existing else uuid4().hex, combination=combination, wrap=wrap, quantity=quantity)
    competing = [record for record in records if record is not existing]
    line = custom_cart_items(session, [candidate, *competing])[0]
    if not line.available:
        raise HTTPException(400, "Таңдалған гүлдердің қоры жеткіліксіз. Гүл санын немесе құрамын өзгертіңіз.")
    persist_custom_record(session, request, user, existing, candidate)
    return candidate.id


def change_custom_quantity(session, request, user, line_id, quantity):
    records = custom_cart_records(session, request, user)
    existing = get_custom_record(records, line_id)
    if quantity == 0:
        if user:
            session.delete(existing)
        else:
            request.session["custom_cart"] = {key: value for key, value in guest_custom_cart(request).items() if key != line_id}
        return
    line = next(item for item in custom_cart_items(session, records) if item.id == line_id)
    if not 1 <= quantity <= line.max_quantity:
        raise HTTPException(400, "Таңдалған гүлдердің қоры жеткіліксіз.")
    candidate = CustomCartItem(id=line_id, combination=existing.combination, wrap=existing.wrap, quantity=quantity)
    persist_custom_record(session, request, user, existing, candidate)


def totals(items, custom_items=()):
    subtotal = sum(item.line_total for item in (*items, *custom_items))
    shipping = DELIVERY_FEE if 0 < subtotal < FREE_DELIVERY_FROM else 0
    return {"subtotal": subtotal, "shipping": shipping, "total": subtotal + shipping}


def checkout_allowed(items, custom_items=()):
    return (bool(items or custom_items) and all(item.product.active and item.quantity <= item.product.stock for item in items)
            and all(item.available for item in custom_items))


def place_order(session, request, user, values):
    items = cart_items(session, request, user)
    custom_records = custom_cart_records(session, request, user)
    custom_items = custom_cart_items(session, custom_records)
    if not checkout_allowed(items, custom_items):
        raise HTTPException(400, "Тапсырысты рәсімдеу үшін себеттегі гүл шоқтарының санын тексеріңіз.")
    order = Order(user_id=user.id, **values, **totals(items, custom_items))
    session.add(order)
    for item in items:
        order.items.append(OrderItem(
            product_id=item.product_id, name=item.product.name, unit_price=item.product.price, quantity=item.quantity,
        ))
        item.product.stock -= item.quantity
        session.delete(item)
    for line, record in zip(custom_items, custom_records, strict=True):
        ordered_line = CustomOrderItem(name=line.name, quantity=line.quantity, unit_price=line.unit_price,
                                      wrap=line.wrap, wrap_label=line.wrap_label, wrap_price=line.wrap_price)
        order.custom_items.append(ordered_line)
        for portion in line.components:
            stem = portion.stem
            stem.stock -= line.quantity * portion.quantity
            ordered_line.components.append(CustomOrderComponent(stem_id=stem.id, seller_id=stem.seller_id, name=stem.name,
                                                                quantity=portion.quantity, unit_price=stem.price, image=stem.image))
        session.delete(record)
    session.flush()
    return order.id


def change_order_status(session, order_id, next_status):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Тапсырыс табылмады.")
    if next_status not in STATUS_TRANSITIONS[order.status]:
        raise HTTPException(400, "Тапсырыстың ағымдағы күйін осылай өзгерту мүмкін емес.")
    if next_status == "cancelled":
        for item in order.items:
            session.get(Product, item.product_id).stock += item.quantity
        for line in order.custom_items:
            for portion in line.components:
                session.get(Stem, portion.stem_id).stock += line.quantity * portion.quantity
    order.status = next_status


EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+\Z")
PHONE_PATTERN = re.compile(r"[+\d() .-]{7,24}\Z", re.ASCII)
