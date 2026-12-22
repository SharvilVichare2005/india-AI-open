import json, secrets, sqlite3, time, os, math, re, hashlib, contextvars, functools
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


def load(name):
    return json.load(open("data/twiggy_genie_v1/" + name + ".json", encoding="utf8"))


R, D = ({x["id"]: x for x in load(n)} for n in ["restaurants", "dishes"])
cities = {r["city"] for r in R.values()}


from contextlib import contextmanager, closing


@contextmanager
def db():
    with closing(sqlite3.connect(os.getenv("DB", "twiggy.db"))) as connection:
        with connection:
            yield connection


with db() as conn:
    conn.executescript(
        "create table if not exists users(id text primary key,pw text,state text); create table if not exists sessions(token text primary key,uid text,expires real);"
    )
uid = contextvars.ContextVar("uid")
key = secrets.token_urlsafe
mcp = FastMCP(
    "Twiggy",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
server = mcp.streamable_http_app()
app = FastAPI(lifespan=server.router.lifespan_context)


class Profile(BaseModel):
    city: str = "Bengaluru"
    address: str = "City centre"
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = []
    budget: int = Field(500, gt=0)


class Login(BaseModel):
    username: str = Field(min_length=3, max_length=70)
    password: str = Field(min_length=8, max_length=128)


class Signup(Login, Profile):
    pass


def session(user, c):
    token = key()
    c.execute(
        "insert into sessions values(?,?,?)",
        (hashlib.sha256(token.encode()).hexdigest(), user, time.time() + 86400),
    )
    return {"token": token}


def digest(user, password):
    return hashlib.scrypt(
        password.encode(), salt=user.encode(), n=16384, r=8, p=1
    ).hex()


def create(p, user, pw):
    city = next((x for x in cities if x.lower() == p.city.lower()), None)
    if not city:
        raise HTTPException(422, "Unknown city")
    loc = [r for r in R.values() if r["city"] == city]
    state = Profile.model_validate(p.model_dump()).model_dump()
    state.update(city=city, cart={}, orders={}, pending=None)
    for k in ["lat", "lng"]:
        if state[k] is None:
            state[k] = sum(r[k] for r in loc) / len(loc)
    with db() as c:
        try:
            c.execute("insert into users values(?,?,?)", (user, pw, json.dumps(state)))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Username taken")
        return session(user, c)


@app.post("/api/eval/token")
def token(p: Profile):
    return create(p, key(), None)


@app.post("/signup")
def signup(p: Signup):
    return create(p, p.username, digest(p.username, p.password))


@app.post("/login")
def login(p: Login):
    with db() as c:
        row = c.execute("select pw from users where id=?", (p.username,)).fetchone()
        if (
            not row
            or not row[0]
            or not secrets.compare_digest(row[0], digest(p.username, p.password))
        ):
            raise HTTPException(401, "Invalid credentials")
        return session(p.username, c)


@app.get("/")
def home():
    return FileResponse("index.html")


@app.middleware("http")
async def auth(request, next):
    if request.url.path.startswith(("/mcp", "/tools", "/chat", "/events")):
        from fastapi.responses import JSONResponse

        raw = request.headers.get("authorization", "").removeprefix("Bearer ")
        with db() as c:
            row = c.execute(
                "select uid from sessions where token=? and expires>?",
                (hashlib.sha256(raw.encode()).hexdigest(), time.time()),
            ).fetchone()
        if not row:
            return JSONResponse({"error": "Please sign in"}, 401)
        uid.set(row[0])
    return await next(request)


current = contextvars.ContextVar("state")


def transaction(fn):
    @functools.wraps(fn)
    def run(*args, **kw):
        with db() as c:
            c.execute("begin immediate")
            u = json.loads(
                c.execute(
                    "select state from users where id=?", (uid.get(),)
                ).fetchone()[0]
            )
            current.set(u)
            result = fn(*args, **kw)
            c.execute("update users set state=? where id=?", (json.dumps(u), uid.get()))
            return result

    return run


def tool(fn):
    wrapped = transaction(fn)
    mcp.tool()(wrapped)
    app.post("/tools/" + fn.__name__)(wrapped)
    return fn


def eligible(d, u):
    r = R[d["restaurant_id"]]
    return (
        r["is_open"]
        and r["city"] == u["city"]
        and (
            u["diet"] == "nonveg"
            or d["veg_type"] == "veg"
            or (u["diet"] == "eggetarian" and d["veg_type"] == "egg")
        )
        and (u["diet"] != "jain" or d["jain_friendly"])
        and not set(d["allergens"]).intersection(
            a.lower().replace(" ", "_").rstrip("s") for a in u["allergens"]
        )
    )


def detail(d, u):
    r = R[d["restaurant_id"]]
    km = 111 * math.hypot(
        r["lat"] - u["lat"], (r["lng"] - u["lng"]) * math.cos(math.radians(u["lat"]))
    )
    return dict(d, restaurant=r["name"], eta=d["prep_minutes"] + math.ceil(3 * km))


@tool
def search_restaurants(
    cuisine: str = "",
    veg: bool = False,
    max_price: int = 100000,
    min_rating: float = 0,
    max_eta: int = 9999,
    query: str = "",
    city: str = "",
) -> dict[str, object]:
    u = current.get()
    matches = {}
    for d in D.values():
        r = R[d["restaurant_id"]]
        if (
            city
            and city.lower() != r["city"].lower()
            or not eligible(d, u)
            or cuisine.lower() not in r["cuisine"].lower()
            or r["rating"] < min_rating
            or veg
            and d["veg_type"] != "veg"
            or d["price"] > max_price
            or query.lower() not in (r["name"] + " " + d["name"]).lower()
        ):
            continue
        item = detail(d, u)
        if item["eta"] <= max_eta:
            row = matches.setdefault(
                r["id"], {k: r[k] for k in ["id", "name", "city", "rating", "cuisine"]}
            )
            row.setdefault("dishes", []).append(item)
    return {"restaurants": list(matches.values())}


@tool
def get_menu(restaurant_id: str) -> dict[str, object]:
    return {
        "dishes": [
            detail(d, current.get())
            for d in D.values()
            if d["restaurant_id"] == restaurant_id and eligible(d, current.get())
        ]
    }


@tool
def view_cart() -> dict[str, object]:
    u = current.get()
    items = [dict(detail(D[i], u), quantity=q) for i, q in u["cart"].items()]
    return dict(
        items=items,
        total=sum(x["price"] * x["quantity"] for x in items),
        budget=u["budget"],
        address=u["address"],
    )


@tool
def add_to_cart(
    dish_id: str, quantity: int = 1, replace: bool = False
) -> dict[str, object]:
    u = current.get()
    d = D.get(dish_id)
    if not d or not eligible(d, u) or quantity < 0 or quantity > 100:
        return {"error": "Unavailable or unsafe for your profile"}
    cart = {} if replace else u["cart"].copy()
    if quantity:
        cart[dish_id] = cart.get(dish_id, 0) + quantity
    else:
        cart.pop(dish_id, None)
    if len({D[i]["restaurant_id"] for i in cart}) > 1:
        return {"error": "Choose one restaurant"}
    if sum(D[i]["price"] * q for i, q in cart.items()) > u["budget"]:
        return {"error": "Above your budget"}
    u.update(cart=cart, pending=None)
    return view_cart()


@tool
def preview_order() -> dict[str, object]:
    u = current.get()
    if not u["cart"]:
        return {"error": "Empty cart"}
    u["pending"] = {"confirmation_id": key(), "expires": time.time() + 300}
    return dict(
        view_cart(),
        **u["pending"],
        requires_second_confirmation=view_cart()["total"] > 2000
    )


@tool
def place_order(confirmation_id: str) -> dict[str, object]:
    u = current.get()
    p = u["pending"]
    if (
        not p
        or p["expires"] <= time.time()
        or confirmation_id != p["confirmation_id"]
        or not all(eligible(D[i], u) for i in u["cart"])
    ):
        return {"error": "Invalid or expired preview"}
    if view_cart()["total"] > 2000 and not p.get("again"):
        p.update(again=True, confirmation_id=key())
        return dict(p, error="Above ₹2,000. Confirm again with the new ID.")
    oid = key(10)
    u["orders"][oid] = dict(view_cart(), created=time.time(), order_id=oid)
    u.update(cart={}, pending=None)
    return track_order(oid)


@tool
def track_order(order_id: str) -> dict[str, object]:
    o = current.get()["orders"].get(order_id)
    if not o:
        return {"error": "Unknown order"}
    return dict(
        o,
        status=(
            "CANCELLED"
            if o.get("cancelled")
            else ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"][
                min(4, int((time.time() - o["created"]) / 30))
            ]
        ),
    )


@tool
def cancel_order(order_id: str) -> dict[str, object]:
    if track_order(order_id).get("status") not in ["PLACED", "ACCEPTED"]:
        return {"error": "Cannot cancel"}
    current.get()["orders"][order_id]["cancelled"] = True
    return track_order(order_id)
