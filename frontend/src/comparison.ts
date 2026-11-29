// RH-46: Compare & Audit. The backend (GET /comparison) collects the existing indicators per facility;
// this module only reads them. No new score or ranking is calculated here.
import { formatCategoryChip } from './consumerFilters.ts'

type Position = [latitude: number, longitude: number]

export type CategoryCount = { category: string, count: number }

export type FacilityComparison = {
    id: string
    name: string
    sector: string | null
    operator: string | null
    position: Position | null
    opportunityScore: number | null
    confidenceScore: number | null
    inventoryStatus: string
    consumers: {
        total: number
        nearestKm: number | null
        verified: number
        byCategory: CategoryCount[]
    }
    sites: {
        availability: 'available' | 'partial' | 'unavailable'
        radiusKm: number | null
        priority: number | null
        review: number | null
        reason: string | null
    }
    thermal: {
        published: boolean
        validObservations: number
        dataConfidence: string | null
        sensor: string | null
        startDate: string | null
        endDate: string | null
    }
    reported: {
        electricityMwhYear: number | null
        heatMwhYear: number | null
        reportYear: number | null
        sourceUrl: string | null
    }
    sources: { id: string, availability: string, reason: string | null }[]
    dataGaps: string[]
}

export type Comparison = {
    consumerRadiusKm: number
    facilities: FacilityComparison[]
    notes: string[]
}

function record(value: unknown): Record<string, unknown> | undefined {
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined
}

function text(value: unknown): string | null {
    return typeof value === 'string' ? value.trim() || null : null
}

function number(value: unknown, min = 0, max = Infinity): number | null {
    return typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max ? value : null
}

function count(value: unknown): number | null {
    const result = number(value)
    return result !== null && Number.isInteger(result) ? result : null
}

function texts(value: unknown): string[] {
    return Array.isArray(value) ? value.flatMap((item) => text(item) ?? []) : []
}

function isoDate(value: unknown): string | null {
    const result = text(value)
    return result !== null && /^\d{4}-\d{2}-\d{2}$/.test(result) ? result : null
}

function httpUrl(value: unknown): string | null {
    const result = text(value)
    if (result === null || !/^https?:\/\/[^/\\\s]/i.test(result)) return null
    try {
        const url = new URL(result)
        return url.username || url.password ? null : url.href
    } catch {
        return null
    }
}

function position(value: unknown): Position | null {
    const coordinates = record(value)
    const latitude = number(coordinates?.latitude, -90, 90)
    const longitude = number(coordinates?.longitude, -180, 180)
    return latitude === null || longitude === null ? null : [latitude, longitude]
}

function facilityFrom(value: unknown): FacilityComparison | null {
    const row = record(value)
    const id = text(row?.facility_id)
    const name = text(row?.name)
    if (!row || !id || !name) return null

    const ranking = record(row.ranking)
    const consumers = record(row.consumers)
    const sites = record(row.development_sites)
    const thermal = record(row.thermal)
    const industrial = record(row.public_industrial_data)
    const availability = sites?.availability
    const confidence = text(thermal?.data_confidence)
    const reportYear = count(industrial?.report_year)
    const validObservations = count(thermal?.valid_observations) ?? 0

    return {
        id,
        name,
        sector: text(row.industrial_sector),
        operator: text(row.operator),
        position: position(row.coordinates),
        opportunityScore: number(ranking?.opportunity_score, 0, 100),
        confidenceScore: number(ranking?.confidence_score, 0, 100),
        inventoryStatus: text(row.consumer_inventory_status) ?? 'unknown',
        consumers: {
            total: count(consumers?.total) ?? 0,
            nearestKm: number(consumers?.nearest_distance_km),
            verified: count(consumers?.verified) ?? 0,
            byCategory: Array.isArray(consumers?.by_category)
                ? consumers.by_category.flatMap((item) => {
                    const option = record(item)
                    const category = text(option?.value)
                    const total = count(option?.count)
                    return category && total !== null ? [{ category, count: total }] : []
                })
                : [],
        },
        sites: {
            availability: availability === 'available' || availability === 'partial' ? availability : 'unavailable',
            radiusKm: number(sites?.radius_km),
            priority: count(sites?.priority),
            review: count(sites?.review),
            reason: text(sites?.reason),
        },
        thermal: {
            published: thermal?.published === true && validObservations > 0,
            validObservations,
            dataConfidence: confidence === 'unknown' ? null : confidence,
            sensor: text(thermal?.sensor),
            startDate: isoDate(thermal?.start_date),
            endDate: isoDate(thermal?.end_date),
        },
        reported: {
            electricityMwhYear: number(industrial?.reported_electricity_mwh_per_year),
            heatMwhYear: number(industrial?.reported_heat_mwh_per_year),
            reportYear: reportYear !== null && reportYear >= 1900 && reportYear <= 2100 ? reportYear : null,
            sourceUrl: httpUrl(industrial?.source_url),
        },
        sources: Array.isArray(row.evidence_sources)
            ? row.evidence_sources.flatMap((item) => {
                const source = record(item)
                const sourceId = text(source?.source_id)
                const sourceAvailability = text(source?.availability)
                return sourceId && sourceAvailability ? [{ id: sourceId, availability: sourceAvailability, reason: text(source?.reason) }] : []
            })
            : [],
        dataGaps: texts(row.data_gaps),
    }
}

