# Kidlington E10

A web page showing the cheapest E10 petrol within two miles of Kidlington: five stations, 30 days of prices, a two-week forecast, and a download link for the Android app.

- `index.html` is the whole page. It reads `data.json`.
- `scripts/update.py` fetches the latest prices every three hours (GitHub Actions, `.github/workflows/update.yml`) and rewrites `data.json`.
- `download/kidlington-e10.apk` is the Android app, built from a separate private repository.

Sources: fuel-finder.uk and fuel-prices.eu station pages (UK Fuel Finder data), US EIA Brent spot prices (via github.com/datasets/oil-prices), ECB exchange rates. The forecast uses the crude oil trend only; it is not advice.
