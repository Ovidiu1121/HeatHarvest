// RH-34: multi-source evidence for the Opportunity Analysis page.
// Reads GET /facilities/{id}/evidence (RH-31 contract). Each source is kept separate:
// values from different sensors are never averaged or presented as interchangeable.

export type ValueClass = 'measured' | 'satellite_derived' | 'modeled' | 'reanalysis' | 'reported' | 'assumption_based'
export type SourceAvailability = 'missing' | 'unavailable' | 'incomplete' | 'complete'

export type EvidenceValue = {
    id: string
    indicator: string
    value: number | null
    reason: string | null
    unit: string | null
    valueClass: ValueClass | null
    thresholdC: number | null
    definition: string | null
}

type CohortMetadata = {
    startDate: string | null
    endDate: string | null
    observationDate: string | null
    observationCount: number | null
    confidence: string | null
    validation: string | null
    timeClass: string | null
    nominalResolutionM: number | null
    gridSpacingM: number | null
    limitations: string[]
    sourceName: string | null
    product: string | null
    url: string | null
    attribution: string | null
    support: string | null
    reference: string | null
}

export type EvidenceCohort = { metadata: CohortMetadata, values: EvidenceValue[] }

export type SourceEvidence = {
    id: string
    availability: SourceAvailability
    reason: string | null
    coverage: string | null
    invalid: boolean
    cohorts: EvidenceCohort[]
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

function resolution(value: unknown): number | null {
    const metres = finite(value)
    return metres !== null && metres > 0 ? metres : null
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

function readRecord(raw: unknown, sourceId: string, facilityId: string) {
    const item = record(raw)
    const id = text(item?.evidence_id)
    const indicator = text(item?.indicator)
    const source = record(item?.source)
    const scope = record(item?.scope)
    if (!item || !id || !indicator || item.publication_status !== 'approved' ||
        source?.id !== sourceId || scope?.kind !== 'facility' || scope.id !== facilityId) return null

    const value = finite(item.value)
    const unit = text(item.unit)
    const valueClass = VALUE_CLASSES.find((option) => option === item.value_class) ?? null
    const reason = text(item.reason)
    if (item.availability === 'available') {
        if (value === null || !unit || !valueClass || item.reason != null) return null
    } else {
        if (item.availability !== 'missing' && item.availability !== 'unavailable') return null
        if (item.value !== null || !reason) return null
    }

    const time = record(item.time)
    const quality = record(item.quality)
    const processing = record(item.processing)
    const thermal = record(item.thermal)
    const count = finite(item.valid_observation_count, 0)
    const version = text(source.product_version)
    const metadata: CohortMetadata = {
        startDate: isoDate(time?.start_date),
        endDate: isoDate(time?.end_date),
        observationDate: isoDate(time?.observation_date) ?? isoDate(text(time?.acquired_at)?.slice(0, 10)),
        observationCount: count !== null && Number.isInteger(count) ? count : null,
        confidence: text(quality?.confidence),
        validation: text(quality?.validation_status),
        timeClass: text(thermal?.time_class),
        nominalResolutionM: resolution(scope.nominal_resolution_m),
        gridSpacingM: resolution(scope.grid_spacing_m),
        limitations: texts(quality?.limitations),
        sourceName: text(source.name),
        product: [text(source.product_id), version && `v${version}`].filter(Boolean).join(' ') || null,
        url: httpUrl(source.url),
        attribution: text(record(item.provenance)?.attribution),
        support: text(scope.support),
        reference: text(record(processing?.reference_area)?.definition),
    }
    const evidence: EvidenceValue = {
        id, indicator, value, reason, unit, valueClass,
        thresholdC: finite(thermal?.threshold_c),
        definition: text(processing?.definition),
    }
    // RH-10 publishes two indicators for the same scenes. Definitions belong to
    // individual indicators; all other method, scope and lineage fields must match.
    const sharedLandsat = sourceId === 'landsat' && item.level === 'summary' &&
        (indicator === 'mean_p99_lst_contrast' || indicator === 'p99_lst_contrast_frequency') &&
        metadata.startDate && metadata.endDate && metadata.observationCount !== null && processing?.method_id
    const group = sharedLandsat
        ? JSON.stringify([source, scope, time, quality, thermal, item.provenance, item.valid_observation_count,
            { ...processing, definition: undefined }])
        : JSON.stringify(id)
    return { evidence, metadata, group }
}

function sourceFrom(raw: unknown, facilityId: string, seenIds: Set<string>): SourceEvidence {
    const source = record(raw)
    const id = text(source?.source_id)
    const availability = AVAILABILITIES.find((option) => option === source?.availability)
    if (!source || !id || !availability) throw new Error('Invalid evidence source')

    const coverageScope = record(source.coverage_scope)
    const coverage = text(coverageScope?.description)
    const reason = text(source.reason)
    const records: unknown[] = Array.isArray(source.records) ? source.records : []
    const unpublished = availability === 'missing' || availability === 'unavailable'
    const completeCoverage = coverage !== null && text(coverageScope?.artifact_ref) !== null
    let invalid = !Array.isArray(source.records)
    if (availability === 'complete') invalid ||= !completeCoverage || source.reason != null
    else invalid ||= reason === null
    if (unpublished) invalid ||= records.length > 0 || source.coverage_scope != null || source.approval_ref != null
    const cohorts = new Map<string, EvidenceCohort>()
    if (!unpublished) {
        for (const rawRecord of records) {
            const parsed = readRecord(rawRecord, id, facilityId)
            if (!parsed || seenIds.has(parsed.evidence.id)) {
                invalid = true
                continue
            }
            const { group, metadata, evidence } = parsed
            seenIds.add(evidence.id)
            if (availability === 'complete' && evidence.value === null) invalid = true
            const cohort = cohorts.get(group)
            if (cohort) cohort.values.push(evidence)
            else cohorts.set(group, { metadata, values: [evidence] })
        }
    }
    return { id, availability, reason, coverage, invalid, cohorts: [...cohorts.values()] }
}

export function adaptEvidenceResponse(payload: unknown, expectedFacilityId?: string): FacilityEvidence {
    const response = record(payload)
    const facilityId = text(response?.facility_id)
    if (response?.schema_version !== 1 || !facilityId || !Array.isArray(response.sources) ||
        (expectedFacilityId !== undefined && facilityId !== expectedFacilityId)) throw new Error('Invalid evidence response')
    const seenIds = new Set<string>()
    const sources = response.sources.map((item) => sourceFrom(item, facilityId, seenIds))
    if (new Set(sources.map((source) => source.id)).size !== sources.length) throw new Error('Duplicate evidence source')
    return { facilityId, sources }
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
        return adaptEvidenceResponse(await response.json(), facilityId)
    } catch {
        throw new EvidenceApiError('Could not load the evidence for this facility.')
    }
}

export function formatSourceName(sourceId: string): string {
    if (sourceId === 'landsat') return 'Landsat'
    if (sourceId === 'ecostress') return 'ECOSTRESS'
    return sourceId.replaceAll('_', ' ')
}

export function formatSourceStatus(availability: string | undefined): string {
    switch (availability) {
        case 'complete': return 'Available'
        case 'incomplete': return 'Partly available'
        case 'missing': return 'Not published yet'
        case 'unavailable': return 'Unavailable'
        default: return 'Status not reported'
    }
}

// Plain-language names for the published indicators; unknown indicators keep a readable form of their id.
export function formatIndicator(item: Pick<EvidenceValue, 'indicator' | 'thresholdC'>): string {
    switch (item.indicator) {
        case 'mean_p99_lst_contrast':
            return 'Mean p99 surface temperature contrast'
        case 'p99_lst_contrast_frequency':
            return item.thresholdC === null
                ? 'Share of observations with a clear contrast'
                : `Share of observations at least ${item.thresholdC.toLocaleString('en')} °C warmer`
        case 'median_lst_contrast':
            return 'Median surface temperature contrast (one scene)'
        case 'median_of_scene_median_lst_contrasts':
            return 'Median of scene-median surface temperature contrasts'
        default:
            return item.indicator.replaceAll('_', ' ').replace(/^./, (first) => first.toUpperCase())
    }
}

export function formatEvidenceValue(item: Pick<EvidenceValue, 'value' | 'unit'>): string {
    if (item.value === null) return 'Not available'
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

export function formatPeriod(item: Pick<CohortMetadata, 'startDate' | 'endDate' | 'observationDate'>): string {
    if (item.observationDate) return item.observationDate
    if (item.startDate && item.endDate) return `${item.startDate} to ${item.endDate}`
    if (item.startDate) return `From ${item.startDate} (end not stated)`
    if (item.endDate) return `Through ${item.endDate} (start not stated)`
    return 'Period not stated'
}
