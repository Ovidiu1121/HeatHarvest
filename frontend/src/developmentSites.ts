import type { Feature, MultiPolygon, Polygon } from 'geojson'

export const MAX_SITE_RADIUS_KM = 10
export const SITE_RADIUS_STEP_KM = 0.01
export const SITE_TIER_LABELS = {
    priority_recent_visual_review: 'Preliminary priority with recent visual observations',
    priority_historical_reference_only: 'Preliminary priority with historical reference only',
    infrastructure_review_required: 'Additional infrastructure review required',
    hydrography_review_required: 'Additional hydrography review required',
    visual_additional_review_required: 'Additional visual review required',
    visual_review_pending: 'Visual review pending',
}

type SiteTier = keyof typeof SITE_TIER_LABELS
type SiteStatus = 'priority' | 'review'
export type SiteFilters = {
    radiusKm: number
    screening: SiteStatus | 'both'
    minArea: string
    maxArea: string
}

export const DEFAULT_SITE_FILTERS: SiteFilters = {
    radiusKm: MAX_SITE_RADIUS_KM,
    screening: 'priority',
    minArea: '',
    maxArea: '',
}

type Association = { facility_id: string, distance_km: number }
export type Attribution = { name: string, url: string }
type CurrentReview = ReturnType<typeof readCurrentReview>
type HistoricalReview = ReturnType<typeof readHistoricalReview>

export type DevelopmentSite = Feature<Polygon | MultiPolygon, {
    candidate_id: string
    area_ha: number | null
    land_use: string | null
    status: SiteStatus
    final_preliminary_tier: SiteTier
    screening: ReturnType<typeof readScreening>
    visual_review_status: string | null
    current_visual_review: CurrentReview | null
    historical_review: HistoricalReview | null
    review_reasons: string[]
    associations: Association[] | null
    final_clearance_status: string | null
}>

export type DevelopmentSites = {
    features: DevelopmentSite[]
    counts: Record<SiteStatus, number>
    radius_km: number | null
    max_association_radius_km: number | null
    data_status: 'available' | 'partial'
    attribution: Attribution[]
    notes: string[]
}

function record(value: unknown): Record<string, unknown> | undefined {
    return value && typeof value === 'object' && !Array.isArray(value)
        ? value as Record<string, unknown>
        : undefined
}

function text(value: unknown): string | null {
    return typeof value === 'string' && value.trim() ? value : null
}

function texts(value: unknown): string[] {
    return Array.isArray(value) ? value.flatMap((item) => text(item) ?? []) : []
}

function number(value: unknown, maximum = Number.MAX_VALUE, minimum = 0): number | null {
    return typeof value === 'number' && Number.isFinite(value) && value >= minimum && value <= maximum ? value : null
}

function bool(value: unknown): boolean | null {
    return typeof value === 'boolean' ? value : null
}

function date(value: unknown): string | null {
    return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null
}

function readScreening(value: unknown) {
    const data = record(value)
    return {
        worldcover_status: text(data?.worldcover_status),
        dynamic_world_status: text(data?.dynamic_world_status),
        road_status: text(data?.road_status),
        road_access_status: text(data?.road_access_status),
        terrain_status: text(data?.terrain_status),
        flood_status: text(data?.flood_status),
        flood_hazard_status: text(data?.flood_hazard_status),
        infrastructure_status: text(data?.infrastructure_status),
        hydrography_status: text(data?.hydrography_status),
        worldcover_crop_pct: number(data?.worldcover_crop_pct, 100),
        worldcover_grass_pct: number(data?.worldcover_grass_pct, 100),
        worldcover_bare_pct: number(data?.worldcover_bare_pct, 100),
        area_at_or_below_5_deg_pct: number(data?.area_at_or_below_5_deg_pct, 100),
        flood_nodata_pct: number(data?.flood_nodata_pct, 100),
        road_distance_m: number(data?.road_distance_m),
        mean_slope_deg: number(data?.mean_slope_deg, 90),
        protected_areas_passed: bool(data?.protected_areas_passed),
        protected_area_overlap_ha: number(data?.protected_area_overlap_ha),
        flood_return_period_years: number(data?.flood_return_period_years),
        electrical_network: text(data?.electrical_network),
    }
}

function readCurrentReview(data: Record<string, unknown>) {
    return {
        review_date: date(data.review_date),
        sentinel2_status: text(data.sentinel2_status),
        anar_f100_status: text(data.anar_f100_status),
        anar_f100_layer_confirmation: text(data.anar_f100_layer_confirmation),
        anar_exact_polygon_overlay: bool(data.anar_exact_polygon_overlay),
        anar_model_coverage_confirmed: bool(data.anar_model_coverage_confirmed),
    }
}

function readHistoricalReview(data: Record<string, unknown>) {
    return {
        review_date: date(data.review_date),
        sentinel2_status: text(data.sentinel2_status),
        anar_f100_status: text(data.anar_f100_status),
        geometry_iou_pct: number(data.geometry_iou_pct, 100),
    }
}

function isRing(value: unknown): value is [number, number][] {
    if (!Array.isArray(value) || value.length < 4 ||
        !value.every((item: unknown) => Array.isArray(item) && item.length === 2 &&
            number(item[0], 180, -180) !== null && number(item[1], 90, -90) !== null)) return false
    const first = value[0]
    const last = value[value.length - 1]
    return first[0] === last[0] && first[1] === last[1] &&
        new Set(value.map((position) => position.join(','))).size >= 3
}

function isPolygon(value: unknown): value is Polygon['coordinates'] {
    return Array.isArray(value) && value.length > 0 && value.every(isRing)
}

