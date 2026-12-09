"""Business rules of the studio. Every function takes the connection and `now`,
so the rules are easy to test with a fixed clock."""
import hashlib
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .db import transaction

CANCEL_WINDOW_HOURS = 3      # free cancellation until 3 h before the class
CODE_TTL_MINUTES = 10
CODE_MAX_ATTEMPTS = 5

ISO_MIN = "%Y-%m-%dT%H:%M"


class RuleError(Exception):
    """A request that breaks a studio rule. The message is shown to the user as is."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def ts(dt: datetime) -> str:
    return dt.strftime(ISO_MIN)


def parse_ts(s: str) -> datetime:
    return datetime.strptime(s[:16], ISO_MIN)


# ---------- phones and login codes ----------

def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10 and digits.startswith("0"):
        digits = "38" + digits
    if not re.fullmatch(r"380\d{9}", digits):
        raise RuleError("Введіть номер у форматі +380XXXXXXXXX")
    return "+" + digits


def _hash_code(phone: str, code: str) -> str:
    return hashlib.sha256(f"{phone}:{code}".encode()).hexdigest()


def request_code(conn: sqlite3.Connection, phone: str, now: datetime, fixed_code: str | None = None) -> str:
    """Creates a one-time login code. In production it is sent by SMS / Telegram;
    the demo returns it to the page (fixed_code)."""
    phone = normalize_phone(phone)
    code = fixed_code or f"{secrets.randbelow(10**4):04d}"
    conn.execute(
        "INSERT INTO login_codes(phone, code_hash, expires_at, attempts) VALUES (?,?,?,0) "
        "ON CONFLICT(phone) DO UPDATE SET code_hash=excluded.code_hash, expires_at=excluded.expires_at, attempts=0",
        (phone, _hash_code(phone, code), ts(now + timedelta(minutes=CODE_TTL_MINUTES))),
    )
    return code


def verify_code(conn: sqlite3.Connection, phone: str, code: str, now: datetime) -> tuple[str, sqlite3.Row]:
    phone = normalize_phone(phone)
    row = conn.execute("SELECT * FROM login_codes WHERE phone=?", (phone,)).fetchone()
    if not row or parse_ts(row["expires_at"]) < now:
        raise RuleError("Код застарів. Запросіть новий.", 401)
    if row["attempts"] >= CODE_MAX_ATTEMPTS:
        raise RuleError("Забагато спроб. Запросіть новий код.", 429)
    if not hmac.compare_digest(row["code_hash"], _hash_code(phone, (code or "").strip())):
        conn.execute("UPDATE login_codes SET attempts = attempts + 1 WHERE phone=?", (phone,))
        raise RuleError("Невірний код.", 401)
    conn.execute("DELETE FROM login_codes WHERE phone=?", (phone,))
    user = conn.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
    if not user:
        conn.execute("INSERT INTO users(phone, name, role, created_at) VALUES (?, '', 'client', ?)", (phone, ts(now)))
        user = conn.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
    token = secrets.token_urlsafe(24)
    conn.execute("INSERT INTO auth_tokens(token, user_id, created_at) VALUES (?,?,?)", (token, user["id"], ts(now)))
    return token, user


def user_by_token(conn: sqlite3.Connection, token: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT u.* FROM auth_tokens t JOIN users u ON u.id = t.user_id WHERE t.token=?", (token,)
    ).fetchone()


# ---------- passes ----------

def issue_pass(conn: sqlite3.Connection, user_id: int, pass_type_id: int, starts_on: date, now: datetime,
               note: str = "") -> int:
    pt = conn.execute("SELECT * FROM pass_types WHERE id=? AND active=1", (pass_type_id,)).fetchone()
    if not pt:
        raise RuleError("Такого абонемента немає.", 404)
    if not conn.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
        raise RuleError("Клієнта не знайдено.", 404)
    expires = starts_on + timedelta(days=pt["days_valid"] - 1)
    cur = conn.execute(
        "INSERT INTO passes(user_id, pass_type_id, visits_left, starts_on, expires_on, issued_at, note) "
        "VALUES (?,?,?,?,?,?,?)",
        (user_id, pass_type_id, pt["visits"], starts_on.isoformat(), expires.isoformat(), ts(now), note),
    )
    return cur.lastrowid


def usable_pass(conn: sqlite3.Connection, user_id: int, class_day: date) -> sqlite3.Row | None:
    """The pass that pays for a class on class_day: valid on that day, has visits left.
    If there are several, use the one that expires first, so nothing burns unused."""
    return conn.execute(
        "SELECT * FROM passes WHERE user_id=? AND starts_on<=? AND expires_on>=? "
        "AND (visits_left IS NULL OR visits_left>0) ORDER BY expires_on, id LIMIT 1",
        (user_id, class_day.isoformat(), class_day.isoformat()),
    ).fetchone()


def _refund(conn: sqlite3.Connection, pass_id: int | None) -> None:
    if pass_id is not None:
        conn.execute("UPDATE passes SET visits_left = visits_left + 1 WHERE id=? AND visits_left IS NOT NULL",
                     (pass_id,))


# ---------- bookings ----------

def book(conn: sqlite3.Connection, user_id: int, class_id: int, now: datetime) -> int:
    with transaction(conn):
        cls = conn.execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
        if not cls:
            raise RuleError("Заняття не знайдено.", 404)
        if cls["cancelled"]:
            raise RuleError("Це заняття скасоване.")
        start = parse_ts(cls["starts_at"])
        if start <= now:
            raise RuleError("Заняття вже почалося.")
        if conn.execute("SELECT 1 FROM bookings WHERE class_id=? AND user_id=? AND status='booked'",
                        (class_id, user_id)).fetchone():
            raise RuleError("Ви вже записані на це заняття.", 409)
        # Attendance can be marked 30 min before start, so attended / no_show rows still hold a spot.
        taken = conn.execute("SELECT COUNT(*) FROM bookings WHERE class_id=? AND status IN ('booked','attended','no_show')",
                             (class_id,)).fetchone()[0]
        if taken >= cls["capacity"]:
            raise RuleError("Вільних місць немає.", 409)
        p = usable_pass(conn, user_id, start.date())
        if not p:
            raise RuleError("Немає активного абонемента на дату заняття. Придбайте абонемент на рецепції.", 402)
        if p["visits_left"] is not None:
            conn.execute("UPDATE passes SET visits_left = visits_left - 1 WHERE id=?", (p["id"],))
        cur = conn.execute(
            "INSERT INTO bookings(class_id, user_id, pass_id, status, created_at, updated_at) "
            "VALUES (?,?,?,'booked',?,?)", (class_id, user_id, p["id"], ts(now), ts(now)))
        return cur.lastrowid


@dataclass
class CancelResult:
    status: str
    refunded: bool


def cancel_booking(conn: sqlite3.Connection, user_id: int, booking_id: int, now: datetime) -> CancelResult:
    with transaction(conn):
        b = conn.execute(
            "SELECT b.*, c.starts_at FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.id=? AND b.user_id=?",
            (booking_id, user_id)).fetchone()
        if not b or b["status"] != "booked":
            raise RuleError("Активний запис не знайдено.", 404)
        start = parse_ts(b["starts_at"])
        if start <= now:
            raise RuleError("Заняття вже почалося, скасувати запис не можна.")
        in_time = start - now >= timedelta(hours=CANCEL_WINDOW_HOURS)
        status = "cancelled" if in_time else "late_cancel"
        conn.execute("UPDATE bookings SET status=?, updated_at=? WHERE id=?", (status, ts(now), booking_id))
        if in_time:
            _refund(conn, b["pass_id"])
        return CancelResult(status, in_time)


def mark_attendance(conn: sqlite3.Connection, booking_id: int, attended: bool, now: datetime) -> None:
    with transaction(conn):
        b = conn.execute("SELECT b.*, c.starts_at FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.id=?",
                         (booking_id,)).fetchone()
        if not b or b["status"] not in ("booked", "attended", "no_show"):
            raise RuleError("Запис не знайдено.", 404)
        if parse_ts(b["starts_at"]) - timedelta(minutes=30) > now:
            raise RuleError("Відмічати відвідування можна з 30 хвилин до початку заняття.")
        conn.execute("UPDATE bookings SET status=?, updated_at=? WHERE id=?",
                     ("attended" if attended else "no_show", ts(now), booking_id))


def cancel_class(conn: sqlite3.Connection, class_id: int, now: datetime) -> int:
    """Studio cancels a class: every booked client gets the visit back."""
    with transaction(conn):
        cls = conn.execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
        if not cls:
            raise RuleError("Заняття не знайдено.", 404)
        if cls["cancelled"]:
            return 0
        rows = conn.execute("SELECT id, pass_id FROM bookings WHERE class_id=? AND status='booked'",
                            (class_id,)).fetchall()
        for r in rows:
            _refund(conn, r["pass_id"])
        conn.execute("UPDATE bookings SET status='class_cancelled', updated_at=? WHERE class_id=? AND status='booked'",
                     (ts(now), class_id))
        conn.execute("UPDATE classes SET cancelled=1 WHERE id=?", (class_id,))
        return len(rows)


def create_class(conn: sqlite3.Connection, direction_id: int, coach_id: int, hall_id: int, starts_at: datetime,
                 duration_min: int, capacity: int) -> int:
    if capacity < 1 or capacity > 100:
        raise RuleError("Кількість місць: від 1 до 100.")
    if duration_min < 15 or duration_min > 240:
        raise RuleError("Тривалість: від 15 до 240 хвилин.")
    end = starts_at + timedelta(minutes=duration_min)
    # Same hall or same coach must not be double-booked.
    for other in conn.execute(
            "SELECT * FROM classes WHERE cancelled=0 AND (hall_id=? OR coach_id=?) AND substr(starts_at,1,10)=?",
            (hall_id, coach_id, starts_at.date().isoformat())):
        o_start = parse_ts(other["starts_at"])
        o_end = o_start + timedelta(minutes=other["duration_min"])
        if starts_at < o_end and o_start < end:
            what = "Зал" if other["hall_id"] == hall_id else "Тренер"
            raise RuleError(f"{what} уже зайнятий о {o_start:%H:%M}–{o_end:%H:%M}.", 409)
    cur = conn.execute(
        "INSERT INTO classes(direction_id, coach_id, hall_id, starts_at, duration_min, capacity) VALUES (?,?,?,?,?,?)",
        (direction_id, coach_id, hall_id, ts(starts_at), duration_min, capacity))
    return cur.lastrowid


# ---------- read models for the pages ----------

CLASS_SELECT = """
SELECT c.id, c.starts_at, c.duration_min, c.capacity, c.cancelled,
       d.name AS direction, d.color, co.name AS coach, h.name AS hall,
       (SELECT COUNT(*) FROM bookings b WHERE b.class_id=c.id AND b.status IN ('booked','attended','no_show')) AS booked
