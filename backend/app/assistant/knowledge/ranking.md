---
id: kb:ranking
title: How the opportunity score and ranking work
topics: [opportunity score, scor, ranking, clasament, rank, higher, mai mare, priority score, geographic, geografic, confidence score, why does this facility]
external_processing: allowed
sources: [docs/api-contract.md#opportunityranking]
reviewed: 2026-12-10
---
The opportunity score is a **preliminary geographic investigation priority** from 0 to 100:

score = 100 × max(0, 1 − distance_km / 10)

Here distance_km is the straight-line (Haversine) distance from the facility to the nearest identified potential consumer within 10 km. A consumer right next to the facility gives a score close to 100, and one 10 km or more away gives 0. A facility ranks higher simply because an identified consumer is closer.

The score does not use temperature, heat volumes, pipe routes, costs or engineering feasibility. The consumer inventory is incomplete, so the score is provisional, and the "confidence score" is null because inventory coverage is not quantified. The ranking reasons on the facility explain each result.
