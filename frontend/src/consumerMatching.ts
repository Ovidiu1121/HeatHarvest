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

// RH-47: facility profile. Only values present in the API are shown; missing values stay null.
export type FacilityProfile = {
    operator: string | null
    facilitySourceUrl: string | null
    reported: {
        electricityMwhYear: number | null
        heatMwhYear: number | null
        reportYear: number | null
        sourceUrl: string | null
    }
    satellite: {
        sensor: string | null
        startDate: string | null
        endDate: string | null
        validObservations: number
        dataConfidence: string | null
        qualityNotes: string[]
    }
}

export type Facility = {
    id: string
    name: string
    sector: string | null
    position: Coordinates | null
    profile: FacilityProfile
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

export function consumerDisplayName(name: string): string {
    return name.replace(/\s*\(osm_(?:node|way|relation)_\d+\)$/i, '')
}

export function consumerFrom(value: unknown): Consumer | null {
    const consumer = record(value)
    const id = nonemptyText(consumer?.consumer_id)
    const name = nonemptyText(consumer?.name)
    if (!consumer || !id || !name) return null

    const distanceKm = numberInRange(consumer.distance_km, 0, Infinity)
    if (distanceKm !== null && distanceKm > SEARCH_RADIUS_KM) return null

    return {
        id,
        name: consumerDisplayName(name),
        category: nonemptyText(consumer.category),
        position: positionFrom(consumer.coordinates),
        distanceKm,
        sourceUrl: sourceUrlFrom(consumer.source_url),
        sourceName: nonemptyText(consumer.source_name),
        certainty: consumer.certainty === 'confirmed' || consumer.certainty === 'osm_tagged' ? consumer.certainty : null,
        notes: nonemptyText(consumer.notes),
    }
}

function isoDateFrom(value: unknown): string | null {
    const text = nonemptyText(value)
    return text !== null && /^\d{4}-\d{2}-\d{2}$/.test(text) ? text : null
}

function textList(value: unknown): string[] {
    return Array.isArray(value)
        ? value.filter((item): item is string => typeof item === 'string' && !!item.trim())
        : []
}

function profileFrom(facility: Record<string, unknown>): FacilityProfile {
    const industrial = record(facility.public_industrial_data)
    const satellite = record(facility.satellite_analysis)
    const reportYear = numberInRange(industrial?.report_year, 1900, 2100)
    const confidence = nonemptyText(satellite?.data_confidence)

    return {
        // From the pilot facility list (data/pilot/facilities.csv), served by the API.
        operator: nonemptyText(facility.operator),
        facilitySourceUrl: sourceUrlFrom(facility.facility_source_url),
        reported: {
            electricityMwhYear: numberInRange(industrial?.reported_electricity_mwh_per_year, 0, Infinity),
            heatMwhYear: numberInRange(industrial?.reported_heat_mwh_per_year, 0, Infinity),
            reportYear: reportYear !== null && Number.isInteger(reportYear) ? reportYear : null,
            sourceUrl: sourceUrlFrom(industrial?.source_url),
        },
        satellite: {
            sensor: nonemptyText(satellite?.sensor),
            startDate: isoDateFrom(satellite?.start_date),
            endDate: isoDateFrom(satellite?.end_date),
            validObservations: numberInRange(satellite?.valid_observations, 0, Infinity) ?? 0,
            dataConfidence: confidence === 'unknown' ? null : confidence,
            qualityNotes: textList(satellite?.quality_notes),
        },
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
            profile: profileFrom(facility),
            matching: {
                inventoryStatus,
                confirmedEmpty: inventoryStatus === 'complete' && results?.length === 0 && position !== null,
                consumers,
                opportunityScore: numberInRange(ranking?.opportunity_score, 0, 100),
                confidenceScore: numberInRange(ranking?.confidence_score, 0, 100),
                reasons: textList(ranking?.reasons),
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

export function formatReportedEnergy(value: number | null): string {
    return value === null ? 'Not reported in the available public data'
        : `${value.toLocaleString('en', { maximumSignificantDigits: 8 })} MWh/year`
}

export function formatCoordinates(position: Coordinates | null): string {
    if (!position) return 'Coordinates unavailable'
    const [latitude, longitude] = position
    return `${Math.abs(latitude).toFixed(5)}° ${latitude >= 0 ? 'N' : 'S'}, ${Math.abs(longitude).toFixed(5)}° ${longitude >= 0 ? 'E' : 'W'}`
}

export function openStreetMapUrl(position: Coordinates | null): string | null {
    if (!position) return null
    const [latitude, longitude] = position
    return `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=15/${latitude}/${longitude}`
}

export function sourceLabel(url: string): string {
    return new URL(url).hostname.replace(/^www\./, '')
}
