# Closed national Status set

> **Amended by ADR 0015 (2026-09-11):** *Genomförs* and *Genomförs ej* leave the Status set and become values of **Utfall**, a separate axis for what the Kommun decided. Status is now six values; the visitor chip shows the Utfall when it's known.

Mitt Förslag normalizes each Kommun's raw labels onto a closed national Status set of eight: Avvisat utan publicering; Utreds ej, för få röster; Ej längre listad; Genomförs ej; Utredning pågår; Beslut fattat; Röstning pågår; Genomförs. Mappings can be corrected onto this set; the set itself does not vary by Kommun. **Aktivt förslag** is exactly Status Röstning pågår; every other Status is Avslutat. Förslag with Status Avvisat utan publicering or Ej längre listad are omitted from all visitor surfaces — the public proposals API does not return them, and a deep link behaves as not found. Visitors see Status as the canonical label plus a fixed color — not a progress bar.

## Visitor colors

| Status | Color |
|---|---|
| Röstning pågår | blue |
| Utredning pågår | orange |
| Beslut fattat | light blue |
| ~~Genomförs~~ | moved to Utfall (ADR 0015); green, below |
| ~~Genomförs ej~~ | moved to Utfall (ADR 0015); red, below |
| Utreds ej, för få röster | grey |

Utfall colours (ADR 0015), shown in place of the Status chip when an Utfall is known:

| Utfall | Color |
|---|---|
| Genomförs | green (`#16A34A`) |
| Genomförs delvis | light green (`#86EFAC`) |
| Tas med i framtida planering | yellow (`#FACC15`) |
| Genomförs ej | red (`#DC2626`) |

Avvisat utan publicering and Ej längre listad have no visitor color (no chip). A nationwide ordinal per Status exists for later timeline use; it is not a visitor encoding.

## Considered Options

- **Keep the old labels** (Avslag, Beslutad, Inkommen, …) — rejected: they are not the national set in use.
- **Show Ej längre listad as ordinary Avslutade for Omföreslå** — rejected: no trustworthy municipal outcome; omit the Förslag. Reverses the visitor-listing part of ADR 0002.
- **Progress bar / 1–4 ladder as a second encoding** — rejected: the set is not a sequence visitors should read as a bar.
- **Per-kommun Status vocabularies** — rejected: a Kommun remaps raw labels; it does not own a Status set.
- **Hide only in the UI** — rejected: the public JSON would still leak unpublished and unlisted Förslag.
- **Treat DISTINCT standardized_decision in Supabase as the vocabulary** — rejected: the eight names live in CONTEXT.md and in code; mappings may only use those values.
