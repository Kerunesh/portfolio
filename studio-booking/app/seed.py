"""Demo data for a fictional studio. All names and phone numbers are made up."""
import random
import sqlite3
from datetime import date, datetime, time, timedelta

from . import services as s

ADMIN_PHONE = "+380000000001"
DEMO_CLIENT_PHONE = "+380000000002"

HALLS = ["Зал 1 · Поділ", "Зал 2 · Позняки"]
COACHES = ["Анна Ковальчук", "Марія Литвин", "Олена Гордієнко", "Дарина Савчук"]
DIRECTIONS = [
    ("Pole Dance · початківці", "#a855f7"),
    ("Pole Dance · середній", "#7c3aed"),
    ("Exotic Pole", "#e11d48"),
    ("Stretching", "#0ea5e9"),
    ("Aerial Hoop", "#f59e0b"),
    ("Choreo", "#10b981"),
]
PASS_TYPES = [  # name, visits (None = unlimited), days, price UAH
    ("Разове заняття", 1, 7, 350),
    ("4 заняття · 30 днів", 4, 30, 1200),
    ("8 занять · 30 днів", 8, 30, 2100),
    ("12 занять · 45 днів", 12, 45, 2900),
    ("Безлім · 30 днів", None, 30, 3600),
]
CLIENTS = [
    "Вікторія Мельник", "Катерина Бондар", "Софія Ткаченко", "Юлія Кравець", "Ірина Олійник",
    "Аліна Шевчук", "Наталія Поліщук", "Тетяна Ковал", "Ольга Лисенко", "Діана Марченко",
    "Христина Руденко", "Валерія Мороз", "Анастасія Павленко", "Ярослава Кушнір", "Марта Зінченко",
    "Поліна Гнатюк", "Злата Ничипорук", "Олександра Демченко",
]
# weekday -> list of (HH:MM, direction idx, coach idx, hall idx, capacity)
WEEK_TEMPLATE = {
    0: [("10:00", 3, 2, 0, 12), ("18:00", 0, 0, 0, 8), ("19:15", 2, 1, 0, 8), ("19:00", 5, 3, 1, 14)],
    1: [("18:30", 1, 0, 0, 8), ("19:00", 4, 3, 1, 6), ("20:00", 3, 2, 0, 12)],
    2: [("10:00", 0, 1, 1, 8), ("18:00", 0, 0, 0, 8), ("19:15", 2, 1, 0, 8), ("19:30", 3, 2, 1, 12)],
    3: [("18:30", 1, 0, 0, 8), ("19:00", 4, 3, 1, 6), ("20:00", 5, 3, 0, 14)],
    4: [("18:00", 0, 1, 0, 8), ("19:15", 2, 1, 0, 8), ("19:00", 3, 2, 1, 12)],
    5: [("11:00", 0, 0, 0, 8), ("12:30", 2, 1, 0, 8), ("12:00", 4, 3, 1, 6)],
    6: [("12:00", 3, 2, 1, 12)],
}


