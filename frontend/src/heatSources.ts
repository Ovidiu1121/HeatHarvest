// RH-43: location-based heat source discovery for existing consumers.
// Distances come from the backend (GET /heat-sources), which uses the same haversine method
// as facility-to-consumer matching, so map lines and panels stay consistent.
import { SEARCH_RADIUS_KM } from './consumerMatching.ts'
import type { Consumer, Facility } from './consumerMatching'

type Position = NonNullable<Facility['position']>

export type HeatSource = {
    id: string
    name: string
    sector: string | null
    operator: string | null
    position: Position | null
    distanceKm: number
    reported: {
        electricityMwhYear: number | null
        heatMwhYear: number | null
        reportYear: number | null
    }
    thermal: {
        published: boolean
        validObservations: number
        dataConfidence: string | null
    }
}

export type HeatSourceSearch = {
    sources: HeatSource[]
    notes: string[]
}

function record(value: unknown): Record<string, unknown> | undefined {
    return value && typeof value === 'object' && !Array.isArray(value)
        ? value as Record<string, unknown>
        : undefined
}

function nonemptyText(value: unknown): string | null {
    return typeof value === 'string' ? value.trim() || null : null
}

function numberInRange(value: unknown, min: number, max: number): number | null {
    return typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max ? value : null
}

function positionFrom(value: unknown): Position | null {
    const coordinates = record(value)
    const latitude = numberInRange(coordinates?.latitude, -90, 90)
    const longitude = numberInRange(coordinates?.longitude, -180, 180)
    return latitude === null || longitude === null ? null : [latitude, longitude]
}

function heatSourceFrom(value: unknown): HeatSource | null {
    const source = record(value)
    const id = nonemptyText(source?.facility_id)
    const name = nonemptyText(source?.name)
    const distanceKm = numberInRange(source?.distance_km, 0, Infinity)
    if (!source || !id || !name || distanceKm === null) return null

    const industrial = record(source.public_industrial_data)
    const thermal = record(source.thermal_evidence)
    const reportYear = numberInRange(industrial?.report_year, 1900, 2100)
    const confidence = nonemptyText(thermal?.data_confidence)
    const validObservations = numberInRange(thermal?.valid_observations, 0, Infinity) ?? 0

    return {
        id,
        name,
        sector: nonemptyText(source.industrial_sector),
        operator: nonemptyText(source.operator),
        position: positionFrom(source.coordinates),
        distanceKm,
        reported: {
            electricityMwhYear: numberInRange(industrial?.reported_electricity_mwh_per_year, 0, Infinity),
            heatMwhYear: numberInRange(industrial?.reported_heat_mwh_per_year, 0, Infinity),
            reportYear: reportYear !== null && Number.isInteger(reportYear) ? reportYear : null,
        },
        thermal: {
            published: thermal?.published === true && validObservations > 0,
            validObservations,
            dataConfidence: confidence === 'unknown' ? null : confidence,
        },
    }
}

export function adaptHeatSourcesResponse(payload: unknown): HeatSourceSearch {
    const response = record(payload)
    if (!Array.isArray(response?.heat_sources)) throw new Error('Invalid heat source response')

    const sources = response.heat_sources.flatMap((value) => {
        const source = heatSourceFrom(value)
        return source === null ? [] : [source]
    })
    sources.sort((a, b) => a.distanceKm - b.distanceKm)
    const notes = Array.isArray(response.notes)
        ? response.notes.filter((note): note is string => typeof note === 'string' && !!note.trim())
        : []
    return { sources, notes }
}

export class HeatSourceApiError extends Error {}

export async function fetchHeatSources(
    apiUrl: string, position: Position, signal?: AbortSignal, radiusKm = SEARCH_RADIUS_KM,
): Promise<HeatSourceSearch> {
    const [latitude, longitude] = position
    const query = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude) })
    // RH-45: a smaller radius from the map filters; the full 10 km is the backend default.
    if (radiusKm !== SEARCH_RADIUS_KM) query.set('radius_km', String(radiusKm))
    let response: Response
    try {
        response = await fetch(`${apiUrl}/heat-sources?${query}`, { signal })
    } catch (cause) {
        if (signal?.aborted) throw cause
        throw new HeatSourceApiError('Could not reach the HeatHarvest API. Nearby industrial facilities are unavailable.')
    }
    if (response.status === 422) throw new HeatSourceApiError('This location cannot be searched.')
    if (!response.ok) throw new HeatSourceApiError('Could not load nearby industrial facilities.')
    try {
        return adaptHeatSourcesResponse(await response.json())
    } catch {
        throw new HeatSourceApiError('Could not load nearby industrial facilities.')
    }
}

// Every consumer the page knows about: the union of each facility's matches, once each, by name.
// Distances are dropped because each match's distance belongs to one facility.
export function allConsumers(facilities: Facility[]): Consumer[] {
    const byId = new Map<string, Consumer>()
    for (const facility of facilities) {
        for (const consumer of facility.matching.consumers) {
            if (consumer.position && !byId.has(consumer.id)) byId.set(consumer.id, { ...consumer, distanceKm: null })
        }
    }
    return [...byId.values()].sort((a, b) => a.name.localeCompare(b.name, 'en') || a.id.localeCompare(b.id, 'en'))
}

export function formatThermalStatus(thermal: HeatSource['thermal']): string {
    if (!thermal.published) return 'No published satellite observations'
    const observations = `${thermal.validObservations.toLocaleString('en')} usable satellite observations`
    return thermal.dataConfidence ? `${observations}, ${thermal.dataConfidence} data confidence` : observations
}
