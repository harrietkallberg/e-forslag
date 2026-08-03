# Separate `/` home redirect from a reachable Startsida

When Hemkommun is set, `/` continues to send the visitor straight to Kommunsida (Flöde). The marketing Startsida must still be reachable later via logo and breadcrumb without clearing Hemkommun, so we mount it on an explicit path `/startsida` that never auto-redirects. Logo and “Startsida” in the breadcrumb go to `/startsida`; bare `/` keeps the “take me to my Hemkommun” shortcut.

## Considered Options

- **`/` always shows Startsida** — rejected: fights the Hemkommun-first home habit already in the product.
- **Skip redirect with query/state on `/`** — rejected: easy to get wrong, hard to explain, breaks the “`/` means Flöde when home is set” rule.
- **Explicit `/startsida` (chosen)** — clear split: `/` = home shortcut, `/startsida` = product story; Hemkommun unchanged.