FROM classes c
JOIN directions d ON d.id=c.direction_id
JOIN coaches co ON co.id=c.coach_id
JOIN halls h ON h.id=c.hall_id
"""


def schedule(conn: sqlite3.Connection, start: date, days: int, user_id: int | None = None,
             hall_id: int | None = None) -> list[dict]:
    sql = CLASS_SELECT + " WHERE c.starts_at >= ? AND c.starts_at < ?"
    args: list = [start.isoformat(), (start + timedelta(days=days)).isoformat()]
    if hall_id:
        sql += " AND c.hall_id=?"
        args.append(hall_id)
    out = [dict(r) for r in conn.execute(sql + " ORDER BY c.starts_at", args)]
    if user_id:
        mine = {r["class_id"]: r["id"] for r in conn.execute(
            "SELECT id, class_id FROM bookings WHERE user_id=? AND status='booked'", (user_id,))}
        for c in out:
            c["my_booking_id"] = mine.get(c["id"])
    return out


def my_overview(conn: sqlite3.Connection, user_id: int, now: datetime) -> dict:
    today = now.date().isoformat()
    passes = [dict(r) for r in conn.execute(
        "SELECT p.*, t.name, t.visits AS total_visits FROM passes p JOIN pass_types t ON t.id=p.pass_type_id "
        "WHERE p.user_id=? ORDER BY p.expires_on DESC", (user_id,))]
    for p in passes:
        p["active"] = p["expires_on"] >= today and (p["visits_left"] is None or p["visits_left"] > 0)
    bookings = [dict(r) for r in conn.execute(
        "SELECT b.id, b.status, c.id AS class_id, c.starts_at, c.duration_min, d.name AS direction, d.color, "
        "co.name AS coach, h.name AS hall FROM bookings b JOIN classes c ON c.id=b.class_id "
        "JOIN directions d ON d.id=c.direction_id JOIN coaches co ON co.id=c.coach_id JOIN halls h ON h.id=c.hall_id "
        "WHERE b.user_id=? ORDER BY c.starts_at DESC LIMIT 50", (user_id,))]
    now_s = ts(now)
    return {
        "passes": passes,
        "upcoming": sorted([b for b in bookings if b["status"] == "booked" and b["starts_at"] > now_s],
                           key=lambda b: b["starts_at"]),
        "history": [b for b in bookings if not (b["status"] == "booked" and b["starts_at"] > now_s)],
        "cancel_window_hours": CANCEL_WINDOW_HOURS,
    }


def roster(conn: sqlite3.Connection, class_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT b.id, b.status, u.name, u.phone, t.name AS pass_name, p.visits_left "
        "FROM bookings b JOIN users u ON u.id=b.user_id LEFT JOIN passes p ON p.id=b.pass_id "
        "LEFT JOIN pass_types t ON t.id=p.pass_type_id "
        "WHERE b.class_id=? AND b.status IN ('booked','attended','no_show','late_cancel') ORDER BY u.name",
        (class_id,))]


def clients(conn: sqlite3.Connection, now: datetime, q: str = "") -> list[dict]:
    today = now.date().isoformat()
    like = f"%{q.strip()}%"
    rows = [dict(r) for r in conn.execute(
        "SELECT u.id, u.name, u.phone, "
        " (SELECT MAX(c.starts_at) FROM bookings b JOIN classes c ON c.id=b.class_id "
        "  WHERE b.user_id=u.id AND b.status='attended') AS last_visit "
        "FROM users u WHERE u.role='client' AND (u.name LIKE ? OR u.phone LIKE ?) ORDER BY u.name",
        (like, like))]
    active: dict[int, dict] = {}
    for p in conn.execute(
            "SELECT p.user_id, t.name, p.visits_left, p.expires_on FROM passes p "
            "JOIN pass_types t ON t.id=p.pass_type_id WHERE p.expires_on>=? "
            "AND (p.visits_left IS NULL OR p.visits_left>0) ORDER BY p.expires_on DESC", (today,)):
        active[p["user_id"]] = dict(p)   # DESC order: the soonest-expiring pass wins
    for r in rows:
        r["active_pass"] = active.get(r["id"])
    return rows


def stats(conn: sqlite3.Connection, now: datetime) -> dict:
    today = now.date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=7)
    rows = conn.execute(
        "SELECT c.capacity, d.name AS direction, "
        " (SELECT COUNT(*) FROM bookings b WHERE b.class_id=c.id AND b.status IN ('booked','attended','no_show')) AS n "
        "FROM classes c JOIN directions d ON d.id=c.direction_id "
        "WHERE c.cancelled=0 AND c.starts_at>=? AND c.starts_at<?",
        (week_start.isoformat(), week_end.isoformat())).fetchall()
    seats = sum(r["capacity"] for r in rows)
    taken = sum(r["n"] for r in rows)
    by_dir: dict[str, list[int]] = {}
    for r in rows:
        s = by_dir.setdefault(r["direction"], [0, 0])
        s[0] += r["n"]
        s[1] += r["capacity"]
    att = conn.execute(
        "SELECT SUM(b.status='attended') AS a, SUM(b.status='no_show') AS ns, SUM(b.status='late_cancel') AS lc "
        "FROM bookings b JOIN classes c ON c.id=b.class_id WHERE c.starts_at>=? AND c.starts_at<?",
        ((today - timedelta(days=30)).isoformat(), ts(now))).fetchone()
    t = today.isoformat()
    soon = (today + timedelta(days=7)).isoformat()
    expiring = [dict(r) for r in conn.execute(
        "SELECT u.name, u.phone, t.name AS pass_name, p.expires_on, p.visits_left FROM passes p "
        "JOIN users u ON u.id=p.user_id JOIN pass_types t ON t.id=p.pass_type_id "
        "WHERE p.expires_on>=? AND p.expires_on<=? AND (p.visits_left IS NULL OR p.visits_left>0) "
        "ORDER BY p.expires_on", (t, soon))]
    return {
        "week_start": week_start.isoformat(),
        "classes_this_week": len(rows),
        "occupancy_pct": round(100 * taken / seats) if seats else 0,
        "bookings_this_week": taken,
        "active_passes": conn.execute(
            "SELECT COUNT(*) FROM passes WHERE expires_on>=? AND (visits_left IS NULL OR visits_left>0)",
            (t,)).fetchone()[0],
        "attended_30d": att["a"] or 0,
        "no_show_30d": att["ns"] or 0,
        "late_cancel_30d": att["lc"] or 0,
        "by_direction": sorted(
            [{"direction": k, "booked": v[0], "seats": v[1], "pct": round(100 * v[0] / v[1]) if v[1] else 0}
             for k, v in by_dir.items()], key=lambda x: -x["pct"]),
        "expiring_soon": expiring,
    }
