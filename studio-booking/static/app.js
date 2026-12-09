// Lumen Dance Studio — client & admin UI. Vanilla JS, no build step.
"use strict";

const state = { token: localStorage.getItem("token"), user: null, meta: null, tab: null, weekStart: null, hall: 0 };
const $ = (s) => document.querySelector(s);
const view = $("#view");

// Small DOM helper: h("div.cls", {onclick}, child, "text")
function h(tag, attrs, ...kids) {
  const [name, ...cls] = tag.split(".");
  const el = document.createElement(name || "div");
  if (cls.length) el.className = cls.join(" ");
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) el.append(k instanceof Node ? k : String(k));
  return el;
}

async function api(path, opts = {}) {
  const res = await fetch("/api" + path, {
    method: opts.method || "GET",
    headers: { "Content-Type": "application/json", ...(state.token ? { Authorization: "Bearer " + state.token } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && state.user) { logout(); }
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Перевірте введені дані.");
  return data;
}

function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => (t.hidden = true), 3200);
}

async function run(fn, okMsg) {
  try { await fn(); if (okMsg) toast(okMsg); } catch (e) { toast(e.message, true); }
}

// ---------- dates ----------
const DAY = 864e5;
const iso = (d) => d.toISOString().slice(0, 10);
const parseDay = (s) => new Date(s + "T00:00:00Z");
const timeOf = (s) => s.slice(11, 16);
const dayLabel = (s) => new Intl.DateTimeFormat("uk-UA", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(parseDay(s.slice(0, 10)));
const longDate = (s) => new Intl.DateTimeFormat("uk-UA", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(parseDay(s.slice(0, 10)));
const fmtDate = (s) => new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "long", timeZone: "UTC" }).format(parseDay(s));
function mondayOf(dayIso) { const d = parseDay(dayIso); return iso(new Date(d - ((d.getUTCDay() + 6) % 7) * DAY)); }
const addDays = (dayIso, n) => iso(new Date(parseDay(dayIso).getTime() + n * DAY));

const STATUS = {
  booked: "Записані", cancelled: "Скасовано", late_cancel: "Пізнє скасування", attended: "Відвідано",
  no_show: "Не прийшли", class_cancelled: "Заняття скасовано студією",
};

// ---------- auth ----------
function logout() { localStorage.removeItem("token"); state.token = null; state.user = null; render(); }

function loginView() {
  let phone = "+380", step = "phone", hint = "";
  const box = h("div.login");
  const draw = () => {
    box.replaceChildren(h("div.panel",
      {},
      h("h1", {}, "Вхід"),
      h("p.sub", {}, "Запис на заняття, ваш абонемент і історія відвідувань."),
      step === "phone"
        ? h("form", { onsubmit: async (e) => { e.preventDefault(); phone = e.target.phone.value;
            await run(async () => { const r = await api("/auth/request-code", { method: "POST", body: { phone } });
              hint = r.demo_code ? `Демо-режим: код ${r.demo_code}. У робочій версії код приходить у SMS або Telegram.` : "Код надіслано.";
              step = "code"; draw(); }); } },
            h("div.field", {}, h("label", { for: "phone" }, "Номер телефону"),
              h("input", { id: "phone", name: "phone", value: phone, inputmode: "tel", autocomplete: "tel", required: true })),
            h("button.btn.primary", { type: "submit", style: "width:100%" }, "Отримати код"))
        : h("form", { onsubmit: async (e) => { e.preventDefault();
            await run(async () => { const r = await api("/auth/verify", { method: "POST", body: { phone, code: e.target.code.value } });
              await signedIn(r); }); } },
            h("p.small.muted", {}, hint),
            h("div.field", {}, h("label", { for: "code" }, "Код із повідомлення"),
              h("input", { id: "code", name: "code", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 6, required: true, autofocus: true })),
            h("div.row", {}, h("button.btn.ghost", { type: "button", onclick: () => { step = "phone"; draw(); } }, "← Інший номер"),
              h("span.spacer"), h("button.btn.primary", { type: "submit" }, "Увійти"))),
      state.meta?.demo && h("div.demo-box", {},
        h("p.small.muted", {}, "Демо-доступ без коду:"),
        h("div.row", {},
          h("button.btn", { onclick: () => demo("client") }, "Увійти як клієнтка"),
          h("button.btn", { onclick: () => demo("admin") }, "Увійти як адміністратор")))));
  };
  draw();
  return box;
}

async function demo(who) { await run(async () => await signedIn(await api("/auth/demo/" + who, { method: "POST" }))); }

function signedIn(r) {
  state.token = r.token; state.user = r.user; localStorage.setItem("token", r.token);
  state.tab = null; return render();
}

// ---------- layout ----------
const TABS = {
  client: [["schedule", "Розклад"], ["my", "Мої записи"], ["pass", "Абонемент"]],
  admin: [["schedule", "Розклад"], ["clients", "Клієнти"], ["stats", "Статистика"]],
};

function renderChrome() {
  const tabs = $("#tabs"), who = $("#who");
  if (!state.user) { tabs.hidden = who.hidden = true; return; }
  const list = TABS[state.user.role];
  state.tab = state.tab || list[0][0];
  tabs.replaceChildren(...list.map(([id, label]) =>
    h("button" + (state.tab === id ? ".on" : ""), { onclick: () => { state.tab = id; render(); } }, label)));
  who.replaceChildren(...[
    state.user.role === "admin" && h("span.chip-role", {}, "адмін"),
    h("b", {}, state.user.name || state.user.phone),
    h("button.btn.sm.ghost", { onclick: logout }, "Вийти")].filter(Boolean));
  tabs.hidden = who.hidden = false;
}

async function render() {
  if (!state.meta) state.meta = await api("/meta");
  if (state.token && !state.user) {
    try { state.user = await api("/me"); } catch { state.token = null; localStorage.removeItem("token"); }
  }
  renderChrome();
  if (!state.user) { view.replaceChildren(loginView()); return; }
  const pages = { schedule: scheduleView, my: myView, pass: passView, clients: clientsView, stats: statsView };
  const seq = ++render.seq;   // only the latest render may write to the page
  let page;
  try { page = await pages[state.tab](); } catch (e) { page = h("p.err", {}, e.message); }
  if (seq === render.seq) view.replaceChildren(page);
}

render.seq = 0;

// ---------- schedule (client + admin) ----------
async function scheduleView() {
  const admin = state.user.role === "admin";
  state.weekStart = state.weekStart || mondayOf(state.meta.today);
  const classes = await api(`/schedule?start=${state.weekStart}&days=7` + (state.hall ? `&hall_id=${state.hall}` : ""));
  const nowS = (await api("/meta")).now;
  const days = [...Array(7)].map((_, i) => addDays(state.weekStart, i));
  const end = addDays(state.weekStart, 6);

  const toolbar = h("div.toolbar", {},
    h("button.btn", { onclick: () => { state.weekStart = addDays(state.weekStart, -7); render(); } }, "←"),
    h("span.week-label", {}, `${fmtDate(state.weekStart)} — ${fmtDate(end)}`),
    h("button.btn", { onclick: () => { state.weekStart = addDays(state.weekStart, 7); render(); } }, "→"),
    h("button.btn.ghost", { onclick: () => { state.weekStart = null; render(); } }, "Цей тиждень"),
    h("span.spacer"),
    h("div.chips", {}, [{ id: 0, name: "Усі зали" }, ...state.meta.halls].map((hl) =>
      h("button" + (state.hall === hl.id ? ".on" : ""), { onclick: () => { state.hall = hl.id; render(); } }, hl.name))),
    admin && h("button.btn.primary", { onclick: () => newClassForm() }, "+ Заняття"));

  const grid = h("div.week", {}, days.map((d) => {
    const items = classes.filter((c) => c.starts_at.startsWith(d));
    return h("div.day" + (d === state.meta.today ? ".today" : ""), {},
      h("h3", {}, dayLabel(d) + (d === state.meta.today ? " · сьогодні" : "")),
      items.length ? items.map((c) => classCard(c, nowS, admin)) : h("p.small.muted", {}, "—"));
  }));

  return h("div", {},
    h("h1", {}, admin ? "Розклад студії" : "Розклад занять"),
    h("p.sub", {}, admin
      ? "Натисніть на заняття, щоб відкрити список записаних і відмітити відвідування."
      : `Запис списує 1 заняття з абонемента. Безкоштовне скасування — не пізніше ніж за ${state.meta.cancel_window_hours} год до початку.`),
    toolbar, grid);
}

function classCard(c, nowS, admin) {
  const past = c.starts_at <= nowS;
  const free = c.capacity - c.booked;
  const spotsCls = free <= 0 ? ".full" : free <= 2 ? ".low" : "";
  let action = null;
  if (!admin && !c.cancelled) {
    if (c.my_booking_id && !past) action = h("button.btn.sm.danger", { onclick: () => cancelBooking(c.my_booking_id, c.starts_at, nowS) }, "Скасувати");
    else if (c.my_booking_id) action = h("span.st.booked", {}, "ви записані");
    else if (!past && free > 0) action = h("button.btn.sm.primary", { onclick: () => run(async () => { await api(`/classes/${c.id}/book`, { method: "POST" }); await render(); }, "Ви записані ✓") }, "Записатись");
  }
  return h("div.cls" + (past ? ".past" : "") + (c.cancelled ? ".off" : "") + (c.my_booking_id ? ".mine" : "") + (admin ? ".clickable" : ""),
    { style: `--c:${c.color}`, onclick: admin ? () => openRoster(c) : null },
    h("div.t", {}, `${timeOf(c.starts_at)}`, h("span.muted.small", {}, ` · ${c.duration_min} хв`)),
    h("div.d", {}, c.direction),
    h("div.m", {}, `${c.coach} · ${c.hall}`),
    h("div.bar", {}, h("i", { style: `width:${Math.min(100, (100 * c.booked) / c.capacity)}%` })),
    h("div.foot", {},
      h("span.spots" + (past ? "" : spotsCls), {}, c.cancelled ? "скасовано"
        : past ? `було ${c.booked} з ${c.capacity}`
        : free > 0 ? `вільно ${free} з ${c.capacity}` : "місць немає"),
      h("span.spacer"), action));
}

async function cancelBooking(id, startsAt, nowS) {
  const hoursLeft = (Date.parse(startsAt + ":00Z") - Date.parse(nowS + ":00Z")) / 36e5;
  const late = hoursLeft < state.meta.cancel_window_hours;
  if (late && !confirm(`До заняття менше ${state.meta.cancel_window_hours} год. Заняття не повернеться на абонемент. Скасувати запис?`)) return;
  await run(async () => {
    const r = await api(`/bookings/${id}/cancel`, { method: "POST" });
    toast(r.refunded ? "Запис скасовано, заняття повернулося на абонемент." : "Запис скасовано (пізнє скасування).");
    await render();
  });
}

// ---------- client pages ----------
async function myView() {
  const my = await api("/my");
  const nowS = (await api("/meta")).now;
  const row = (b, canCancel) => h("div.item", {},
    h("div.when", {}, dayLabel(b.starts_at), h("div.muted.small", {}, timeOf(b.starts_at))),
    h("div.what", {}, h("span.dot", { style: `--c:${b.color}` }), b.direction, h("div.muted.small", {}, `${b.coach} · ${b.hall}`)),
    canCancel ? h("button.btn.sm.danger", { onclick: () => cancelBooking(b.id, b.starts_at, nowS) }, "Скасувати") : h("span.st." + b.status, {}, STATUS[b.status]));
  return h("div", {},
    h("h1", {}, "Мої записи"),
    h("p.sub", {}, `Безкоштовне скасування — не пізніше ніж за ${my.cancel_window_hours} год до початку заняття.`),
    h("div.grid2", {},
      h("div", {}, h("h2", {}, "Найближчі"),
        my.upcoming.length ? h("div.list", {}, my.upcoming.map((b) => row(b, true)))
          : h("div.panel.muted", {}, "Записів немає. ", h("button.btn.sm", { onclick: () => { state.tab = "schedule"; render(); } }, "Відкрити розклад"))),
      h("div", {}, h("h2", {}, "Історія"),
        my.history.length ? h("div.list", {}, my.history.slice(0, 12).map((b) => row(b, false))) : h("p.muted", {}, "Поки порожньо."))));
}

async function passView() {
  const my = await api("/my");
  const active = my.passes.filter((p) => p.active);
  const card = (p) => {
    const unlimited = p.visits_left === null;
    const used = unlimited ? 0 : p.total_visits - p.visits_left;
    return h("div.pass", {},
      h("div.muted.small", {}, "Активний абонемент"),
      h("h2", { style: "margin:6px 0 14px" }, p.name),
      h("div.row", {}, h("div.big", {}, unlimited ? "∞" : p.visits_left),
        h("div.muted", {}, unlimited ? "безлімітні заняття" : `з ${p.total_visits} занять залишилось`)),
      !unlimited && h("div.prog", {}, h("i", { style: `width:${(100 * p.visits_left) / p.total_visits}%` })),
      h("div.small", {}, `Діє з ${fmtDate(p.starts_on)} до ${fmtDate(p.expires_on)} включно`),
      !unlimited && used > 0 && h("div.small.muted", {}, `Використано ${used}`));
  };
  return h("div", {},
    h("h1", {}, "Абонемент"),
    h("p.sub", {}, "Абонемент купується на рецепції або онлайн; адміністратор активує його в системі."),
    h("div.grid2", {},
      h("div.list", {}, active.length ? active.map(card)
        : h("div.panel", {}, h("b", {}, "Активного абонемента немає."), h("p.muted", {}, "Щоб записатися на заняття, придбайте абонемент."))),
      h("div.panel", {}, h("h2", {}, "Ціни"),
        state.meta.pass_types.map((t) => h("div.price", {},
          h("span", {}, t.name), h("b", {}, `${t.price.toLocaleString("uk-UA")} грн`))))));
}

// ---------- admin pages ----------
function openDrawer(...content) {
  $("#drawer-body").replaceChildren(...content.filter((x) => x !== null && x !== undefined && x !== false));
  $("#drawer").hidden = false;
}
$("#drawer").addEventListener("click", (e) => { if (e.target.id === "drawer" || e.target.hasAttribute("data-close")) $("#drawer").hidden = true; });

async function openRoster(c) {
  const list = await api(`/admin/classes/${c.id}/roster`);
  const nowS = state.meta.now;
  const canMark = Date.parse(c.starts_at + ":00Z") - 30 * 6e4 <= Date.parse((await api("/meta")).now + ":00Z");
  const mark = (b, attended) => run(async () => {
    await api(`/admin/bookings/${b.id}/attendance`, { method: "POST", body: { attended } }); await openRoster(c); render();
  });
  openDrawer(
    h("div.muted.small", {}, longDate(c.starts_at)),
    h("h2", { style: "margin:4px 0" }, `${timeOf(c.starts_at)} · ${c.direction}`),
    h("p.muted", {}, `${c.coach} · ${c.hall} · записано ${c.booked} з ${c.capacity}`),
    list.length ? h("table", {},
      h("tr", {}, h("th", {}, "Клієнт"), h("th", {}, "Абонемент"), h("th", {}, "Статус")),
      list.map((b) => h("tr", {},
        h("td", {}, b.name || "—", h("div.muted.small", {}, b.phone)),
        h("td.small", {}, b.pass_name || "—", b.visits_left !== null && b.pass_name ? h("div.muted", {}, `залишилось ${b.visits_left}`) : null),
        h("td", {}, canMark && ["booked", "attended", "no_show"].includes(b.status)
          ? h("div.row", {},
              h("button.btn.sm" + (b.status === "attended" ? ".primary" : ""), { onclick: () => mark(b, true) }, "Був"),
              h("button.btn.sm" + (b.status === "no_show" ? ".danger" : ""), { onclick: () => mark(b, false) }, "Не був"))
          : h("span.st." + b.status, {}, STATUS[b.status])))))
      : h("p.muted", {}, "Ніхто ще не записався."),
    !canMark && list.length ? h("p.small.muted", {}, "Відмітки відвідування стануть доступні за 30 хвилин до початку.") : null,
    !c.cancelled && c.starts_at > nowS && h("div", { style: "margin-top:22px" },
      h("button.btn.danger", { onclick: () => {
        if (!confirm("Скасувати заняття? Усім записаним заняття повернеться на абонемент.")) return;
        run(async () => { const r = await api(`/admin/classes/${c.id}/cancel`, { method: "POST" });
          $("#drawer").hidden = true; toast(`Заняття скасовано, повернено ${r.refunded_bookings} записів.`); render(); });
      } }, "Скасувати заняття")));
}

function newClassForm() {
  const m = state.meta;
  const sel = (name, items) => h("select", { name }, items.map((i) => h("option", { value: i.id }, i.name)));
  const form = h("form", { onsubmit: (e) => { e.preventDefault(); const f = e.target;
    run(async () => {
      await api("/admin/classes", { method: "POST", body: {
        direction_id: +f.direction_id.value, coach_id: +f.coach_id.value, hall_id: +f.hall_id.value,
        starts_at: `${f.day.value}T${f.time.value}`, duration_min: +f.duration_min.value, capacity: +f.capacity.value } });
      $("#drawer").hidden = true; render();
    }, "Заняття додано в розклад"); } },
    h("h2", {}, "Нове заняття"),
    h("div.field", {}, h("label", {}, "Напрям"), sel("direction_id", m.directions)),
    h("div.field", {}, h("label", {}, "Тренер"), sel("coach_id", m.coaches)),
    h("div.field", {}, h("label", {}, "Зал"), sel("hall_id", m.halls)),
    h("div.grid3", {},
      h("div.field", {}, h("label", {}, "Дата"), h("input", { type: "date", name: "day", value: addDays(m.today, 1), required: true })),
      h("div.field", {}, h("label", {}, "Час"), h("input", { type: "time", name: "time", value: "19:00", required: true })),
      h("div.field", {}, h("label", {}, "Хвилин"), h("input", { type: "number", name: "duration_min", value: 60, min: 15, max: 240 }))),
    h("div.field", {}, h("label", {}, "Місць"), h("input", { type: "number", name: "capacity", value: 8, min: 1, max: 100 })),
    h("p.small.muted", {}, "Система не дасть поставити заняття, якщо зал або тренер у цей час зайняті."),
    h("button.btn.primary", { type: "submit" }, "Додати"));
  openDrawer(form);
}

async function clientsView() {
  let q = "";
  const table = h("div");
  const load = async () => {
    const rows = await api("/admin/clients?q=" + encodeURIComponent(q));
    table.replaceChildren(h("table", {},
      h("tr", {}, h("th", {}, "Клієнт"), h("th", {}, "Активний абонемент"), h("th", {}, "Останній візит"), h("th", {})),
      rows.map((c) => h("tr", {},
        h("td", {}, c.name || "—", h("div.muted.small", {}, c.phone)),
        h("td.small", {}, c.active_pass
          ? [c.active_pass.name, h("div.muted", {}, (c.active_pass.visits_left === null ? "безлім" : `залишилось ${c.active_pass.visits_left}`) + ` · до ${fmtDate(c.active_pass.expires_on)}`)]
          : h("span", { style: "color:var(--bad)" }, "немає")),
        h("td.small.muted", {}, c.last_visit ? dayLabel(c.last_visit) : "—"),
        h("td", {}, h("button.btn.sm", { onclick: () => issueForm(c, load) }, "Видати абонемент"))))));
  };
  await load();
  return h("div", {},
    h("div.row", {}, h("div", {}, h("h1", {}, "Клієнти"), h("p.sub", {}, "Пошук, абонементи й останні відвідування.")),
      h("span.spacer"), h("button.btn.primary", { onclick: () => addClientForm(load) }, "+ Клієнт")),
    h("div.field", { style: "max-width:360px" }, h("input", { placeholder: "Пошук за ім'ям або телефоном",
      oninput: (e) => { q = e.target.value; clearTimeout(clientsView.t); clientsView.t = setTimeout(() => run(load), 250); } })),
    h("div.panel", {}, table));
}

function issueForm(c, reload) {
  openDrawer(h("form", { onsubmit: (e) => { e.preventDefault(); const f = e.target;
      run(async () => { await api(`/admin/clients/${c.id}/passes`, { method: "POST",
          body: { pass_type_id: +f.pass_type_id.value, starts_on: f.starts_on.value, note: f.note.value } });
        $("#drawer").hidden = true; await reload(); }, "Абонемент видано"); } },
    h("h2", {}, "Видати абонемент"),
    h("p.muted", {}, `${c.name} · ${c.phone}`),
    h("div.field", {}, h("label", {}, "Абонемент"), h("select", { name: "pass_type_id" },
      state.meta.pass_types.map((t) => h("option", { value: t.id }, `${t.name} — ${t.price} грн`)))),
    h("div.field", {}, h("label", {}, "Діє з"), h("input", { type: "date", name: "starts_on", value: state.meta.today })),
    h("div.field", {}, h("label", {}, "Примітка (оплата, знижка)"), h("input", { name: "note", placeholder: "Оплата карткою на рецепції" })),
    h("button.btn.primary", { type: "submit" }, "Видати")));
}

function addClientForm(reload) {
  openDrawer(h("form", { onsubmit: (e) => { e.preventDefault(); const f = e.target;
      run(async () => { await api("/admin/clients", { method: "POST", body: { name: f.name.value, phone: f.phone.value } });
        $("#drawer").hidden = true; await reload(); }, "Клієнта додано"); } },
    h("h2", {}, "Новий клієнт"),
    h("div.field", {}, h("label", {}, "Ім'я"), h("input", { name: "name", required: true, minlength: 2 })),
    h("div.field", {}, h("label", {}, "Телефон"), h("input", { name: "phone", value: "+380", required: true })),
    h("button.btn.primary", { type: "submit" }, "Додати")));
}

async function statsView() {
  const s = await api("/admin/stats");
  const kpi = (v, l) => h("div.kpi", {}, h("b", {}, v), h("span", {}, l));
  return h("div", {},
    h("h1", {}, "Статистика"),
    h("p.sub", {}, `Тиждень з ${fmtDate(s.week_start)}. Відвідування — за останні 30 днів.`),
    h("div.grid3", { style: "grid-template-columns:repeat(auto-fit,minmax(170px,1fr));margin-bottom:20px" },
      kpi(s.occupancy_pct + "%", "заповненість цього тижня"),
      kpi(s.bookings_this_week, "записів цього тижня"),
      kpi(s.classes_this_week, "занять цього тижня"),
      kpi(s.active_passes, "активних абонементів"),
      kpi(s.attended_30d, "відвідувань за 30 днів"),
      kpi(s.no_show_30d + s.late_cancel_30d, "неявок і пізніх скасувань")),
    h("div.grid2", {},
      h("div.panel", {}, h("h2", {}, "Заповненість за напрямами"),
        s.by_direction.map((d) => h("div.hbar", {}, h("span", {}, d.direction),
          h("div.track", {}, h("i", { style: `width:${d.pct}%` })), h("b", {}, d.pct + "%")))),
      h("div.panel", {}, h("h2", {}, "Абонементи закінчуються за 7 днів"),
        s.expiring_soon.length ? h("table", {}, s.expiring_soon.map((p) => h("tr", {},
          h("td", {}, p.name, h("div.muted.small", {}, p.phone)),
          h("td.small", {}, p.pass_name, h("div.muted", {}, "до " + fmtDate(p.expires_on))))))
          : h("p.muted", {}, "Ні в кого не закінчується."),
        h("p.small.muted", { style: "margin-top:12px" }, "Цим клієнтам варто нагадати про продовження: вручну або автоматично в Telegram / SMS."))));
}

// ---------- start ----------
(async () => {
  const params = new URLSearchParams(location.search);
  const who = params.get("demo");
  await render().catch(() => {});
  if (who && state.meta?.demo && !state.user) await demo(who);
  if (params.get("tab") && state.user) { state.tab = params.get("tab"); await render(); }
  const cls = params.get("class");
  if (cls && state.user?.role === "admin") {
    const list = await api(`/schedule?start=${mondayOf(state.meta.today)}&days=7`);
    const c = list.find((x) => String(x.id) === cls) || list.filter((x) => x.starts_at <= state.meta.now).pop();
    if (c) openRoster(c);
  }
})();
