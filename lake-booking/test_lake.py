"""End-to-end tests for the lake booking demo. Usage: python test_lake.py URL OUTDIR"""
import sys, re, datetime, traceback
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
OUT = sys.argv[2] if len(sys.argv) > 2 else "."
results = []


def check(name, cond, info=""):
    results.append((name, bool(cond), info))


def counts(pg):
    return pg.evaluate("""()=>{const c={free:0,busy:0,hold:0};document.querySelectorAll('.pl').forEach(g=>{for(const k in c)if(g.classList.contains(k))c[k]++});return c}""")


def first_free(pg, prem=None):
    sel = ".pl.free" + (".prem" if prem else "") + ("" if prem is None or prem else ":not(.prem)")
    return int(pg.locator(sel).first.get_attribute("data-n"))


def click_place(pg, n):
    pg.locator(f'.pl[data-n="{n}"]').click(force=True)


def fill_guest(pg, name="Максим", phone="+380 50 123 45 67"):
    pg.fill("#gName", name); pg.fill("#gPhone", phone)


def stat(pg, sel):
    return int(re.sub(r"[^\d]", "", pg.inner_text(sel)) or 0)


def fresh(br, **kw):
    ctx = br.new_context(viewport=kw.pop("viewport", {"width": 1280, "height": 800}), **kw)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    return ctx, pg, errs


