import re

from fastapi import APIRouter, Depends, Form, HTTPException, Path, Request
from sqlalchemy import select

from database import MAX_DB_ID, Order, Product, db
from seed_catalog import CATEGORIES, IMAGE_OPTIONS
from store import STATUS_LABELS, STATUS_TRANSITIONS, change_order_status, current_user, login_path
from web import check_csrf, go, notify, render


router = APIRouter(prefix="/admin", include_in_schema=False)
PRODUCT_FIELDS = ("name", "slug", "category", "price", "stock", "description", "composition", "image", "active", "featured")


def require_admin(request: Request):
    user = current_user(request)
    if user is None or user.role != "admin":
        raise HTTPException(403, "Бұл бөлім әкімшіге арналған.")


@router.get("")
def admin_page(request: Request):
    if current_user(request) is None:
        return go(login_path("/admin"))
    require_admin(request)
    with db() as session:
        orders = list(session.scalars(select(Order).order_by(Order.id.desc())))
        products = list(session.scalars(select(Product).order_by(Product.active.desc(), Product.id.desc())))
    return render(request, "admin.html", orders=orders, products=products, statuses=STATUS_LABELS, transitions=STATUS_TRANSITIONS)


@router.post("/orders/{order_id}/status")
def order_status(request: Request, order_id: int = Path(ge=1, le=MAX_DB_ID), status: str = Form(""), csrf_token: str = Form("")):
    require_admin(request)
    check_csrf(request, csrf_token)
    try:
        with db(write=True) as session:
            change_order_status(session, order_id, status)
    except HTTPException as error:
        notify(request, error.detail, "error")
    else:
        notify(request, f"№{order_id} тапсырыстың күйі жаңартылды.")
    return go(f"/admin#order-{order_id}")


def get_product(session, product_id):
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Гүл шоғы табылмады.")
    return product


def product_form(request, product=None, values=None, error=None):
    if values is None:
        values = {field: getattr(product, field) for field in PRODUCT_FIELDS} if product else {
            "name": "", "slug": "", "category": next(iter(CATEGORIES)), "price": "", "stock": 0,
            "description": "", "composition": "", "image": next(iter(IMAGE_OPTIONS)), "active": True, "featured": False,
        }
    return render(request, "admin_product.html", status_code=400 if error else 200, product=product, values=values,
                  image_options=IMAGE_OPTIONS, error=error)


@router.get("/products/new")
def product_new(request: Request):
    require_admin(request)
    return product_form(request)


@router.get("/products/{product_id}/edit")
def product_edit(request: Request, product_id: int = Path(ge=1, le=MAX_DB_ID)):
    require_admin(request)
    with db() as session:
        product = get_product(session, product_id)
    return product_form(request, product)


def read_product_form(name: str = Form(""), slug: str = Form(""), category: str = Form(""), price: str = Form(""),
                      stock: str = Form(""), description: str = Form(""), composition: str = Form(""),
                      image: str = Form(""), active: bool = Form(False), featured: bool = Form(False)):
    return {
        "name": name.strip(), "slug": slug.strip().lower(), "category": category, "price": price.strip(),
        "stock": stock.strip(), "description": description.strip(), "composition": composition.strip(),
        "image": image, "active": active, "featured": featured,
    }


def validate_product(values):
    if not 2 <= len(values["name"]) <= 100:
        raise ValueError("Гүл шоғының атауы 2–100 таңбадан тұруы керек.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", values["slug"]) or len(values["slug"]) > 80:
        raise ValueError("Сілтеме коды латын әріптері, сандар және дефис арқылы жазылады.")
    if values["category"] not in CATEGORIES:
        raise ValueError("Гүл шоғының санатын таңдаңыз.")
    if values["image"] not in IMAGE_OPTIONS:
        raise ValueError("Гүл шоғының суретін таңдаңыз.")
    if not 2 <= len(values["description"]) <= 800 or not 2 <= len(values["composition"]) <= 400:
        raise ValueError("Сипаттамасы мен құрамын дұрыс енгізіңіз.")
    try:
        price, stock = int(values["price"]), int(values["stock"])
    except ValueError:
        raise ValueError("Бағасы мен санын бүтін сан ретінде енгізіңіз.") from None
    if not 1 <= price <= 10_000_000 or not 0 <= stock <= 50_000:
        raise ValueError("Бағасы 1–10 000 000 теңге, ал қоры 0–50 000 аралығында болуы керек.")
    return {**values, "price": price, "stock": stock}


def save_product(request, csrf_token, values, product_id=None):
    require_admin(request)
    check_csrf(request, csrf_token)
    with db(write=True) as session:
        product = get_product(session, product_id) if product_id is not None else None
        try:
            fields = validate_product(values)
            existing = session.scalar(select(Product.id).where(Product.slug == fields["slug"]))
            if existing is not None and existing != product_id:
                raise ValueError("Осы сілтеме коды каталогта қолданылған.")
        except ValueError as error:
            return product_form(request, product, values, str(error))
        if product is None:
            session.add(Product(**fields))
        else:
            for key, value in fields.items():
                setattr(product, key, value)
    notify(request, "Гүл шоғы сақталды.")
    return go("/admin#products")


@router.post("/products/new")
def create_product(request: Request, csrf_token: str = Form(""), values: dict = Depends(read_product_form)):
    return save_product(request, csrf_token, values)


@router.post("/products/{product_id}/edit")
def update_product(request: Request, product_id: int = Path(ge=1, le=MAX_DB_ID), csrf_token: str = Form(""),
                   values: dict = Depends(read_product_form)):
    return save_product(request, csrf_token, values, product_id)
