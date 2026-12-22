"""Номер у назві тесту = номер тест-кейса в таблиці manual/qa-shop.xlsx.

Відомі дефекти позначені xfail із номером баг-репорту. xfail_strict увімкнено:
коли дефект виправлять, тест «впаде» і нагадає зняти позначку.
"""
import pytest

from shop_page import ShopPage

HONEY = "Мед гречаний"  # 185 грн


def bug(number, text):
    return pytest.mark.xfail(reason=f"{number}: {text}", raises=AssertionError)


# ---------- каталог ----------
def test_tc01_search_ignores_case_and_spaces(shop):
    assert shop.search("  МЕД ") == shop.search("мед") != []


def test_tc02_search_without_results_shows_hint(shop):
    assert shop.search("ззззз") == []
    assert "Нічого не знайдено" in shop.page.inner_text("#grid")


@pytest.mark.parametrize("apostrophe", [
    "ʼ",
    pytest.param("'", marks=bug("BUG-02", "звичайний апостроф не знаходить товар")),
    pytest.param("’", marks=bug("BUG-02", "апостроф із телефона не знаходить товар")),
])
def test_tc03_search_with_any_apostrophe(shop, apostrophe):
    assert shop.search(f"трав{apostrophe}яний") == ["Чай травʼяний"]


def test_tc04_out_of_stock_cannot_be_added(shop):
    assert shop.card("Макарони домашні").locator("button").is_disabled()


# ---------- кошик ----------
def test_tc05_total_includes_delivery(shop):
    shop.add(HONEY)
    shop.add("Хліб житній")
    shop.open_cart()
    assert shop.total() == 185 + 52 + 80


@pytest.mark.parametrize("price, total", [(1499, 1579), (1500, 1500), (1501, 1501)])
def test_tc06_free_delivery_boundary(shop, price, total):
    shop.tab("Таблиця власника")
    shop.edit(shop.product_row(11), "price", str(price))
    shop.tab("Магазин")
    shop.add(HONEY)
    shop.open_cart()
    assert shop.total() == total


def test_tc07_cart_survives_reload(shop):
    shop.add(HONEY)
    shop.page.reload()
    assert shop.cart_count() == 1


# ---------- оформлення ----------
def test_tc08_order_reaches_owner(shop):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form()
    shop.submit()
    assert shop.accepted() and shop.cart_count() == 0
    shop.page.click("#toOwner")
    row = shop.order_row(1003).inner_text()
    assert all(x in row for x in ("Оксана Тестова", "+380671234567", "Львів", "Мед гречаний ×1", "265 грн"))


def test_tc09_empty_form_marks_every_field(shop):
    shop.add(HONEY)
    shop.open_cart()
    shop.page.click("#toForm")
    shop.submit()
    assert shop.invalid_fields() == ["name", "sur", "phone", "city", "np"]


@pytest.mark.parametrize("phone, ok", [
    ("0671234567", True), ("+380671234567", True), ("067 123-45-67", True),
    ("067123456", False), ("06712345678", False), ("телефон", False),
    pytest.param("0000000000", False, marks=bug("BUG-03", "номер із самих нулів приймається")),
])
def test_tc10_phone_validation(shop, phone, ok):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form(phone=phone)
    shop.submit()
    assert shop.accepted() is ok


@pytest.mark.parametrize("name", [
    "   ",
    pytest.param("12", marks=bug("BUG-05", "ім'я з самих цифр приймається")),
])
def test_tc11_invalid_name_is_rejected(shop, name):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form(name=name)
    shop.submit()
    assert not shop.accepted()


@bug("BUG-07", "на неправильне ім'я сайт пише «Вкажіть ім'я», ніби поле порожнє")
def test_tc11_error_text_explains_wrong_name(shop):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form(name="12")
    shop.submit()
    assert not shop.accepted(), "ім'я «12» прийнято, підказки немає"
    assert "літери" in shop.page.inner_text("[data-k=name] .err")


@bug("BUG-08", "нецензурне слово в імені приймається")
@pytest.mark.parametrize("name", ["Хуй", "Xуй", "Сука"])
def test_tc11_rude_name_is_rejected(shop, name):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form(name=name)
    shop.submit()
    assert not shop.accepted()


@pytest.mark.parametrize("name", ["Хуан", "Сукач", "Бляшко", "Мар'яна"])
def test_tc11_normal_name_is_accepted(shop, name):
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form(name=name)
    shop.submit()
    assert shop.accepted()


# ---------- таблиця власника ----------
def test_tc12_price_change_is_visible_in_shop(shop):
    shop.tab("Таблиця власника")
    shop.edit(shop.product_row(11), "price", "199")
    shop.tab("Магазин")
    assert shop.price(HONEY) == 199


@pytest.mark.parametrize("value", ["0", "-5", ""])
def test_tc13_wrong_price_is_rejected(shop, value):
    shop.tab("Таблиця власника")
    assert shop.edit(shop.product_row(11), "price", value) == "185"


@bug("BUG-04", "у таблиці 45.6, на сайті 46")
def test_tc14_fractional_price_is_the_same_everywhere(shop):
    shop.tab("Таблиця власника")
    in_table = shop.edit(shop.product_row(11), "price", "45.6")
    shop.tab("Магазин")
    assert float(in_table) == shop.price(HONEY)


@pytest.mark.parametrize("ttn, saved", [("20450000999999", "20450000999999"), ("123", ""), ("204500009999990", "")])
def test_tc15_ttn_has_14_digits(shop, ttn, saved):
    shop.tab("Таблиця власника")
    assert shop.edit(shop.order_row(1002), "ttn", ttn) == saved


@bug("BUG-01", "друга вкладка затирає нове замовлення")
def test_tc16_order_is_not_lost_with_two_tabs(shop, context):
    second = ShopPage(context.new_page(), shop.url).open()
    shop.add(HONEY)
    shop.open_cart()
    shop.fill_form()
    shop.submit()
    if not shop.accepted():
        pytest.fail("замовлення не оформилось, передумова не виконана")
    second.add("Морква")
    shop.page.reload()
    assert shop.order_row(1003).count() == 1


# ---------- безпека, доступність, телефон ----------
def test_tc17_html_in_product_name_is_not_executed(shop):
    shop.tab("Таблиця власника")
    shop.edit(shop.product_row(2), "name", "<img src=x onerror=window.hacked=1>Сир")
    shop.tab("Магазин")
    shop.page.wait_for_timeout(300)
    assert shop.page.evaluate("window.hacked") is None


def test_tc18_escape_closes_cart(shop):
    shop.open_cart()
    shop.page.keyboard.press("Escape")
    assert shop.page.locator("#drawer.on").count() == 0


@bug("BUG-06", "фокус лишається під кошиком")
def test_tc19_focus_moves_into_cart(shop):
    shop.open_cart()
    assert shop.page.evaluate("document.getElementById('drawer').contains(document.activeElement)")


def test_tc20_phone_has_no_horizontal_scroll(phone_shop):
    for tab in ("Магазин", "Таблиця власника"):
        phone_shop.tab(tab)
        assert phone_shop.page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab
