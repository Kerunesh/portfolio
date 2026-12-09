"""Studio rules: booking, passes, cancellations, attendance, schedule conflicts, login codes."""
from datetime import date, datetime, timedelta

import pytest

from app import services as s
from app.db import connect

NOW = datetime(2026, 12, 9, 12, 0)


@pytest.fixture
def conn():
    c = connect(":memory:")
    c.execute("INSERT INTO halls(name) VALUES ('Зал 1'), ('Зал 2')")
    c.execute("INSERT INTO coaches(name) VALUES ('Анна'), ('Марія')")
    c.execute("INSERT INTO directions(name) VALUES ('Pole Dance')")
    c.execute("INSERT INTO pass_types(name, visits, days_valid, price) VALUES "
              "('4 заняття', 4, 30, 1200), ('Безлім', NULL, 30, 3600), ('Разове', 1, 7, 350)")
    for i, phone in enumerate(["+380000000101", "+380000000102", "+380000000103"], 1):
        c.execute("INSERT INTO users(id, phone, name, created_at) VALUES (?,?,?,?)", (i, phone, f"Клієнтка {i}", s.ts(NOW)))
    return c


def make_class(conn, start=NOW + timedelta(days=1), capacity=2, hall=1, coach=1, minutes=60):
    return s.create_class(conn, 1, coach, hall, start, minutes, capacity)


def visits_left(conn, pass_id):
    return conn.execute("SELECT visits_left FROM passes WHERE id=?", (pass_id,)).fetchone()[0]


def status(conn, booking_id):
    return conn.execute("SELECT status FROM bookings WHERE id=?", (booking_id,)).fetchone()[0]


# ---------- booking ----------

def test_booking_takes_one_visit(conn):
    p = s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    s.book(conn, 1, make_class(conn), NOW)
    assert visits_left(conn, p) == 3


def test_unlimited_pass_is_not_decremented(conn):
    p = s.issue_pass(conn, 1, 2, NOW.date(), NOW)
    s.book(conn, 1, make_class(conn), NOW)
    assert visits_left(conn, p) is None


def test_no_pass_no_booking(conn):
    with pytest.raises(s.RuleError) as e:
        s.book(conn, 1, make_class(conn), NOW)
    assert e.value.status == 402


def test_pass_must_be_valid_on_the_class_day(conn):
    s.issue_pass(conn, 1, 3, NOW.date(), NOW)          # single class, valid 7 days
    late_class = make_class(conn, start=NOW + timedelta(days=10))
    with pytest.raises(s.RuleError):
        s.book(conn, 1, late_class, NOW)


def test_pass_that_expires_first_is_used_first(conn):
    long_pass = s.issue_pass(conn, 1, 1, NOW.date(), NOW)                  # 30 days
    short_pass = s.issue_pass(conn, 1, 3, NOW.date(), NOW)                 # 7 days
    s.book(conn, 1, make_class(conn), NOW)
    assert visits_left(conn, short_pass) == 0
    assert visits_left(conn, long_pass) == 4


def test_capacity_is_enforced(conn):
    cid = make_class(conn, capacity=1)
    for uid in (1, 2):
        s.issue_pass(conn, uid, 1, NOW.date(), NOW)
    s.book(conn, 1, cid, NOW)
    with pytest.raises(s.RuleError) as e:
        s.book(conn, 2, cid, NOW)
    assert e.value.status == 409


def test_marked_attendance_still_holds_the_spot(conn):
    start = NOW + timedelta(minutes=20)
    cid = make_class(conn, start=start, capacity=1)
    for uid in (1, 2):
        s.issue_pass(conn, uid, 1, NOW.date(), NOW)
    bid = s.book(conn, 1, cid, NOW - timedelta(days=1))
    s.mark_attendance(conn, bid, True, NOW)          # 20 min before start
    with pytest.raises(s.RuleError) as e:
        s.book(conn, 2, cid, NOW)
    assert e.value.status == 409


def test_failed_booking_does_not_spend_a_visit(conn):
    cid = make_class(conn, capacity=1)
    s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    p2 = s.issue_pass(conn, 2, 1, NOW.date(), NOW)
    s.book(conn, 1, cid, NOW)
    with pytest.raises(s.RuleError):
        s.book(conn, 2, cid, NOW)
    assert visits_left(conn, p2) == 4


def test_cannot_book_twice(conn):
    cid = make_class(conn)
    s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    s.book(conn, 1, cid, NOW)
    with pytest.raises(s.RuleError):
        s.book(conn, 1, cid, NOW)


def test_cannot_book_started_or_cancelled_class(conn):
    s.issue_pass(conn, 1, 1, NOW.date() - timedelta(days=1), NOW)
    started = make_class(conn, start=NOW - timedelta(minutes=10))
    with pytest.raises(s.RuleError):
        s.book(conn, 1, started, NOW)
    cancelled = make_class(conn, start=NOW + timedelta(days=2))
    s.cancel_class(conn, cancelled, NOW)
    with pytest.raises(s.RuleError):
        s.book(conn, 1, cancelled, NOW)


# ---------- cancellation ----------

def test_cancel_in_time_returns_the_visit(conn):
    p = s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    bid = s.book(conn, 1, make_class(conn, start=NOW + timedelta(hours=5)), NOW)
    r = s.cancel_booking(conn, 1, bid, NOW)
    assert (r.status, r.refunded) == ("cancelled", True)
    assert visits_left(conn, p) == 4