with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)

    # 1. load
    ctx, pg, errs = fresh(br)
    pg.goto(URL)
    check("42 вимостки на схемі", pg.locator(".pl").count() == 42)
    check("7 днів у стрічці", pg.locator(".day").count() == 7)
    check("перший день = сьогодні", pg.inner_text(".day.on b") == str(datetime.date.today().day), pg.inner_text(".day.on b"))
    for i in range(7):
        pg.click(f'.day[data-i="{i}"]')
        for per in ("day", "night", "full"):
            pg.click(f'#period button[data-p="{per}"]')
            c = counts(pg)
            if sum(c.values()) != 42:
                check(f"стани сумуються в 42 (день {i}, {per})", False, c)
    check("стани вимосток сумуються в 42 у всіх днях/періодах", True)

    # 2. busy place not selectable
    pg.click('.day[data-i="0"]'); pg.click('#period button[data-p="day"]')
    busy = pg.locator(".pl.busy").first
    if busy.count():
        busy.click(force=True)
        check("зайняту вимостку не можна обрати", pg.locator("#side .empty").count() == 1)

    # 3. price on select (regular and premium)
    pg.click('.day[data-i="2"]')
    n = first_free(pg, prem=False); click_place(pg, n)
    check("звичайна: ціна дня 400, передоплата 200", pg.inner_text("#pTotal") == "400 ₴" and pg.inner_text("#pPre") == "200 ₴", pg.inner_text("#pTotal"))
    check("обрана вимостка підсвічена", pg.locator(f'.pl.sel[data-n="{n}"]').count() == 1)
    if pg.locator(".pl.free.prem").count():
        np_ = first_free(pg, prem=True); click_place(pg, np_)
        check("преміум: 400 +25% = 500", pg.inner_text("#pTotal") == "500 ₴", pg.inner_text("#pTotal"))
    pg.click('#period button[data-p="full"]')
    n = first_free(pg, prem=False); click_place(pg, n)
    check("доба: 650", pg.inner_text("#pTotal") == "650 ₴")

    # 4. validation
    pg.click('#period button[data-p="day"]')
    n = first_free(pg, prem=False); click_place(pg, n)
    pg.click("#goPay")
    check("порожні поля: помилки, без оплати", pg.inner_text("#eName") != "" and pg.inner_text("#ePhone") != "" and not pg.is_visible("#payM .pay"))
    fill_guest(pg, "Ма", "123"); pg.click("#goPay")
    check("короткий номер відхилено", pg.inner_text("#ePhone") != "" and not pg.is_visible("#payM .pay"))

    # 5. full payment flow
    pg.click("#tAdmin"); booked0 = stat(pg, "#sBooked"); paid0 = stat(pg, "#sPaid"); pg.click("#tGuest")
    click_place(pg, n); fill_guest(pg); pg.click("#goPay")
    check("вікно оплати відкрилось", pg.is_visible("#payM .pay"))
    check("в оплаті правильна сума", "200 ₴" in pg.inner_text("#payInfo"), pg.inner_text("#payInfo"))
    check("таймер утримання 15 хв", re.match(r"1[45]:\d\d", pg.inner_text("#tmv") or "") is not None, pg.inner_text("#tmv"))
    check("кнопка оплати заблокована від подвійного натискання", pg.is_disabled("#goPay"))
    pg.keyboard.press("Escape")
    check("Escape закриває вікно оплати", not pg.is_visible("#payM .pay"))
    check("під час оплати не можна змінити день", (pg.click('.day[data-i="3"]') or pg.inner_text(".day.on b")) == pg.inner_text('.day[data-i="2"] b'))
    pg.click("#reopen")
    check("«Повернутися до оплати» відкриває вікно", pg.is_visible("#payM .pay"))
    pg.click("#payBtn")
    check("бронь підтверджена", "№%d" % n in pg.inner_text("#okMsg"))
    check("вимостка стала зайнятою (день)", pg.locator(f'.pl.busy[data-n="{n}"]').count() == 1)
    pg.click('#period button[data-p="night"]')
    night_state = pg.get_attribute(f'.pl[data-n="{n}"]', "class")
    pg.click('#period button[data-p="full"]')
    check("на добу вона теж зайнята", pg.locator(f'.pl.busy[data-n="{n}"]').count() == 1)
    pg.click('#period button[data-p="day"]')
    pg.click("#tAdmin")
    check("в журналі +1 бронь", stat(pg, "#sBooked") == booked0 + 1, (booked0, stat(pg, "#sBooked")))
    check("сума передоплат +200", stat(pg, "#sPaid") == paid0 + 200, (paid0, stat(pg, "#sPaid")))
    check("рядок гостя в журналі", pg.locator("#jr tr", has_text="Максим").count() == 1)

    # 6. admin actions
    row = pg.locator("#jr tr", has_text="Максим")
    row.locator('button[data-a="yes"]').click()
    check("«Приїхав» ставить статус", "підтвердив" in pg.locator("#jr tr", has_text="Максим").inner_text())
    pg.locator("#jr tr", has_text="Максим").locator('button[data-a="cancel"]').click()
    check("скасування прибирає бронь", pg.locator("#jr tr", has_text="Максим").count() == 0 and stat(pg, "#sBooked") == booked0)
    pg.click("#tGuest")
    check("після скасування вимостка вільна", pg.locator(f'.pl.free[data-n="{n}"]').count() == 1)

    # 7. cancel in modal
    click_place(pg, n); fill_guest(pg); pg.click("#goPay"); pg.click("#payCancel")
    check("«Скасувати бронювання» звільняє місце", pg.locator(f'.pl.free[data-n="{n}"]').count() == 1 and not pg.is_visible("#payM .pay"))

    # 8. XSS in name
    click_place(pg, n); fill_guest(pg, '<img src=x onerror="window.__x=1">'); pg.click("#goPay"); pg.click("#payBtn")
    pg.click("#tAdmin")
    check("ім'я гостя не виконується як код", pg.evaluate("window.__x") is None and pg.locator("#jr img").count() == 0)
    pg.click("#tGuest")

    # 9. settings
    pg.click("#tAdmin"); pg.fill("#cDay", "500"); pg.fill("#cPre", "30"); pg.click("#tGuest")
    n2 = first_free(pg, prem=False); click_place(pg, n2)
    check("нова ціна і % з налаштувань", pg.inner_text("#pTotal") == "500 ₴" and pg.inner_text("#pPre") == "150 ₴", (pg.inner_text("#pTotal"), pg.inner_text("#pPre")))
    pg.click("#tAdmin")
    paid_before = stat(pg, "#sPaid"); pg.fill("#cPre", "70")
    check("зміна % не переписує вже отримані передоплати", stat(pg, "#sPaid") == paid_before)
    pg.fill("#cDay", ""); pg.fill("#cPre", "-5")
    pg.click("#tGuest"); click_place(pg, n2)
    check("порожні/від'ємні значення без NaN", "NaN" not in pg.inner_text("#side"), pg.inner_text("#side"))
    pg.click("#tAdmin"); pg.fill("#cDay", "400"); pg.fill("#cPre", "0"); pg.click("#tGuest")
    click_place(pg, n2); fill_guest(pg, "Ігор"); pg.click("#goPay")
    check("передоплата 0%: бронь одразу без оплати", pg.locator("#okMsg").count() == 1 and not pg.is_visible("#payM .pay"))
    pg.click("#tAdmin"); pg.fill("#cPre", "50")

    # 10. weekend rule
    we = pg.evaluate("[...document.querySelectorAll('.day')].findIndex(d=>d.classList.contains('we'))")
    pg.check("#cWe"); pg.click("#tGuest")
    pg.click(f'.day[data-i="{we}"]'); pg.click('#period button[data-p="day"]')
    click_place(pg, first_free(pg))
    check("вихідні: тільки доба", pg.locator("#weMsg").count() == 1)
    pg.click('#period button[data-p="full"]')
    if pg.locator(".pl.free").count():
        click_place(pg, first_free(pg))
        check("вихідні: доба бронюється", pg.locator("#goPay").count() == 1)
    pg.click("#tAdmin"); pg.uncheck("#cWe"); pg.click("#tGuest")

    # 11. keyboard
    pg.click('.day[data-i="2"]'); pg.click('#period button[data-p="day"]')
    pg.locator(".pl.free").first.focus(); pg.keyboard.press("Enter")
    check("вибір з клавіатури (Enter)", pg.locator("#goPay").count() == 1)

    check("немає помилок у консолі", not errs, errs[:3])
    pg.screenshot(path=f"{OUT}/desktop.png")
    ctx.close()

    # 12. hold expiry with fake clock
    ctx, pg, errs = fresh(br)
    pg.clock.install()
    pg.goto(URL)
    pg.click("#tAdmin"); pg.fill("#cHold", "1"); pg.click("#tGuest")
    pg.click('.day[data-i="2"]')
    n = first_free(pg); click_place(pg, n); fill_guest(pg); pg.click("#goPay")
    check("місце в статусі «очікує оплати»", pg.locator(f'.pl.hold[data-n="{n}"]').count() == 1)
    pg.clock.run_for(61_000)
    check("без оплати місце звільняється автоматично", pg.locator(f'.pl.free[data-n="{n}"]').count() == 1 and "минув" in pg.inner_text("#side"), pg.inner_text("#side")[:80])
    check("вікно оплати закрилось після тайм-ауту", not pg.is_visible("#payM .pay"))
    check("тайм-аут без помилок у консолі", not errs, errs[:3])
    ctx.close()

    # 13. mobile
    ctx, pg, errs = fresh(br, viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg.goto(URL)
    ov = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check("мобільний: немає горизонтальної прокрутки", ov <= 0, ov)
    pg.click('.day[data-i="2"]')
    n = first_free(pg); pg.locator(f'.pl[data-n="{n}"]').tap(force=True)
    side = pg.locator("#side").bounding_box(); lake = pg.locator("#lake").bounding_box()
    check("мобільний: панель під схемою на всю ширину", side["y"] > lake["y"] + lake["height"] - 5 and side["width"] > 300, (side, lake))
    check("мобільний: вимостка ≥ 13 px (можна натиснути)", pg.locator(".pl rect").first.bounding_box()["width"] >= 13, pg.locator(".pl rect").first.bounding_box())
    pg.screenshot(path=f"{OUT}/mobile-map.png", full_page=True)
    fill_guest(pg); pg.locator("#goPay").tap()
    box = pg.locator("#payM .pay").bounding_box()
    check("мобільний: вікно оплати в межах екрана", box["x"] >= 0 and box["x"] + box["width"] <= 375, box)
    pg.screenshot(path=f"{OUT}/mobile-pay.png")
    pg.locator("#payBtn").tap()
    pg.locator("#tAdmin").tap()
    ov = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check("мобільний адмін: сторінка не ширша за екран", ov <= 0, ov)
    right = pg.evaluate("Math.max(...[...document.querySelectorAll('#vAdmin .card')].map(c=>c.getBoundingClientRect().right))")
    check("мобільний адмін: картки в межах екрана", right <= 376, right)
    pg.screenshot(path=f"{OUT}/mobile-admin.png", full_page=True)
    check("мобільний: без помилок у консолі", not errs, errs[:3])
    ctx.close()
    br.close()

ok = sum(r[1] for r in results)
for name, passed, info in results:
    print(("PASS " if passed else "FAIL ") + name + ("" if passed or info == "" else f"  -> {info}"))
print(f"\n{ok}/{len(results)} passed")
