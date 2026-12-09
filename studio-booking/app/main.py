"""HTTP API + static pages. Run: uvicorn app.main:create_app --factory --reload

Handlers are `async def` on purpose: they only do short SQLite calls, and running them on the
event loop keeps every request on one thread, so the shared connection and its transactions never interleave."""
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import services as s
from .db import connect
from .seed import ADMIN_PHONE, DEMO_CLIENT_PHONE, seed

ROOT = Path(__file__).resolve().parent.parent
DEMO_MODE = os.getenv("DEMO_MODE", "1") == "1"   # demo: login code is shown on the page, test accounts exist
DEMO_CODE = "1111"


def create_app(db_path: str | None = None, clock=datetime.now) -> FastAPI:
    app = FastAPI(title="Studio booking", docs_url="/api/docs", openapi_url="/api/openapi.json")
    conn = connect(db_path or os.getenv("DB_PATH", str(ROOT / "studio.db")))
    if DEMO_MODE:
        seed(conn, clock())
    app.state.conn = conn

    def now() -> datetime:
        return clock().replace(second=0, microsecond=0)

    @app.exception_handler(s.RuleError)
    async def rule_error(_: Request, exc: s.RuleError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    # ---------- auth ----------

    async def current_user(authorization: Annotated[str | None, Header()] = None):
        token = (authorization or "").removeprefix("Bearer ").strip()
        user = s.user_by_token(conn, token) if token else None
        if not user:
            raise HTTPException(401, "Увійдіть, щоб продовжити.")
        return user

    async def admin_user(user=Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(403, "Лише для адміністратора.")
        return user

    class PhoneIn(BaseModel):
        phone: str

    class CodeIn(BaseModel):
        phone: str
        code: str

    @app.post("/api/auth/request-code")
    async def request_code(body: PhoneIn):
        code = s.request_code(conn, body.phone, now(), fixed_code=DEMO_CODE if DEMO_MODE else None)
        # Production: send `code` by SMS or a Telegram bot here and never return it.
        return {"sent": True, "demo_code": code if DEMO_MODE else None}

    @app.post("/api/auth/verify")
    async def verify(body: CodeIn):
        token, user = s.verify_code(conn, body.phone, body.code, now())
        return {"token": token, "user": _user_out(user)}

    @app.post("/api/auth/demo/{who}")
    async def demo_login(who: str):
        if not DEMO_MODE or who not in ("admin", "client"):
            raise HTTPException(404)
        phone = ADMIN_PHONE if who == "admin" else DEMO_CLIENT_PHONE
        s.request_code(conn, phone, now(), fixed_code=DEMO_CODE)
        token, user = s.verify_code(conn, phone, DEMO_CODE, now())
        return {"token": token, "user": _user_out(user)}

    class ProfileIn(BaseModel):
        name: str = Field(min_length=2, max_length=60)

    @app.get("/api/me")
    async def me(user=Depends(current_user)):
        return _user_out(user)

    @app.patch("/api/me")
    async def update_me(body: ProfileIn, user=Depends(current_user)):
        conn.execute("UPDATE users SET name=? WHERE id=?", (body.name.strip(), user["id"]))
        return {"ok": True}

    # ---------- client ----------

    @app.get("/api/meta")
    async def meta():
        return {
            "halls": [dict(r) for r in conn.execute("SELECT * FROM halls ORDER BY id")],
            "coaches": [dict(r) for r in conn.execute("SELECT * FROM coaches ORDER BY name")],
            "directions": [dict(r) for r in conn.execute("SELECT * FROM directions ORDER BY id")],
            "pass_types": [dict(r) for r in conn.execute("SELECT * FROM pass_types WHERE active=1 ORDER BY price")],
            "cancel_window_hours": s.CANCEL_WINDOW_HOURS,
            "today": now().date().isoformat(),
            "now": s.ts(now()),
            "demo": DEMO_MODE,
        }

    @app.get("/api/schedule")
    async def schedule(start: date | None = None, days: int = 7, hall_id: int | None = None,
                 authorization: Annotated[str | None, Header()] = None):
        token = (authorization or "").removeprefix("Bearer ").strip()
        user = s.user_by_token(conn, token) if token else None
        start = start or now().date() - timedelta(days=now().weekday())
        return s.schedule(conn, start, max(1, min(days, 31)), user["id"] if user else None, hall_id)

    @app.post("/api/classes/{class_id}/book")
    async def book(class_id: int, user=Depends(current_user)):
        return {"booking_id": s.book(conn, user["id"], class_id, now())}

    @app.post("/api/bookings/{booking_id}/cancel")
    async def cancel(booking_id: int, user=Depends(current_user)):
        r = s.cancel_booking(conn, user["id"], booking_id, now())
        return {"status": r.status, "refunded": r.refunded}

    @app.get("/api/my")
    async def my(user=Depends(current_user)):
        return s.my_overview(conn, user["id"], now())

    # ---------- admin ----------

    class ClassIn(BaseModel):
        direction_id: int
        coach_id: int
        hall_id: int
        starts_at: datetime
        duration_min: int = 60
        capacity: int = 8

    @app.post("/api/admin/classes")
    async def create_class(body: ClassIn, _=Depends(admin_user)):
        if body.starts_at.replace(tzinfo=None) < now():
            raise s.RuleError("Не можна створити заняття в минулому.")
        cid = s.create_class(conn, body.direction_id, body.coach_id, body.hall_id,
                             body.starts_at.replace(tzinfo=None, second=0, microsecond=0),
                             body.duration_min, body.capacity)
        return {"id": cid}

    @app.post("/api/admin/classes/{class_id}/cancel")
    async def cancel_class(class_id: int, _=Depends(admin_user)):
        return {"refunded_bookings": s.cancel_class(conn, class_id, now())}

    @app.get("/api/admin/classes/{class_id}/roster")
    async def roster(class_id: int, _=Depends(admin_user)):
        return s.roster(conn, class_id)

    class AttendanceIn(BaseModel):
        attended: bool

    @app.post("/api/admin/bookings/{booking_id}/attendance")
    async def attendance(booking_id: int, body: AttendanceIn, _=Depends(admin_user)):
        s.mark_attendance(conn, booking_id, body.attended, now())
        return {"ok": True}

    @app.get("/api/admin/clients")
    async def clients(q: str = "", _=Depends(admin_user)):
        return s.clients(conn, now(), q)

    class ClientIn(BaseModel):
        phone: str
        name: str = Field(min_length=2, max_length=60)

    @app.post("/api/admin/clients")
    async def add_client(body: ClientIn, _=Depends(admin_user)):
        phone = s.normalize_phone(body.phone)
        if conn.execute("SELECT 1 FROM users WHERE phone=?", (phone,)).fetchone():
            raise s.RuleError("Клієнт із таким номером уже є.", 409)
        cur = conn.execute("INSERT INTO users(phone, name, role, created_at) VALUES (?,?,'client',?)",
                           (phone, body.name.strip(), s.ts(now())))
        return {"id": cur.lastrowid}

    class PassIn(BaseModel):
        pass_type_id: int
        starts_on: date | None = None
        note: str = ""

    @app.post("/api/admin/clients/{user_id}/passes")
    async def issue_pass(user_id: int, body: PassIn, _=Depends(admin_user)):
        pid = s.issue_pass(conn, user_id, body.pass_type_id, body.starts_on or now().date(), now(), body.note)
        return {"id": pid}

    @app.get("/api/admin/stats")
    async def stats(_=Depends(admin_user)):
        return s.stats(conn, now())

    # ---------- pages ----------

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "static" / "index.html")

    return app


def _user_out(u) -> dict:
    return {"id": u["id"], "phone": u["phone"], "name": u["name"], "role": u["role"]}