export function readPolygonGeometry(value: unknown): DevelopmentSite['geometry'] | null {
    const data = record(value)
    const coordinates = data?.coordinates
    if (data?.type === 'Polygon' && isPolygon(coordinates)) return { type: 'Polygon', coordinates }
    if (data?.type === 'MultiPolygon' && Array.isArray(coordinates) && coordinates.length > 0 && coordinates.every(isPolygon)) {
        return { type: 'MultiPolygon', coordinates }
    }
    return null
}

function isSiteTier(value: unknown): value is SiteTier {
    return typeof value === 'string' && Object.hasOwn(SITE_TIER_LABELS, value)
}

function readAssociations(value: unknown): Association[] | null {
    if (!Array.isArray(value)) return null
    const items = value.flatMap((item) => {
        const data = record(item)
        const facility_id = text(data?.facility_id)
        const distance_km = number(data?.distance_km, MAX_SITE_RADIUS_KM)
        return facility_id && distance_km !== null ? [{ facility_id, distance_km }] : []
    })
    return items.length === value.length ? items : null
}

function readFeature(value: unknown): DevelopmentSite | null {
    const data = record(value)
    const properties = record(data?.properties)
    if (data?.type !== 'Feature' || !properties) return null
    const geometry = readPolygonGeometry(data.geometry)
    const id = text(properties.candidate_id)
    const { status, final_preliminary_tier: tier } = properties
    if (!geometry || !id || !isSiteTier(tier) || (status !== 'priority' && status !== 'review')) return null
    if ((status === 'priority') !== tier.startsWith('priority_')) return null
    const current = record(properties.current_visual_review)
    const historical = record(properties.historical_review)
    return {
        type: 'Feature',
        geometry,
        properties: {
            candidate_id: id,
            area_ha: number(properties.area_ha),
            land_use: text(properties.land_use),
            status,
            final_preliminary_tier: tier,
            screening: readScreening(properties.screening),
            visual_review_status: text(properties.visual_review_status),
            current_visual_review: current ? readCurrentReview(current) : null,
            historical_review: historical ? readHistoricalReview(historical) : null,
            review_reasons: texts(properties.review_reasons),
            associations: readAssociations(properties.associations),
            final_clearance_status: text(properties.final_clearance_status),
        },
    }
}

function readAttribution(value: unknown): Attribution[] {
    if (!Array.isArray(value)) return []
    return value.flatMap((item) => {
        const source = record(item)
        const name = text(source?.name)
        const url = text(source?.url)
        if (!name || !url) return []
        try {
            const parsed = new URL(url)
            return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? [{ name, url }] : []
        } catch {
            return []
        }
    })
}

export function adaptDevelopmentSites(payload: unknown): DevelopmentSites {
    const data = record(payload)
    if (data?.type !== 'FeatureCollection' || !Array.isArray(data.features) ||
        (data.data_status !== 'available' && data.data_status !== 'partial') ||
        data.distance_method !== 'minimum_polygon_to_facility_footprint') {
        throw new Error('Invalid development site response.')
    }
    const seen = new Set<string>()
    const features = data.features.flatMap((value) => {
        const feature = readFeature(value)
        if (!feature || seen.has(feature.properties.candidate_id)) return []
        seen.add(feature.properties.candidate_id)
        return [feature]
    })
    const counts = record(data.counts)
    return {
        features,
        counts: { priority: number(counts?.priority) ?? 0, review: number(counts?.review) ?? 0 },
        radius_km: number(data.radius_km, MAX_SITE_RADIUS_KM),
        max_association_radius_km: number(data.max_association_radius_km, MAX_SITE_RADIUS_KM),
        data_status: data.data_status === 'partial' || features.length !== data.features.length ? 'partial' : 'available',
        attribution: readAttribution(data.attribution),
        notes: texts(data.notes),
    }
}

export function siteAreaError(filters: SiteFilters): string | null {
    const min = filters.minArea === '' ? null : number(Number(filters.minArea))
    const max = filters.maxArea === '' ? null : number(Number(filters.maxArea))
    if ((filters.minArea !== '' && min === null) || (filters.maxArea !== '' && max === null)) {
        return 'Enter a non-negative area.'
    }
    return min !== null && max !== null && min > max ? 'Maximum area must be at least the minimum area.' : null
}

export function formatDevelopmentSiteRadius(radiusKm: number): string {
    return `${radiusKm.toLocaleString('en', { maximumFractionDigits: 2 })} km`
}

export function buildDevelopmentSiteQuery(facilityId: string, filters: SiteFilters): URLSearchParams {
    const query = new URLSearchParams()
    if (facilityId) {
        query.set('facility_id', facilityId)
        if (filters.radiusKm !== MAX_SITE_RADIUS_KM) query.set('radius_km', String(filters.radiusKm))
    }
    if (filters.screening === 'both') query.append('status', 'priority')
    if (filters.screening !== 'priority') query.append('status', 'review')
    if (filters.minArea !== '') query.set('min_area_ha', filters.minArea)
    if (filters.maxArea !== '') query.set('max_area_ha', filters.maxArea)
    return query
}

export async function fetchDevelopmentSites(apiUrl: string, query: URLSearchParams, signal?: AbortSignal): Promise<DevelopmentSites> {
    const response = await fetch(`${apiUrl}/development-sites${query.size ? `?${query}` : ''}`, { signal })
    if (!response.ok) throw new Error('Development site data is unavailable.')
    return adaptDevelopmentSites(await response.json())
}
