---
id: kb:scenario
title: How the energy scenario simulator calculates
topics: [scenario, scenariu, simulator, simulate, calculate, calcul, mwh, mw, hours, ore, delivered, fraction, price, pret, eur, value, valoare, 8000]
external_processing: allowed
sources: [docs/api-contract.md#energy-scenario-simulator]
reviewed: 2026-12-10
---
The scenario simulator in the Report tab works only with your assumptions:

- estimated delivered energy (MWh/year) = thermal power (MW) × hours per year × delivered fraction
- if you enter a price: indicative gross energy value (EUR/year) = estimated delivered energy × price (EUR/MWh)

Every result is marked "assumptions only". The simulator does not use satellite temperatures, does not measure the facility, and does not estimate recoverable heat. The gross value is before any costs. Profit, net savings, CAPEX, pipeline costs, ROI and CO2 are outside the calculation.
