// RH-45: opportunity map filters for existing consumers.
// Filtering happens in the backend (GET /consumers), so it keeps working when the inventory grows.
// The ranking is not affected: it always uses the full 10 km baseline from /facilities.
import { consumerFrom, formatConsumerCategory, SEARCH_RADIUS_KM } from './consumerMatching.ts'
import type { Consumer } from './consumerMatching'

export type CertaintyValue = 'confirmed' | 'osm_tagged' | 'unknown'

// Filters store what the user switched off, so new categories in the data are visible by default.
export type ConsumerFilters = {
    radiusKm: number
    hiddenCategories: string[]
    hiddenCertainties: CertaintyValue[]
}

export const DEFAULT_FILTERS: ConsumerFilters = { radiusKm: SEARCH_RADIUS_KM, hiddenCategories: [], hiddenCertainties: [] }
export const MIN_RADIUS_KM = 0.5
export const RADIUS_STEP_KM = 0.5

export type FilterOption = { value: string, count: number }

export type ConsumerSearch = {
    consumers: Consumer[]
    total: number
    categories: FilterOption[]
    certainties: FilterOption[]
    notes: string[]
}

export type ConsumerSearchRequest = {
    facilityId?: string
    filters: ConsumerFilters
    // Every category and verification value in the inventory, used to turn "hidden" values into the allowed ones.
    knownCategories: string[]
    knownCertainties: string[]
}

function record(value: unknown): Record<string, unknown> | undefined {
    return value && typeof value === 'object' && !Array.isArray(value)
        ? value as Record<string, unknown>
        : undefined
}

function optionsFrom(value: unknown): FilterOption[] {
    if (!Array.isArray(value)) return []
    return value.flatMap((item) => {
        const option = record(item)
        const text = typeof option?.value === 'string' ? option.value.trim() : ''
        const count = option?.count
        return text && typeof count === 'number' && Number.isInteger(count) && count >= 0
            ? [{ value: text, count }]
            : []
    })
}

export function adaptConsumerSearchResponse(payload: unknown): ConsumerSearch {
    const response = record(payload)
    if (!Array.isArray(response?.consumers)) throw new Error('Invalid consumer response')

    const consumers = response.consumers.flatMap((value) => {
        const consumer = consumerFrom(value)
        return consumer === null ? [] : [consumer]
    })
    const total = typeof response.total === 'number' && Number.isInteger(response.total) && response.total >= 0
        ? response.total
        : consumers.length
    const notes = Array.isArray(response.notes)
        ? response.notes.filter((note): note is string => typeof note === 'string' && !!note.trim())
        : []
    return {
        consumers,
        total,
        categories: optionsFrom(response.categories),
        certainties: optionsFrom(response.certainties),
        notes,
    }
}

export function isDefaultFilters(filters: ConsumerFilters): boolean {
    return filters.radiusKm === DEFAULT_FILTERS.radiusKm
        && filters.hiddenCategories.length === 0
        && filters.hiddenCertainties.length === 0
}

export function activeFilterCount(filters: ConsumerFilters): number {
    return filters.hiddenCategories.length + filters.hiddenCertainties.length
        + (filters.radiusKm === DEFAULT_FILTERS.radiusKm ? 0 : 1)
}

function allowed(known: string[], hidden: string[]): string[] | null {
    if (hidden.length === 0) return null
    return known.filter((value) => !hidden.includes(value))
}

// Builds the query. When every value of a filter is switched off nothing can match,
// so the request only fetches the area counts and the caller shows an empty list.
export function consumerSearchQuery(request: ConsumerSearchRequest): { query: URLSearchParams, nothingSelected: boolean } {
    const { facilityId, filters } = request
    const query = new URLSearchParams()
    if (facilityId) {
        query.set('facility_id', facilityId)
        if (filters.radiusKm !== SEARCH_RADIUS_KM) query.set('radius_km', String(filters.radiusKm))
    }
    const categories = allowed(request.knownCategories, filters.hiddenCategories)
    const certainties = allowed(request.knownCertainties, filters.hiddenCertainties)
    const nothingSelected = categories?.length === 0 || certainties?.length === 0
    if (!nothingSelected) {
        categories?.forEach((category) => query.append('category', category))
        certainties?.forEach((certainty) => query.append('certainty', certainty))
    }
    return { query, nothingSelected }
}

export class ConsumerSearchApiError extends Error {}

export async function fetchConsumerSearch(apiUrl: string, request: ConsumerSearchRequest, signal?: AbortSignal): Promise<ConsumerSearch> {
    const { query, nothingSelected } = consumerSearchQuery(request)
    let response: Response
    try {
        response = await fetch(`${apiUrl}/consumers${query.size ? `?${query}` : ''}`, { signal })
    } catch (cause) {
        if (signal?.aborted) throw cause
        throw new ConsumerSearchApiError('Could not reach the HeatHarvest API. Filtered consumers are unavailable.')
    }
    if (!response.ok) throw new ConsumerSearchApiError('Could not load the filtered consumers.')
    let search: ConsumerSearch
    try {
        search = adaptConsumerSearchResponse(await response.json())
    } catch {
        throw new ConsumerSearchApiError('Could not load the filtered consumers.')
    }
    return nothingSelected ? { ...search, consumers: [] } : search
}

export function toggleValue<T extends string>(values: T[], value: T): T[] {
    return values.includes(value) ? values.filter((item) => item !== value) : [...values, value]
}

export function formatCategoryChip(category: string): string {
    const label = formatConsumerCategory(category)
    return label.charAt(0).toUpperCase() + label.slice(1)
}

export function formatCertaintyChip(certainty: string): string {
    if (certainty === 'confirmed') return 'Verified site'
    if (certainty === 'osm_tagged') return 'OpenStreetMap only'
    return 'Not stated'
}

export function formatRadius(radiusKm: number): string {
    return `${radiusKm.toLocaleString('en', { maximumFractionDigits: 1 })} km`
}
