---
id: kb:consumers
title: Existing consumers and how they are matched
topics: [consumer, consumers, consumatori, consumator, existing consumers, matching, match, verified, verificat, osm, openstreetmap, candidate, hospital, greenhouse, district heating, termoficare, radius, raza]
external_processing: allowed
sources: [docs/api-contract.md#heatconsumer, docs/RH-29-heat-demand-feasibility-assessment.md]
reviewed: 2026-12-10
---
Existing consumers are places that might use heat, such as district-heating substations, hospitals, greenhouses, swimming pools, dryers, wastewater plants or industrial sites. They come from the RH-11 published pilot inventory.

Each has a verification level:

- **Site verified by public source**: its location was confirmed by a public source.
- **OpenStreetMap-tagged candidate**: it comes from OpenStreetMap tags only.

Matching is purely geographic. Consumers within the search radius (10 km by default, adjustable in the filters) are listed nearest first, using straight-line distances. Being nearby does not establish actual heat demand, temperature needs, contracts or a feasible connection, and the inventory is not complete.
