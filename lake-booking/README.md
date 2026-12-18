# Lake booking demo

Online booking for a fishing lake with 42 places, shown as a "cinema-style" map.

- Guest: pick a date and period (day, night, 24 h), see busy places, pick a free one, pay a prepayment; the place is held for 15 minutes and released automatically if unpaid.
- Admin: daily journal with payment and arrival status, mark arrival, cancel a booking; prices, prepayment %, hold time, refund window and weekend rule are editable settings.
- Single HTML file, no dependencies. Payment is simulated.

Live: https://kerunesh.github.io/portfolio/lake-booking/

## Tests

`test_lake.py` runs 48 end-to-end checks (desktop and mobile) with Playwright:

```
python -m http.server 8765 --bind 127.0.0.1   # in this folder
python test_lake.py http://127.0.0.1:8765/ .
```
