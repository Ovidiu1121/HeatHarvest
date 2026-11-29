// RH-34: multi-source evidence for the Opportunity Analysis page.
// Reads GET /facilities/{id}/evidence (RH-31 contract). Each source is kept separate:
// values from different sensors are never averaged or presented as interchangeable.

export type ValueClass = 'measured' | 'satellite_derived' | 'modeled' | 'reanalysis' | 'reported' | 'assumption_based'
export type SourceAvailability = 'missing' | 'unavailable' | 'incomplete' | 'complete'

export type EvidenceValue = {
    id: string
    indicator: string
    value: number
    unit: string | null
    valueClass: ValueClass | null
    level: 'summary' | 'observation'
    startDate: string | null
    endDate: string | null
    observationDate: string | null
    observationCount: number | null
    confidence: string | null
    timeClass: string | null
    thresholdC: number | null
    nominalResolutionM: number | null
    definition: string | null
    limitations: string[]
    attribution: string | null
}

export type SourceEvidence = {
    id: string
    name: string
    product: string | null
    url: string | null
    availability: SourceAvailability
    reason: string | null
    values: EvidenceValue[]
}

export type FacilityEvidence = {
    facilityId: string
    sources: SourceEvidence[]
}

const VALUE_CLASSES: ValueClass[] = ['measured', 'satellite_derived', 'modeled', 'reanalysis', 'reported', 'assumption_based']
const AVAILABILITIES: SourceAvailability[] = ['missing', 'unavailable', 'incomplete', 'complete']

function record(value: unknown): Record<string, unknown> | undefined {
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined
}

function text(value: unknown): string | null {
    return typeof value === 'string' ? value.trim() || null : null
}

