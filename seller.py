from hashlib import sha256
import json

from fastapi import APIRouter, Depends, Form, HTTPException, Path, Request
from sqlalchemy import select

from database import MAX_DB_ID, SEASONS, CustomOrderComponent, CustomOrderItem, Order, Stem, db
from seed_stems import STEM_IMAGE_OPTIONS
from store import current_user, login_path
from web import check_csrf, go, notify, render


router = APIRouter(prefix="/seller", include_in_schema=False)
STEM_FIELDS = ("name", "season", "price", "stock", "image", "active")


def require_seller(request, *, redirect_guest=False):
    user = current_user(request)
    if user is None and redirect_guest:
        return None, go(login_path(request.url.path))
    if user is None or user.role != "seller":
        raise HTTPException(403, "Бұл бөлім сатушыларға арналған.")
    return user, None


def owned_stem(session, seller_id, stem_id):
    stem = session.scalar(select(Stem).where(Stem.id == stem_id, Stem.seller_id == seller_id))
    if stem is None:
        raise HTTPException(404, "Гүл сабағы табылмады.")
    return stem


def inventory_summary(stems):
    by_season = {
        season: dict(season=season, label=label, total=0, active=0, stock=0)
        for season, label in SEASONS.items()
    }
    for stem in stems:
        counts = by_season[stem.season]
        counts["total"] += 1
        if stem.active:
            counts["active"] += 1
            counts["stock"] += stem.stock
    season_summary = list(by_season.values())
    totals = {field: sum(row[field] for row in season_summary) for field in ("total", "active")}
    return totals, season_summary


def ordered_stems(session, seller_id):
    quantity = CustomOrderComponent.quantity * CustomOrderItem.quantity
    query = (
        select(
            Order.id.label("order_id"), Order.created_at, Order.status, CustomOrderComponent.name,
            quantity.label("quantity"), CustomOrderComponent.unit_price,
            (quantity * CustomOrderComponent.unit_price).label("line_total"),
        )
        .select_from(CustomOrderComponent)
        .join(CustomOrderItem, CustomOrderComponent.custom_order_item_id == CustomOrderItem.id)
        .join(Order, CustomOrderItem.order_id == Order.id)
        .where(CustomOrderComponent.seller_id == seller_id)
        .order_by(Order.id.desc(), CustomOrderComponent.id)
    )
    return list(session.execute(query).mappings())


@router.get("")
def dashboard(request: Request):
    seller, redirect = require_seller(request, redirect_guest=True)
    if redirect:
        return redirect
    with db() as session:
        stems = list(session.scalars(
            select(Stem).where(Stem.seller_id == seller.id).order_by(Stem.active.desc(), Stem.id.desc())
        ))
        order_lines = ordered_stems(session, seller.id)
    summary, season_summary = inventory_summary(stems)
    return render(request, "seller.html", stems=stems, order_lines=order_lines, seasons=SEASONS,
                  summary=summary, season_summary=season_summary)


def stem_revision(stem):
    fields = [getattr(stem, key) for key in STEM_FIELDS]
    return sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).hexdigest()


def stem_form(request, stem=None, values=None, error=None, status_code=200):
    if values is None:
        values = {field: getattr(stem, field) for field in STEM_FIELDS} if stem else {
            "name": "", "season": "all_year", "price": "", "stock": 0,
            "image": next(iter(STEM_IMAGE_OPTIONS)), "active": True,
        }
    return render(request, "seller_stem.html", status_code=status_code, stem=stem, values=values,
                  seasons=SEASONS, image_options=STEM_IMAGE_OPTIONS, error=error,
                  revision=stem_revision(stem) if stem else "")


@router.get("/stems/new")
def stem_new(request: Request):
    _, redirect = require_seller(request, redirect_guest=True)
    return redirect or stem_form(request)


@router.get("/stems/{stem_id}/edit")
def stem_edit(request: Request, stem_id: int = Path(ge=1, le=MAX_DB_ID)):
    seller, redirect = require_seller(request, redirect_guest=True)
    if redirect:
        return redirect
    with db() as session:
        stem = owned_stem(session, seller.id, stem_id)
    return stem_form(request, stem)


def read_stem_form(name: str = Form(""), season: str = Form(""), price: str = Form(""), stock: str = Form(""),
                   image: str = Form(""), active: bool = Form(False)):
    return {"name": name.strip(), "season": season, "price": price.strip(), "stock": stock.strip(),
            "image": image, "active": active}


def validate_stem(values):
    if not 2 <= len(values["name"]) <= 100:
        raise ValueError("Гүлдің атауы 2–100 таңбадан тұруы керек.")
    if values["season"] not in SEASONS:
        raise ValueError("Гүлдің маусымын таңдаңыз.")
    if values["image"] not in STEM_IMAGE_OPTIONS:
        raise ValueError("Гүлдің суретін таңдаңыз.")
    try:
        price, stock = int(values["price"]), int(values["stock"])
    except ValueError:
        raise ValueError("Бағасы мен қордағы санын бүтін сан түрінде енгізіңіз.") from None
    if not 1 <= price <= 1_000_000 or not 0 <= stock <= 50_000:
        raise ValueError("Бағасы 1–1 000 000 ₸, ал қордағы саны 0–50 000 аралығында болуы керек.")
    return {**values, "price": price, "stock": stock}


def save_stem(request, csrf_token, values, stem_id=None, revision=""):
    seller, _ = require_seller(request)
    check_csrf(request, csrf_token)
    error = None
    status_code = 400
    with db(write=True) as session:
        stem = owned_stem(session, seller.id, stem_id) if stem_id is not None else None
        if stem is not None and revision != stem_revision(stem):
            error = "Гүл туралы деректер өзгерді. Ағымдағы мәндерді тексеріп, әрекетті қайталаңыз."
            values = None
            status_code = 409
        else:
            try:
                fields = validate_stem(values)
            except ValueError as exc:
                error = str(exc)
            else:
                if stem is None:
                    session.add(Stem(seller_id=seller.id, **fields))
                else:
                    for field, value in fields.items():
                        setattr(stem, field, value)
    if error:
        return stem_form(request, stem, values, error, status_code)
    notify(request, "Гүл туралы деректер сақталды.")
    return go("/seller")


@router.post("/stems/new")
def create_stem(request: Request, csrf_token: str = Form(""), values: dict = Depends(read_stem_form)):
    return save_stem(request, csrf_token, values)


@router.post("/stems/{stem_id}/edit")
def update_stem(request: Request, stem_id: int = Path(ge=1, le=MAX_DB_ID), csrf_token: str = Form(""),
                revision: str = Form(""), values: dict = Depends(read_stem_form)):
    return save_stem(request, csrf_token, values, stem_id, revision)
