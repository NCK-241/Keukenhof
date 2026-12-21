import secrets

from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from existing_auth import existing
from database import DEMO_ADMIN, DEMO_CUSTOMER, DEMO_ENABLED, DEMO_PASSWORD, ROOT
from seed_catalog import CATEGORIES, IMAGE_OPTIONS
from store import DELIVERY_FEE, FREE_DELIVERY_FROM, SORT_OPTIONS, STATUS_LABELS, cart_unit_count, current_user, display_date, money


templates = Jinja2Templates(directory=str(ROOT / "templates"))
templates.env.filters.update(money=money, date=display_date)
templates.env.globals.update(
    categories=CATEGORIES, sort_options=SORT_OPTIONS, statuses=STATUS_LABELS, image_options=IMAGE_OPTIONS,
    delivery_fee=DELIVERY_FEE, free_delivery_from=FREE_DELIVERY_FROM,
    demo_enabled=DEMO_ENABLED and not existing.active, demo_customer_email=DEMO_CUSTOMER, demo_admin_email=DEMO_ADMIN,
    demo_password=DEMO_PASSWORD if DEMO_ENABLED and not existing.active else "",
)


def go(url):
    return RedirectResponse(url, status_code=303)


def notify(request, message, kind="success"):
    request.session["flash"] = {"message": message, "type": kind}


def check_csrf(request, submitted):
    expected = request.session.get("csrf_token")
    if not expected or not secrets.compare_digest(expected.encode(), submitted.encode()):
        raise HTTPException(403, "Парақты қайта ашып, әрекетті қайталап көріңіз.")


def render(request, name, status_code=200, **context):
    user = current_user(request)
    if "csrf_token" not in request.session:
        request.session["csrf_token"] = secrets.token_urlsafe(24)
    return templates.TemplateResponse(
        request=request, name=name, status_code=status_code, context={
            "user": user, "csrf_token": request.session["csrf_token"], "cart_count": cart_unit_count(request, user),
            "flash": request.session.pop("flash", None), "status_code": status_code, **context,
        },
    )