export function adaptComparisonResponse(payload: unknown): Comparison {
    const response = record(payload)
    if (!Array.isArray(response?.facilities)) throw new Error('Invalid comparison response')
    return {
        consumerRadiusKm: number(response.consumer_radius_km) ?? 10,
        facilities: response.facilities.flatMap((value) => facilityFrom(value) ?? []),
        notes: texts(response.notes),
    }
}

export class ComparisonApiError extends Error {}

export async function fetchComparison(apiUrl: string, signal?: AbortSignal): Promise<Comparison> {
    let response: Response
    try {
        response = await fetch(`${apiUrl}/comparison`, { signal })
    } catch (cause) {
        if (signal?.aborted) throw cause
        throw new ComparisonApiError('Could not reach the HeatHarvest API. The comparison is unavailable.')
    }
    if (!response.ok) throw new ComparisonApiError('Could not load the facility comparison.')
    try {
        return adaptComparisonResponse(await response.json())
    } catch {
        throw new ComparisonApiError('Could not load the facility comparison.')
    }
}

// Gaps that every facility shares, so the audit can list them once instead of on every card.
export function sharedGaps(facilities: FacilityComparison[]): string[] {
    if (facilities.length < 2) return []
    const [first, ...others] = facilities
    return first.dataGaps.filter((gap) => others.every((facility) => facility.dataGaps.includes(gap)))
}

export const NOT_AVAILABLE = 'Not available'

export function formatPriority(score: number | null): string {
    return score === null ? NOT_AVAILABLE : `${score.toLocaleString('en', { maximumFractionDigits: 1 })} / 100`
}

export function formatKm(distance: number | null): string {
    return distance === null ? NOT_AVAILABLE : `${distance.toLocaleString('en', { maximumFractionDigits: 2 })} km`
}

export function formatCategories(categories: CategoryCount[]): string {
    return categories.length === 0
        ? 'None'
        : [...categories]
            .sort((a, b) => b.count - a.count || a.category.localeCompare(b.category, 'en'))
            .map((item) => `${formatCategoryChip(item.category)} ${item.count}`)
            .join(' · ')
}

export function formatSites(sites: FacilityComparison['sites']): string {
    if (sites.availability === 'unavailable' || sites.priority === null || sites.review === null) return NOT_AVAILABLE
    return `${sites.priority} priority · ${sites.review} to review`
}

export function formatThermal(thermal: FacilityComparison['thermal']): string {
    if (!thermal.published) return 'No published observations'
    const observations = `${thermal.validObservations.toLocaleString('en')} observations`
    return thermal.dataConfidence ? `${observations}, ${thermal.dataConfidence} confidence` : observations
}

export function formatEnergy(value: number | null): string {
    return value === null ? 'Not reported' : `${value.toLocaleString('en', { maximumFractionDigits: 0 })} MWh/year`
}

export function formatSourceName(sourceId: string): string {
    if (sourceId === 'landsat') return 'Landsat'
    if (sourceId === 'ecostress') return 'ECOSTRESS'
    return sourceId
}

export function formatAvailability(availability: string): string {
    if (availability === 'complete') return 'Available'
    if (availability === 'missing') return 'Not available'
    return availability.charAt(0).toUpperCase() + availability.slice(1).replaceAll('_', ' ')
}
