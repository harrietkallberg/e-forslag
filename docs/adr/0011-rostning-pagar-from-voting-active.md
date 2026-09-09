# Röstning pågår is resolved from voting_active when the Kommun has said nothing

Amends ADR 0009.

ADR 0009 derives Status by joining `decision_mappings` on `(municipality_safe_name, raw_decision)`, and ADR 0005 defines **Aktivt förslag** as *exactly* Status **Röstning pågår**. The 329 currently-active Förslag satisfy neither cleanly: they are `voting_active = true` with a NULL `raw_decision`, because a Kommun that is still collecting votes has published no decision label to map. Under a pure join they resolve to no Status at all — simultaneously Aktiva and not Röstning pågår. `proposals_public` therefore resolves **Röstning pågår** from `voting_active` when `raw_decision IS NULL`, before falling through to the mapping join. This is not a new rule: `etl/transform/decision_mapping.py` already stamps it ("Still-open proposals never have a raw_decision to look up — they always mean the same thing"), so the rule moves from a stamped column into the view, where it stays computed on read like every other Status.

The rule is deliberately **narrower** than the ETL's stamp, which applies whenever `voting_active` is true regardless of `raw_decision`. Gating on `raw_decision IS NULL` keeps ADR 0009's fail-closed intact: a Förslag carrying a raw label nobody has mapped stays hidden even while the Kommun still lists it as open, because we do not know what that label means and it may be one ADR 0005 forbids showing. On the migrated corpus the narrowing moves no rows — all 36 `voting_active` Förslag that carry a `raw_decision` carry a mapped one, and every one of those maps to Röstning pågår — so both readings agree on 381 Aktiva.

## Consequences

- **`voting_active` becomes load-bearing for visitor Status**, not only for the default list filter. It is source-owned (ADR 0008): only the sync writes it, and ADR 0002 already requires reconcile to clear it for a Förslag that has left the active feed, so a stale `true` cannot outlive the next successful sync.
- Delisting still wins. `proposal_enrichment.delisted_at` is resolved before this rule, so a Förslag reconcile has delisted cannot be re-published as Aktivt by a leftover `voting_active`.
- **Phase 1b must not delete `decision_mapping.py`'s `voting_active` branch without reading this ADR.** It looks like dead code once Status is a join — it is not; it is the same rule, and the two must agree until the ETL stops writing Status at all.
- Removing the rule is one `WHEN` clause, but it is not cosmetic: it takes the Aktivt chip off all 329 currently-active Förslag and, because `toPublicProposal` exposes Bifogade filer only on Röstning pågår, hides all 129 mirrored attachments.

## Considered Options

- **A pure join, with no Status for a NULL `raw_decision`** — the literal reading of ADR 0009. Rejected: it contradicts ADR 0005's identity between Aktivt förslag and Röstning pågår, and silently regresses two visitor surfaces (the Status chip on 329 Förslag, and every attachment).
- **Leave the rule stamped in the ETL and let the view read the stamped column** — rejected: that is the stored `standardized_decision` ADR 0009 removes, with the same two-sources-of-truth problem for the one Status that changes most often.
- **Apply `voting_active` unconditionally, exactly as the ETL does** — rejected: it would publish a Förslag whose raw label nobody has mapped, which is precisely the fail-open ADR 0009 reverses.
- **Map each Kommun's empty label to Röstning pågår in `decision_mappings`** — rejected: it works only where the Kommun emits an empty string (52 Förslag do), not where the field is absent, and it asks operators to maintain a mapping row for the absence of a decision.
