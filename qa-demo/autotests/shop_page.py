"""Page Object: усі селектори магазину в одному місці."""
import re


class ShopPage:
    def __init__(self, page, url):
        self.page, self.url = page, url

    def open(self):
        self.page.goto(self.url)
        return self

    def tab(self, name):
        self.page.click(f".tabs button:has-text('{name}')")

    # каталог
    def card(self, name):
        return self.page.locator(f".p:has(h3:text-is('{name}'))")

    def search(self, text):
        self.page.fill("#q", text)
        return self.page.locator(".p h3").all_inner_texts()

    def add(self, name):
        self.card(name).locator(".add").click()

    def price(self, name):
        return self._num(self.card(name).locator(".price").inner_text())

    # кошик
    def cart_count(self):
        return int(self.page.inner_text("#cartCnt"))

    def open_cart(self):
        self.page.click("#cartBtn")

    def total(self):
        return self._num(self.page.inner_text("#total"))

    # оформлення
    def fill_form(self, name="Оксана", surname="Тестова", phone="0671234567", city="Львів"):
        self.page.click("#toForm")
        self.page.fill("#fn", name)
        self.page.fill("#fs", surname)
        self.page.fill("#fp", phone)
        if city:
            self.page.select_option("#fc", city)
            self.page.select_option("#fw", index=1)

    def submit(self):
        self.page.click("#send")

    def accepted(self):
        return self.page.inner_text("#dTitle") == "Замовлення прийнято"

    def invalid_fields(self):
        return self.page.locator(".f.bad").evaluate_all("els => els.map(e => e.dataset.k)")

    # таблиця власника
    def order_row(self, number):
        return self.page.locator(f"#oTab tr[data-n='{number}']")

    def edit(self, row, field, value):
        cell = row.locator(f"[data-f={field}], [data-o={field}]")
        cell.select_option(value) if cell.evaluate("e => e.tagName") == "SELECT" else cell.fill(value)
        cell.dispatch_event("change")
        return cell.input_value()

    def product_row(self, product_id):
        return self.page.locator(f"#pTab tr[data-id='{product_id}']")

    @staticmethod
    def _num(text):
        return int(re.sub(r"\D", "", text))
