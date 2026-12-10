---
id: kb:evidence-availability
title: Evidence availability and missing data
topics: [missing, lipsa, unavailable, indisponibil, incomplete, incomplet, complete, available, disponibil, evidence, dovezi, n/a, null, zero, no data]
external_processing: allowed
sources: [docs/api-contract.md#availability-and-data-quality]
reviewed: 2026-12-10
---
Each evidence source has an availability state:

- **missing**: no publication exists for this facility yet.
- **unavailable**: a publication exists but could not be read or failed validation.
- **incomplete**: some results are usable, but indicators or lineage are partial; a reason is given.
- **complete**: the declared scope was evaluated.

An indicator can also be missing or unavailable on its own. Missing values are shown as missing, never as zero. A documented zero is a real number. Missing evidence means "we do not know", not "there is no heat".
