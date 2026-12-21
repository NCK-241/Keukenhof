from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from commerce import buyer
from database import MAX_DB_ID, SEASONS, WRAPS, Stem, db
from store import MAX_STEMS, MIN_STEMS, current_user, custom_cart_records, get_custom_record, put_custom_bouquet, stem_demand
from web import check_csrf, go, notify, render


router = APIRouter(include_in_schema=False)


def builder_view(request, edit="", values=None, error=None):
    user = current_user(request)
    if edit:
        buyer(request)
    cart_user = user if user and user.role == "customer" else None
    with db() as session:
        stems = list(session.scalars(select(Stem).where(Stem.active.is_(True)).order_by(Stem.id)))
        records = custom_cart_records(session, request, cart_user)
    edited = get_custom_record(records, edit) if edit else None
    if values is None:
        values = {"stems": {int(key): qty for key, qty in edited.combination.items()} if edited else {},
                  "wrap": edited.wrap if edited else "classic"}
    competing = stem_demand(record for record in records if record is not edited)
    bouquet_count = edited.quantity if edited else 1
    stock_by_stem = {stem.id: max(0, stem.stock - competing[stem.id]) // bouquet_count for stem in stems}
    available = [stem for stem in stems if stock_by_stem[stem.id]]
    preset = (next((stem for stem in available if stem.image == "stem-red-rose.webp"), None)
              or next((stem for stem in available if stem.season == "all_year"), None)
              or next(iter(available), None))
    wrap_price = WRAPS.get(values["wrap"], WRAPS["classic"])["price"]
    flowers_subtotal = sum(stem.price * values["stems"].get(stem.id, 0) for stem in stems)
    return render(
        request, "builder.html", status_code=400 if error else 200, stems=stems, seasons=SEASONS, wraps=WRAPS,
        min_stems=MIN_STEMS, max_stems=MAX_STEMS, values=values, edit=edit, error=error,
        preset_stem_id=preset.id if preset else None, stock_by_stem=stock_by_stem, bouquet_count=bouquet_count,
        stem_count=sum(values["stems"].values()), flowers_subtotal=flowers_subtotal, wrap_price=wrap_price,
        bouquet_total=flowers_subtotal + wrap_price,
    )


@router.get("/builder")
def builder(request: Request, edit: str = ""):
    return builder_view(request, edit)


def process_builder(request, form):
    check_csrf(request, str(form.get("csrf_token", "")))
    user = buyer(request)
    edit = str(form.get("edit", ""))
    wrap = str(form.get("wrap", "classic"))
    combination = {}
    invalid = False
    for key, value in form.items():
        if not key.startswith("stem_") or value in ("", "0"):
            continue
        stem_id = key.removeprefix("stem_")
        if (not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 3
                or not stem_id.isascii() or not stem_id.isdecimal() or len(stem_id) > 19 or not 1 <= int(stem_id) <= MAX_DB_ID):
            invalid = True
            continue
        quantity = int(value)
        if quantity:
            combination[int(stem_id)] = quantity

    values = {"stems": combination, "wrap": wrap}
    if invalid:
        return builder_view(request, edit, values, "Гүлдердің санын бүтін санмен көрсетіңіз.")
    try:
        with db(write=bool(user)) as session:
            put_custom_bouquet(session, request, user, {str(key): combination[key] for key in sorted(combination)}, wrap, edit)
    except HTTPException as error:
        if error.status_code == 404:
            raise
        return builder_view(request, edit, values, error.detail)
    notify(request, "Гүл шоғы жаңартылды." if edit else "Жеке гүл шоғы себетке қосылды.")
    return go("/cart")


@router.post("/builder/add")
async def builder_add(request: Request):
    async with request.form() as form:
        return await run_in_threadpool(process_builder, request, form)
