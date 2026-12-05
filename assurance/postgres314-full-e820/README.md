# Full PostgreSQL integration on Python 3.14

At commit `e820bfa067ad23a12312f975ca01ef577ff8d3c1`, tree
`07daef93285c1599ae4b14ae66915400663b5a79`, the complete native
PostgreSQL integration profile ran under Python 3.14.4 against a fresh owned
local server. It passed **376 tests**, including forced-stop and restart
cases, with zero failures, errors or skips. The observed shell exit was 0.

The raw JUnit is retained with its SHA-256 in `manifest.json`. Recheck with:

```sh
python3 assurance/postgres314-full-e820/verify.py
```

The verifier checks bytes, JUnit cases and Git tree identity. It cannot
independently attest process execution. This is builder evidence; production
certification remains **HELD**.
