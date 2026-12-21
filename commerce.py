from datetime import date

from fastapi import APIRouter, Form, HTTPException, Path, Request
from sqlalchemy import select

from database import MAX_DB_ID, Order, db
from store import (
    PHONE_PATTERN, STATUS_LABELS, cart_items, change_custom_quantity, change_order_status, checkout_allowed,
    current_user, custom_basket, delivery_today, login_path, place_order, safe_next, set_cart_quantity, totals,
)
from web import check_csrf, go, notify, render


router = APIRouter(include_in_schema=False)


def buyer(request):
    user = current_user(request)
    if user and user.role != "customer":
        raise HTTPException(403, "Бұл бөлім сатып алушыға арналған.")
    return user


@router.get("/cart")
def cart_page(request: Request):
    user = buyer(request)
    with db() as session:
        items = cart_items(session, request, user)
        custom_items = custom_basket(session, request, user)
    return render(request, "cart.html", items=items, custom_items=custom_items,
                  checkout_allowed=checkout_allowed(items, custom_items), **totals(items, custom_items))


def update_cart(request, csrf_token, product_id, quantity, message, *, next_url="/cart", add=False):
    check_csrf(request, csrf_token)
    user = buyer(request)
    try:
        with db(write=bool(user)) as session:
            set_cart_quantity(session, request, user, product_id, quantity, add=add)
    except HTTPException as error:
        notify(request, error.detail, "error")
    else:
        notify(request, message)
    return go(safe_next(next_url, "/cart"))


@router.post("/cart/add")
def cart_add(request: Request, product_id: int = Form(..., ge=1, le=MAX_DB_ID), quantity: int = Form(1),
             csrf_token: str = Form(""), next: str = Form("/cart")):
    return update_cart(request, csrf_token, product_id, quantity, "Гүл шоғы себетке қосылды.", next_url=next, add=True)


@router.post("/cart/update")
def cart_update(request: Request, product_id: int = Form(..., ge=1, le=MAX_DB_ID), quantity: int = Form(...),
                csrf_token: str = Form("")):
    return update_cart(request, csrf_token, product_id, quantity, "Себет жаңартылды.")


@router.post("/cart/remove")
def cart_remove(request: Request, product_id: int = Form(..., ge=1, le=MAX_DB_ID), csrf_token: str = Form("")):
    return update_cart(request, csrf_token, product_id, 0, "Гүл шоғы себеттен алынды.")


def update_custom_cart(request, csrf_token, line_id, quantity, message):
    check_csrf(request, csrf_token)
    user = buyer(request)
    try:
        with db(write=bool(user)) as session:
            change_custom_quantity(session, request, user, line_id, quantity)
    except HTTPException as error:
        notify(request, error.detail, "error")
    else:
        notify(request, message)
    return go("/cart")


@router.post("/cart/custom/update")
def custom_cart_update(request: Request, line_id: str = Form(...), quantity: int = Form(..., ge=1), csrf_token: str = Form("")):
    return update_custom_cart(request, csrf_token, line_id, quantity, "Себет жаңартылды.")


@router.post("/cart/custom/remove")
def custom_cart_remove(request: Request, line_id: str = Form(...), csrf_token: str = Form("")):
    return update_custom_cart(request, csrf_token, line_id, 0, "Гүл шоғы себеттен алынды.")


def checkout_view(request, items, custom_items, values, error=None):
    return render(
        request, "checkout.html", status_code=400 if error else 200, items=items, custom_items=custom_items,
        values=values, error=error, today=delivery_today().isoformat(),
        checkout_allowed=checkout_allowed(items, custom_items), **totals(items, custom_items),
    )


def unavailable_checkout(request):
    notify(request, "Тапсырысты рәсімдеу үшін себеттегі гүл шоқтарының санын тексеріңіз.", "error")
    return go("/cart")


@router.get("/checkout")
def checkout_page(request: Request):
    user = buyer(request)
    if not user:
        return go(login_path("/checkout"))
    with db() as session:
        items = cart_items(session, request, user)
        custom_items = custom_basket(session, request, user)
    if not checkout_allowed(items, custom_items):
        return unavailable_checkout(request)
    return checkout_view(request, items, custom_items, {
        "recipient": "Демо алушы", "phone": "0000000", "address": "Демо көше 1", "delivery_date": delivery_today().isoformat(), "card_message": "",
    })


def validate_delivery(values):
    if not 2 <= len(values["recipient"]) <= 100:
        raise ValueError("Алушының аты-жөні 2–100 таңбадан тұруы керек.")
    phone = values["phone"]
    if not PHONE_PATTERN.fullmatch(phone) or not 7 <= sum(char.isdigit() for char in phone) <= 15:
        raise ValueError("Алушының телефон нөмірін дұрыс енгізіңіз.")
    if not 5 <= len(values["address"]) <= 240:
        raise ValueError("Жеткізу мекенжайын толық енгізіңіз.")
    if len(values["card_message"]) > 300:
        raise ValueError("Ашықхат мәтіні 300 таңбадан аспауы керек.")
    try:
        day = date.fromisoformat(values["delivery_date"])
    except ValueError:
        raise ValueError("Жеткізу күнін таңдаңыз.") from None
    if day < delivery_today():
        raise ValueError("Жеткізу күні бүгінгі күннен ерте болмауы керек.")
    return {**values, "delivery_date": day}


@router.post("/checkout")
def checkout(request: Request, csrf_token: str = Form(""), recipient: str = Form(""), phone: str = Form(""),
             address: str = Form(""), delivery_date: str = Form(""), card_message: str = Form("")):
    check_csrf(request, csrf_token)
    user = buyer(request)
    if not user:
        return go(login_path("/checkout"))
    values = {key: value.strip() for key, value in dict(
        recipient="Демо алушы", phone="0000000", address="Демо көше 1", delivery_date=delivery_date, card_message="",
    ).items()}
    try:
        delivery = validate_delivery(values)
    except ValueError as error:
        with db() as session:
            items = cart_items(session, request, user)
            custom_items = custom_basket(session, request, user)
        if not checkout_allowed(items, custom_items):
            return unavailable_checkout(request)
        return checkout_view(request, items, custom_items, values, str(error))

    try:
        with db(write=True) as session:
            order_id = place_order(session, request, user, delivery)
    except HTTPException as error:
        notify(request, error.detail, "error")
        return go("/cart")
    notify(request, f"№{order_id} тапсырыс қабылданды.")
    return go(f"/orders#order-{order_id}")


@router.get("/orders")
def orders_page(request: Request):
    user = buyer(request)
    if not user:
        return go(login_path("/orders"))
    with db() as session:
        orders = list(session.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())))
    return render(request, "orders.html", orders=orders, statuses=STATUS_LABELS)


@router.post("/orders/{order_id}/cancel")
def order_cancel(request: Request, order_id: int = Path(ge=1, le=MAX_DB_ID), csrf_token: str = Form("")):
    check_csrf(request, csrf_token)
    user = buyer(request)
    if not user:
        return go(login_path("/orders"))
    with db(write=True) as session:
        order = session.get(Order, order_id)
        if not order or order.user_id != user.id:
            raise HTTPException(404, "Тапсырыс табылмады.")
        if order.status != "new":
            notify(request, "Тапсырыстан тек дайындау басталғанға дейін бас тартуға болады.", "error")
        else:
            change_order_status(session, order_id, "cancelled")
            notify(request, f"№{order_id} тапсырысынан бас тартылды.")
    return go(f"/orders#order-{order_id}")
