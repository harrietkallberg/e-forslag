# Derive Lämnalänk from standard list-feed URLs

Anslutna kommuner on the standard e-tjänst provider already store `active_url` / `archived_url` shaped like `{host}/forslag/activedata|{archiveddata}/{serviceId}`. The leave entry is the same host and service id on `/oversikt/overview/{serviceId}` (e.g. Gävle: [sjalvservice.gavle.se/oversikt/overview/1274](https://sjalvservice.gavle.se/oversikt/overview/1274)). We derive public `lamnalank` server-side from those feeds rather than maintaining a separate DB column, and still never expose scrape feed URLs to the client. Odd providers without this pattern stay an aggregation concern later — the UI remains provider-blind.

## Considered Options

- **Store `lamnalank` per Kommun** — accurate for outliers, but duplicates data we already have for the standard majority and needs hand-fills.
- **Derive in the UI from feed URLs** — rejected: would force the client to see scrape URLs and encode provider rules.
- **Derive in the municipalities API (chosen)** — one place, public contract stays `lamnalank`, feeds stay private.
