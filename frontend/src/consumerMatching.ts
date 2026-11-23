export const SEARCH_RADIUS_KM = 10

type Coordinates = [latitude: number, longitude: number]
type InventoryStatus = 'unavailable' | 'incomplete' | 'complete' | 'unknown'
type ConsumerCertainty = 'confirmed' | 'osm_tagged'

export type Consumer = {
    id: string
    name: string
    category: string | null
    position: Coordinates | null
    distanceKm: number | null
    sourceUrl: string | null
    sourceName: string | null
    certainty: ConsumerCertainty | null
    notes: string | null
}

export type Facility = {
    id: string
    name: string
    sector: string | null
    position: Coordinates | null
    matching: {
        inventoryStatus: InventoryStatus
        confirmedEmpty: boolean
        consumers: Consumer[]
        opportunityScore: number | null
        confidenceScore: number | null
        reasons: string[]
    }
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
    return typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max
        ? value
        : null
}

function positionFrom(value: unknown): Coordinates | null {
    const coordinates = record(value)
    const latitude = numberInRange(coordinates?.latitude, -90, 90)
    const longitude = numberInRange(coordinates?.longitude, -180, 180)
    return latitude === null || longitude === null ? null : [latitude, longitude]
}

function sourceUrlFrom(value: unknown): string | null {
    const source = nonemptyText(value)
    if (source === null || !/^https?:\/\/[^/\\\s]/i.test(source)) return null
    try {
        const url = new URL(source)
        return url.username || url.password ? null : url.href
    } catch {
        return null
    }
}

function consumerFrom(value: unknown): Consumer | null {
    const consumer = record(value)
    const id = nonemptyText(consumer?.consumer_id)
    const name = nonemptyText(consumer?.name)
    if (!consumer || !id || !name) return null

    const distanceKm = numberInRange(consumer.distance_km, 0, Infinity)
    if (distanceKm !== null && distanceKm > SEARCH_RADIUS_KM) return null

    return {
        id,
        name,
        category: nonemptyText(consumer.category),
        position: positionFrom(consumer.coordinates),
        distanceKm,
        sourceUrl: sourceUrlFrom(consumer.source_url),
        sourceName: nonemptyText(consumer.source_name),
        certainty: consumer.certainty === 'confirmed' || consumer.certainty === 'osm_tagged' ? consumer.certainty : null,
        notes: nonemptyText(consumer.notes),
    }
}

function inventoryStatusFrom(value: unknown): InventoryStatus {
    switch (value) {
        case 'unavailable':
        case 'incomplete':
        case 'complete':
            return value
        default:
            return 'unknown'
    }
}

export function adaptFacilitiesResponse(payload: unknown): Facility[] {
    const facilities = record(payload)?.facilities
    if (!Array.isArray(facilities)) throw new Error('Invalid facilities response')

    return facilities.map((value) => {
        const facility = record(value)
        const id = nonemptyText(facility?.facility_id)
        const name = nonemptyText(facility?.name)
        if (!facility || !id || !name) throw new Error('Invalid facility record')

        const position = positionFrom(facility.coordinates)
        const ranking = record(facility.ranking)
        // Optional RH-19 input. Human-readable ranking reasons do not establish coverage.
        const inventoryStatus = inventoryStatusFrom(facility.consumer_inventory_status)
        const results = Array.isArray(facility.nearby_consumers) ? facility.nearby_consumers : null
        const consumers = (results ?? []).flatMap((result) => {
            const consumer = consumerFrom(result)
            return consumer === null ? [] : [consumer]
        })
        consumers.sort((a, b) => {
            if (a.distanceKm === null) return b.distanceKm === null ? 0 : 1
            if (b.distanceKm === null) return -1
            return a.distanceKm - b.distanceKm
        })

        return {
            id,
            name,
            sector: nonemptyText(facility.industrial_sector),
            position,
            matching: {
                inventoryStatus,
                confirmedEmpty: inventoryStatus === 'complete' && results?.length === 0 && position !== null,
                consumers,
                opportunityScore: numberInRange(ranking?.opportunity_score, 0, 100),
                confidenceScore: numberInRange(ranking?.confidence_score, 0, 100),
                reasons: Array.isArray(ranking?.reasons)
                    ? ranking.reasons.filter((reason): reason is string => typeof reason === 'string' && !!reason.trim())
                    : [],
            },
        }
    })
}

export function formatConsumerDistance(distance: number | null): string {
    return distance === null ? 'Distance unavailable' : `${distance.toLocaleString('en', { maximumFractionDigits: 3 })} km`
}

export function formatConsumerCertainty(certainty: Consumer['certainty']): string {
    if (certainty === 'confirmed') return 'Site verified by public source'
    if (certainty === 'osm_tagged') return 'OpenStreetMap-tagged candidate'
    return 'Site verification unavailable'
}

export function formatConsumerCategory(category: Consumer['category']): string {
    if (category === 'drying') return 'Possible drying'
    return category?.replaceAll('_', ' ') ?? 'Category unavailable'
}