def seed(conn: sqlite3.Connection, now: datetime, rnd_seed: int = 7) -> None:
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    rnd = random.Random(rnd_seed)
    created = s.ts(now - timedelta(days=60))
    conn.executemany("INSERT INTO halls(name) VALUES (?)", [(h,) for h in HALLS])
    conn.executemany("INSERT INTO coaches(name) VALUES (?)", [(c,) for c in COACHES])
    conn.executemany("INSERT INTO directions(name, color) VALUES (?,?)", DIRECTIONS)
    conn.executemany("INSERT INTO pass_types(name, visits, days_valid, price) VALUES (?,?,?,?)", PASS_TYPES)
    conn.execute("INSERT INTO users(phone, name, role, created_at) VALUES (?,?, 'admin', ?)",
                 (ADMIN_PHONE, "Адміністратор студії", created))
    conn.execute("INSERT INTO users(phone, name, role, created_at) VALUES (?,?, 'client', ?)",
                 (DEMO_CLIENT_PHONE, "Демо Клієнтка", created))
    for i, name in enumerate(CLIENTS):
        conn.execute("INSERT INTO users(phone, name, role, created_at) VALUES (?,?, 'client', ?)",
                     (f"+380000001{i:03d}", name, created))
    client_ids = [r[0] for r in conn.execute("SELECT id FROM users WHERE role='client' ORDER BY id")]

    # Passes: most clients have an active pass, a few expire soon, a few have none.
    today = now.date()
    for i, uid in enumerate(client_ids):
        if i in (5, 11):
            continue
        pt = rnd.choice([2, 3, 3, 4, 5])
        start = today - timedelta(days=rnd.randint(2, 26))
        if i in (3, 8, 14):  # expires within a week
            start = today - timedelta(days=25)
            pt = 3
        s.issue_pass(conn, uid, pt, start, now - timedelta(days=1))
    # The demo client: 8 classes, started 10 days ago.
    conn.execute("DELETE FROM passes WHERE user_id=?", (client_ids[0],))
    s.issue_pass(conn, client_ids[0], 3, today - timedelta(days=10), now - timedelta(days=10))

    # Classes: last week, this week and next week.
    week_start = today - timedelta(days=today.weekday())
    for w in (-1, 0, 1):
        for wd, items in WEEK_TEMPLATE.items():
            day = week_start + timedelta(days=7 * w + wd)
            for hhmm, d, c, h, cap in items:
                start = datetime.combine(day, time.fromisoformat(hhmm))
                s.create_class(conn, d + 1, c + 1, h + 1, start, 60 if d != 3 else 75, cap)

    # Bookings: book through the real rules with a clock set a day before each class.
    classes = conn.execute("SELECT id, starts_at, capacity FROM classes ORDER BY starts_at").fetchall()
    for cls in classes:
        start = s.parse_ts(cls["starts_at"])
        if start > now + timedelta(days=4):   # far future: only a few early bookings
            want = rnd.randint(1, max(1, cls["capacity"] // 3))
        else:
            want = rnd.randint(int(cls["capacity"] * 0.55), cls["capacity"])
        for uid in rnd.sample(client_ids[1:], k=min(want, len(client_ids) - 1)):
            booked_at = start - timedelta(days=1)
            try:
                s.book(conn, uid, cls["id"], booked_at)
            except s.RuleError as e:
                if e.status == 402 and rnd.random() < 0.7:   # pass used up -> client renews it
                    s.issue_pass(conn, uid, rnd.choice([3, 4, 5]), booked_at.date(), booked_at, "продовження")
                    s.book(conn, uid, cls["id"], booked_at)
        if start < now:
            for b in conn.execute("SELECT id FROM bookings WHERE class_id=? AND status='booked'", (cls["id"],)):
                s.mark_attendance(conn, b["id"], rnd.random() > 0.08, start)

    # A few passes that expire this week, so the admin sees who to remind.
    for uid in (client_ids[4], client_ids[9], client_ids[15]):
        s.issue_pass(conn, uid, 5, today - timedelta(days=rnd.randint(24, 28)), now - timedelta(days=25))

    # Demo client: two past visits and two upcoming bookings (evening classes).
    me = client_ids[0]
    evening = [c for c in classes if s.parse_ts(c["starts_at"]).hour >= 18]
    past = [c for c in evening if now - timedelta(days=6) <= s.parse_ts(c["starts_at"]) < now][-2:]
    future = [c for c in evening if now + timedelta(hours=5) < s.parse_ts(c["starts_at"])]
    upcoming = 0
    for cls in past + future:
        start = s.parse_ts(cls["starts_at"])
        if start > now and upcoming >= 2:
            break
        try:
            bid = s.book(conn, me, cls["id"], min(now, start - timedelta(days=1)))
        except s.RuleError:
            continue
        if start < now:
            s.mark_attendance(conn, bid, True, start)
        else:
            upcoming += 1
