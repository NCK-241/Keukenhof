import secrets

from fastapi import APIRouter, Form, Request
from sqlalchemy import select

from database import DEMO_ADMIN, DEMO_CUSTOMER, DEMO_ENABLED, DEMO_PASSWORD, DEMO_SELLER, User, db, hash_password, verify_password
from existing_auth import existing, session_scope
from store import EMAIL_PATTERN, current_user, merge_guest_cart, safe_next
from web import check_csrf, go, notify, render


router = APIRouter(include_in_schema=False)
DEMO_ACCOUNTS = {"customer": DEMO_CUSTOMER, "seller": DEMO_SELLER, "admin": DEMO_ADMIN}
DEMO_EMAILS = tuple(DEMO_ACCOUNTS.values())
FALLBACK_HASH = hash_password(secrets.token_hex(32))


def auth_page(request, mode, next_url="", name="", email="", error=None):
    return render(
        request, "auth.html", status_code=400 if error else 200, mode=mode,
        next_url=safe_next(next_url, ""), values={"name": name, "email": email}, error=error,
    )


def account_landing(user, next_url):
    if user.role == "admin":
        return "/admin"
    destination = safe_next(next_url)
    if user.role == "seller":
        return destination if destination == "/seller" or destination.startswith("/seller/stems/") else "/seller"
    return "/catalog" if destination.startswith(("/seller", "/admin")) else destination


def sign_in(request, user, next_url):
    with db(write=True) as session:
        merge_guest_cart(session, request, user)
    request.session.clear()
    request.session["user_id"] = user.id
    if existing.active:
        request.session["login_scope"] = session_scope()
    return go(account_landing(user, next_url))


@router.get("/login")
def login_page(request: Request, next: str = ""):
    user = current_user(request)
    return go(account_landing(user, next)) if user else auth_page(request, "login", next)


@router.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form(""),
          csrf_token: str = Form(""), next: str = Form("")):
    check_csrf(request, csrf_token)
    email = email.strip().lower()
    user = None
    accepted = False
    if len(email) <= 254 and len(password) <= 128:
        if existing.active:
            bound = existing.resolve(email, password, verify_password)
            if bound:
                with db() as session:
                    user = session.scalar(select(User).where(User.email == bound.actor, User.role == bound.role))
                accepted = user is not None
        else:
            with db() as session:
                user = session.scalar(select(User).where(User.email == email))
            accepted = verify_password(password, user.password_hash if user else FALLBACK_HASH)
    if not accepted or not user or (not existing.active and not DEMO_ENABLED and user.email in DEMO_EMAILS):
        return auth_page(request, "login", next, email=email[:254], error="Электрондық пошта немесе құпиясөз қате.")
    return sign_in(request, user, next)


@router.get("/register")
def register_page(request: Request, next: str = ""):
    return go("/login")
    user = current_user(request)
    return go(account_landing(user, next)) if user else auth_page(request, "register", next)


@router.post("/register")
def register(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form(""),
             csrf_token: str = Form(""), next: str = Form("")):
    return go("/login")  # No personal accounts in the shared showcase.
    check_csrf(request, csrf_token)
    name, email = name.strip(), email.strip().lower()
    if not 2 <= len(name) <= 80:
        return auth_page(request, "register", next, name, email, "Атыңыз 2–80 таңбадан тұруы керек.")
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email) or email in DEMO_EMAILS:
        return auth_page(request, "register", next, name, email, "Жарамды электрондық пошта мекенжайын енгізіңіз.")
    if not 8 <= len(password) <= 128 or not password.strip():
        return auth_page(request, "register", next, name, email, "Құпиясөздің ұзындығы 8–128 таңба болуы керек.")

    user = User(name=name, email=email, password_hash=hash_password(password), role="customer")
    with db(write=True) as session:
        if session.scalar(select(User.id).where(User.email == email)) is not None:
            return auth_page(request, "register", next, name, email, "Бұл электрондық пошта тіркелген.")
        session.add(user)
        session.flush()
        merge_guest_cart(session, request, user)
    request.session.clear()
    request.session["user_id"] = user.id
    notify(request, "Тіркелгіңіз жасалды.")
    return go(account_landing(user, next))


@router.post("/demo-login")
def demo_login(request: Request, role: str = Form("customer"), csrf_token: str = Form(""), next: str = Form("")):
    check_csrf(request, csrf_token)
    email = DEMO_ACCOUNTS.get(role)
    if existing.active or not DEMO_ENABLED or email is None:
        return go("/login")
    with db() as session:
        user = session.scalar(select(User).where(User.email == email))
    if not user or user.role != role or not verify_password(DEMO_PASSWORD, user.password_hash):
        return auth_page(request, "login", next, error="Демо тіркелгісі қолжетімсіз.")
    return sign_in(request, user, next)


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form("")):
    check_csrf(request, csrf_token)
    request.session.clear()
    return go("/")
