import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from accounts import router as account_routes
from existing_auth import existing
from admin import require_admin, router as admin_routes
from bouquet_builder import router as bouquet_builder_routes
from commerce import router as commerce_routes
from database import ROOT, Product, User, db, engine, init_db, session_secret
from seed_catalog import CATEGORIES
from seller import router as seller_routes
from store import SORT_OPTIONS, catalog_query
from web import render


@asynccontextmanager
async def lifespan(_app):
    init_db()
    try:
        if existing.active:
            with db() as session:
                actors = dict(session.execute(select(User.email, User.role)
                    .where(User.email.in_(existing.actor_roles))).all())
            if actors != existing.actor_roles:
                raise RuntimeError("A configured synthetic actor or role is unavailable.")
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Keukenhof API",
    description="Гүл шоқтарының каталогын іздеу, сүзгілеу және жеке гүл шоғы туралы деректерді алу.",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
admin_api = APIRouter(dependencies=[Depends(require_admin)])
app.add_middleware(
    SessionMiddleware, secret_key=session_secret(), session_cookie="keukenhof_session", max_age=12 * 60 * 60,
    same_site="lax", https_only=True,
)
app.mount("/static", StaticFiles(directory=ROOT / "static", check_dir=False), name="static")
@app.middleware("http")
async def showcase_policy(request, call_next):
    path = request.url.path
    if request.method == "DELETE" or (request.method == "POST" and (path.endswith("/remove") or path.endswith("/cancel"))):
        return JSONResponse({"detail": "Бұл әрекет оқу көрсетілімінде жабық."}, status_code=403)
    return await call_next(request)

app.include_router(account_routes)
app.include_router(commerce_routes)
app.include_router(bouquet_builder_routes)
app.include_router(admin_routes)
app.include_router(seller_routes)


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request, exc):
    if request.url.path.startswith(("/api", "/static/")):
        return await http_exception_handler(request, exc)
    message = "Сұралған бет табылмады." if exc.detail == "Not Found" else str(exc.detail)
    return render(request, "error.html", status_code=exc.status_code, message=message)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request, exc):
    if request.url.path.startswith("/api"):
        return await request_validation_exception_handler(request, exc)
    return render(request, "error.html", status_code=422, message="Енгізілген деректерді тексеріп, қайталап көріңіз.")


@app.get("/health", include_in_schema=False)
def health():
    return {"app": "keukenhof-flowers", "status": "ok"}


@app.get("/", include_in_schema=False)
def home(request: Request):
    return render(request, "home.html")


@app.get("/catalog", include_in_schema=False)
def catalog(request: Request, q: str = "", category: str = "", sort: str = "featured", max_price: str = ""):
    q = q.strip()[:100]
    category = category if category in CATEGORIES else ""
    sort = sort if sort in SORT_OPTIONS else "featured"
    max_price = int(max_price) if max_price.isascii() and max_price.isdecimal() and len(max_price) <= 8 else 0
    with db() as session:
        products = list(session.scalars(catalog_query(q, category, sort, max_price)))
    return render(request, "catalog.html", products=products, q=q, category=category, sort=sort, max_price=max_price or "")


@app.get("/bouquets/{slug}", include_in_schema=False)
def product_page(request: Request, slug: str):
    with db() as session:
        product = get_active_product(session, slug)
        related = list(session.scalars(catalog_query(category=product.category).where(Product.id != product.id).limit(3)))
    return render(request, "product.html", product=product, related=related)


@app.get("/delivery", include_in_schema=False)
def delivery(request: Request):
    return render(request, "delivery.html")


class ProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    category: str
    price: int
    stock: int
    description: str
    composition: str
    image: str


def get_active_product(session, slug):
    product = session.scalar(select(Product).where(Product.slug == slug, Product.active.is_(True)))
    if product is None:
        raise HTTPException(404, "Гүл шоғы табылмады.")
    return product


@admin_api.get("/docs", include_in_schema=False)
def swagger_docs():
    page = get_swagger_ui_html(openapi_url="/openapi.json", title="Keukenhof — Swagger UI",
                               swagger_favicon_url="/static/images/mark.png")
    page.headers["Cache-Control"] = "no-store"
    return page


@admin_api.get("/redoc", include_in_schema=False)
def reference_docs():
    page = get_redoc_html(openapi_url="/openapi.json", title="Keukenhof — API",
                         redoc_favicon_url="/static/images/mark.png", with_google_fonts=False)
    page.headers["Cache-Control"] = "no-store"
    return page


@admin_api.get("/openapi.json", include_in_schema=False)
def api_schema():
    return JSONResponse(app.openapi(), headers={"Cache-Control": "no-store"})


@admin_api.get("/api/products", response_model=list[ProductSummary], tags=["Гүл шоқтары"], summary="Каталогты іздеу")
def api_products(
    response: Response,
    q: str = Query("", max_length=100),
    category: Literal["roses", "tulips", "mixed"] | None = None,
    sort: Literal["featured", "price_asc", "price_desc", "newest"] = "featured",
    max_price: int | None = Query(None, gt=0, le=10_000_000),
):
    response.headers["Cache-Control"] = "no-store"
    with db() as session:
        return list(session.scalars(catalog_query(q, category, sort, max_price)))


@admin_api.get("/api/products/{slug}", response_model=ProductSummary, tags=["Гүл шоқтары"], summary="Гүл шоғын көру")
def api_product(slug: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with db() as session:
        return get_active_product(session, slug)


app.include_router(admin_api)