def test_late_cancel_keeps_the_visit_spent(conn):
    p = s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    bid = s.book(conn, 1, make_class(conn, start=NOW + timedelta(hours=2)), NOW)
    r = s.cancel_booking(conn, 1, bid, NOW)
    assert (r.status, r.refunded) == ("late_cancel", False)
    assert visits_left(conn, p) == 3


def test_exactly_at_the_window_is_still_free(conn):
    s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    bid = s.book(conn, 1, make_class(conn, start=NOW + timedelta(hours=s.CANCEL_WINDOW_HOURS)), NOW)
    assert s.cancel_booking(conn, 1, bid, NOW).refunded


def test_rebook_after_cancel(conn):
    p = s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    cid = make_class(conn)
    bid = s.book(conn, 1, cid, NOW)
    s.cancel_booking(conn, 1, bid, NOW)
    s.book(conn, 1, cid, NOW)
    assert visits_left(conn, p) == 3


def test_cannot_cancel_someone_elses_booking(conn):
    s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    bid = s.book(conn, 1, make_class(conn), NOW)
    with pytest.raises(s.RuleError):
        s.cancel_booking(conn, 2, bid, NOW)


def test_studio_cancels_class_and_refunds_everyone(conn):
    cid = make_class(conn)
    passes = [s.issue_pass(conn, uid, 1, NOW.date(), NOW) for uid in (1, 2)]
    bookings = [s.book(conn, uid, cid, NOW) for uid in (1, 2)]
    assert s.cancel_class(conn, cid, NOW) == 2
    assert all(visits_left(conn, p) == 4 for p in passes)
    assert all(status(conn, b) == "class_cancelled" for b in bookings)
    assert s.cancel_class(conn, cid, NOW) == 0        # second time: nothing to refund


# ---------- attendance ----------

def test_attendance_only_close_to_start(conn):
    s.issue_pass(conn, 1, 1, NOW.date(), NOW)
    start = NOW + timedelta(days=1)
    bid = s.book(conn, 1, make_class(conn, start=start), NOW)
    with pytest.raises(s.RuleError):
        s.mark_attendance(conn, bid, True, NOW)
    s.mark_attendance(conn, bid, True, start - timedelta(minutes=10))
    assert status(conn, bid) == "attended"
    s.mark_attendance(conn, bid, False, start)       # admin can fix a mistake
    assert status(conn, bid) == "no_show"


# ---------- schedule ----------

def test_hall_and_coach_cannot_be_double_booked(conn):
    start = NOW + timedelta(days=1)
    make_class(conn, start=start, hall=1, coach=1)
    with pytest.raises(s.RuleError, match="Зал"):
        make_class(conn, start=start + timedelta(minutes=30), hall=1, coach=2)
    with pytest.raises(s.RuleError, match="Тренер"):
        make_class(conn, start=start + timedelta(minutes=30), hall=2, coach=1)
    make_class(conn, start=start + timedelta(minutes=60), hall=1, coach=1)   # back-to-back is fine


def test_cancelled_class_frees_the_hall(conn):
    start = NOW + timedelta(days=1)
    cid = make_class(conn, start=start)
    s.cancel_class(conn, cid, NOW)
    make_class(conn, start=start)


# ---------- login codes ----------

@pytest.mark.parametrize("raw", ["+380 50 123 45 67", "0501234567", "380501234567", "+38 (050) 123-45-67"])
def test_phone_formats(raw):
    assert s.normalize_phone(raw) == "+380501234567"


@pytest.mark.parametrize("raw", ["", "12345", "+48501234567", "+3805012345678"])
def test_bad_phones(raw):
    with pytest.raises(s.RuleError):
        s.normalize_phone(raw)


def test_code_login_creates_client_once(conn):
    s.request_code(conn, "0501234567", NOW, fixed_code="4321")
    token, user = s.verify_code(conn, "+380501234567", "4321", NOW)
    assert user["role"] == "client" and s.user_by_token(conn, token)["id"] == user["id"]
    s.request_code(conn, "0501234567", NOW, fixed_code="1111")
    _, again = s.verify_code(conn, "0501234567", "1111", NOW)
    assert again["id"] == user["id"]


def test_code_is_single_use_and_expires(conn):
    s.request_code(conn, "0501234567", NOW, fixed_code="4321")
    s.verify_code(conn, "0501234567", "4321", NOW)
    with pytest.raises(s.RuleError):
        s.verify_code(conn, "0501234567", "4321", NOW)
    s.request_code(conn, "0501234567", NOW, fixed_code="4321")
    with pytest.raises(s.RuleError):
        s.verify_code(conn, "0501234567", "4321", NOW + timedelta(minutes=s.CODE_TTL_MINUTES + 1))


def test_code_attempts_are_limited(conn):
    s.request_code(conn, "0501234567", NOW, fixed_code="4321")
    for _ in range(s.CODE_MAX_ATTEMPTS):
        with pytest.raises(s.RuleError):
            s.verify_code(conn, "0501234567", "0000", NOW)
    with pytest.raises(s.RuleError) as e:
        s.verify_code(conn, "0501234567", "4321", NOW)     # right code, but too late
    assert e.value.status == 429


def test_code_is_not_stored_in_plain_text(conn):
    s.request_code(conn, "0501234567", NOW, fixed_code="4321")
    stored = conn.execute("SELECT code_hash FROM login_codes").fetchone()[0]
    assert "4321" not in stored