function finite(value: unknown, min = -Infinity): number | null {
    return typeof value === 'number' && Number.isFinite(value) && value >= min ? value : null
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

function texts(value: unknown): string[] {
    return Array.isArray(value) ? value.flatMap((item) => text(item) ?? []) : []
}

// Only approved, available values are shown; drafts and research records stay out of the interface.
function valueFrom(value: unknown): EvidenceValue | null {
    const item = record(value)
    const id = text(item?.evidence_id)
    const indicator = text(item?.indicator)
    const number = finite(item?.value)
    if (!item || !id || !indicator || number === null) return null
    if (item.availability !== 'available' || item.publication_status !== 'approved') return null

    const time = record(item.time)
    const quality = record(item.quality)
    const processing = record(item.processing)
    const thermal = record(item.thermal)
    const scope = record(item.scope)
    const provenance = record(item.provenance)
    const valueClass = VALUE_CLASSES.find((option) => option === item.value_class) ?? null
    const count = finite(item.valid_observation_count, 0)
    const acquiredAt = text(time?.acquired_at)

    return {
        id,
        indicator,
        value: number,
        unit: text(item.unit),
        valueClass,
        level: item.level === 'observation' ? 'observation' : 'summary',
        startDate: isoDate(time?.start_date),
        endDate: isoDate(time?.end_date),
        observationDate: isoDate(time?.observation_date) ?? (acquiredAt ? isoDate(acquiredAt.slice(0, 10)) : null),
        observationCount: count !== null && Number.isInteger(count) ? count : null,
        confidence: text(quality?.confidence),
        timeClass: text(thermal?.time_class),
        thresholdC: finite(thermal?.threshold_c),
        nominalResolutionM: finite(scope?.nominal_resolution_m, 0),
        definition: text(processing?.definition),
        limitations: texts(quality?.limitations),
        attribution: text(provenance?.attribution),
    }
}

function sourceFrom(value: unknown): SourceEvidence | null {
    const source = record(value)
    const id = text(source?.source_id)
    if (!source || !id) return null
    const records = Array.isArray(source.records) ? source.records : []
    const details = record(record(records[0])?.source)
    const availability = AVAILABILITIES.find((option) => option === source.availability) ?? 'unavailable'
    const product = [text(details?.product_id), text(details?.product_version) && `v${text(details?.product_version)}`]
        .filter(Boolean).join(' ')

    return {
        id,
        name: text(details?.name) ?? formatSourceName(id),
        product: product || null,
        url: httpUrl(details?.url),
        availability,
        reason: text(source.reason),
        values: records.flatMap((item) => valueFrom(item) ?? []),
    }
}

export function adaptEvidenceResponse(payload: unknown): FacilityEvidence {
    const response = record(payload)
    const facilityId = text(response?.facility_id)
    if (!response || !facilityId || !Array.isArray(response.sources)) throw new Error('Invalid evidence response')
    return { facilityId, sources: response.sources.flatMap((item) => sourceFrom(item) ?? []) }
}

export class EvidenceApiError extends Error {}

export async function fetchFacilityEvidence(apiUrl: string, facilityId: string, signal?: AbortSignal): Promise<FacilityEvidence> {
    let response: Response
    try {
        response = await fetch(`${apiUrl}/facilities/${encodeURIComponent(facilityId)}/evidence`, { signal })
    } catch (cause) {
        if (signal?.aborted) throw cause
        throw new EvidenceApiError('Could not reach the HeatHarvest API. Evidence by source is unavailable.')
    }
    if (response.status === 404) throw new EvidenceApiError('This facility is not in the published catalog.')
    if (!response.ok) throw new EvidenceApiError('Could not load the evidence for this facility.')
    try {
        return adaptEvidenceResponse(await response.json())
    } catch {
        throw new EvidenceApiError('Could not load the evidence for this facility.')
    }
}

export function formatSourceName(sourceId: string): string {
    if (sourceId === 'landsat') return 'Landsat'
    if (sourceId === 'ecostress') return 'ECOSTRESS'
    return sourceId.replaceAll('_', ' ')
}

export function formatSourceStatus(availability: SourceAvailability): string {
    switch (availability) {
        case 'complete': return 'Available'
        case 'incomplete': return 'Partly available'
        case 'missing': return 'Not published yet'
        default: return 'Unavailable'
    }
}

// Plain-language names for the published indicators; unknown indicators keep a readable form of their id.
export function formatIndicator(item: Pick<EvidenceValue, 'indicator' | 'thresholdC'>): string {
    switch (item.indicator) {
        case 'mean_p99_lst_contrast':
            return 'Mean surface temperature contrast'
        case 'p99_lst_contrast_frequency':
            return item.thresholdC === null
                ? 'Share of observations with a clear contrast'
                : `Share of observations at least ${item.thresholdC.toLocaleString('en')} °C warmer`
        case 'median_lst_contrast':
            return 'Median surface temperature contrast (one scene)'
        case 'median_of_scene_median_lst_contrasts':
            return 'Median surface temperature contrast across scenes'
        default:
            return item.indicator.replaceAll('_', ' ').replace(/^./, (first) => first.toUpperCase())
    }
}

export function formatEvidenceValue(item: Pick<EvidenceValue, 'value' | 'unit'>): string {
    if (item.unit === '1') return `${(item.value * 100).toLocaleString('en', { maximumFractionDigits: 1 })}%`
    const number = item.value.toLocaleString('en', { maximumFractionDigits: 2 })
    if (item.unit === '°C' || item.unit === 'K') return `${item.value > 0 ? '+' : ''}${number} ${item.unit}`
    return item.unit ? `${number} ${item.unit}` : number
}

export function formatValueClass(valueClass: ValueClass | null): string {
    switch (valueClass) {
        case 'measured': return 'Measured'
        case 'satellite_derived': return 'Satellite-derived'
        case 'modeled': return 'Modelled'
        case 'reanalysis': return 'Reanalysis'
        case 'reported': return 'Reported'
        case 'assumption_based': return 'Assumed'
        default: return 'Type not stated'
    }
}

export function formatPeriod(item: Pick<EvidenceValue, 'startDate' | 'endDate' | 'observationDate'>): string {
    if (item.observationDate) return item.observationDate
    if (item.startDate && item.endDate) return `${item.startDate} to ${item.endDate}`
    return 'Period not stated'
}

// Limitations repeated on every value of a source are listed once for the source.
export function sourceLimitations(source: SourceEvidence): string[] {
    const seen = new Set<string>()
    return source.values.flatMap((item) => item.limitations).filter((note) => !seen.has(note) && !!seen.add(note))
}
