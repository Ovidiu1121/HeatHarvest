// Pure helpers for the assistant: merging the context slices pages publish, describing them for the context
// chip, and building the request. No React here, so the Node unit tests can import it directly.
import type { Page } from '../urlState'

export type AssistantPage = 'explore' | 'analysis' | 'compare'
export type SourceComponent =
    | 'text' | 'thermal-card' | 'evidence-card' | 'comparison-row' | 'chart-point' | 'scenario' | 'site' | 'consumer'

export type ScenarioInputsPayload = {
    thermal_power_mw: number
    hours_per_year: number
    delivered_fraction: number
    price_eur_per_mwh: number | null
}

export type ContextLabels = { facility?: string, consumer?: string, site?: string, point?: string }

// What one component publishes while it is mounted. Labels are only for the chip; they are never sent.
export type ContextSlice = {
    page?: AssistantPage
    facility_id?: string | null
    consumer_id?: string | null
    site_id?: string | null
    metric_id?: string | null
    point?: [number, number] | null
    filters?: { layer?: 'sites' | 'consumers' | 'both', consumer_radius_km?: number, site_radius_km?: number } | null
    compare_ids?: string[]
    scenario_inputs?: ScenarioInputsPayload | null
    labels?: ContextLabels
}

export type RegisteredSlice = {
    key: string
    // Only merged while this page is open. FacilityMap stays mounted (hidden) on other pages, so its slice is
    // scoped to Explore and never leaks into Analysis or Compare questions.
    scope?: AssistantPage
    priority: number
    slice: ContextSlice
}

export type Attachment = {
    text: string
    metric_id?: string | null
    facility_id?: string | null
    source_id?: 'landsat' | 'ecostress' | 'reported' | null
    unit?: string | null
    source_component: SourceComponent
    label?: string
}

export type MergedContext = Required<Pick<ContextSlice, 'page'>> & Omit<ContextSlice, 'page'>

export type HistoryTurn = { role: 'user' | 'assistant', content: string }

export type AssistantRequest = {
    request_id: string
    message: string
    history: HistoryTurn[]
    context: {
        page: AssistantPage
        facility_id: string | null
        consumer_id: string | null
        site_id: string | null
        metric_id: string | null
        point: [number, number] | null
        filters: ContextSlice['filters'] | null
        compare_ids: string[]
        scenario_inputs: ScenarioInputsPayload | null
        selection: Omit<Attachment, 'label'> | null
    }
    language_hint: 'ro' | 'en' | null
}

export const MAX_MESSAGE = 2000
export const MAX_SELECTION = 1000
export const MAX_HISTORY_TURNS = 6
export const MAX_HISTORY_CHARS = 6000

const PAGE_IDS: Record<Page, AssistantPage> = { Explore: 'explore', 'Opportunity Analysis': 'analysis', 'Compare & Audit': 'compare' }
export const PAGE_NAMES: Record<AssistantPage, string> = { explore: 'Explore', analysis: 'Opportunity Analysis', compare: 'Compare & Audit' }
const ID = /^[A-Za-z0-9_-]{1,64}$/

// Legacy summary fields carry the RH-10 indicators; the backend knows only the indicator ids.
const LEGACY_METRICS: Record<string, string> = {
    mean_anomaly_c: 'mean_p99_lst_contrast',
    anomaly_frequency: 'p99_lst_contrast_frequency',
}
export const METRIC_LABELS: Record<string, string> = {
    mean_p99_lst_contrast: 'Mean temperature contrast',
    p99_lst_contrast_frequency: 'Anomaly frequency',
    valid_observations: 'Valid observations',
    data_confidence: 'Data confidence',
    analysis_period: 'Analysis period',
    opportunity_score: 'Opportunity score',
    confidence_score: 'Confidence score',
    median_of_scene_median_lst_contrasts: 'ECOSTRESS median contrast',
    reported_energy: 'Reported energy',
    estimated_delivered_mwh_year: 'Estimated delivered energy',
    indicative_gross_energy_value_eur_year: 'Indicative gross energy value',
    chart_point: 'Chart point',
}

export function assistantPage(page: Page): AssistantPage {
    return PAGE_IDS[page]
}

export function normalizeMetricId(metric: string | null | undefined): string | null {
    if (!metric) return null
    const id = LEGACY_METRICS[metric] ?? metric
    return id in METRIC_LABELS ? id : null
}

function validId(value: string | null | undefined): string | null {
    return value && ID.test(value) ? value : null
}

// Lower priority first; the page comes from the slice that sets it (App).
export function mergeSlices(slices: RegisteredSlice[], fallbackPage: AssistantPage = 'explore'): MergedContext {
    const page = [...slices].sort((a, b) => a.priority - b.priority).reduce<AssistantPage | undefined>(
        (current, entry) => entry.slice.page ?? current, undefined) ?? fallbackPage
    const merged: MergedContext = { page }
    const ordered = slices.filter((entry) => !entry.scope || entry.scope === page).sort((a, b) => a.priority - b.priority)
    for (const { slice } of ordered) {
        for (const [key, value] of Object.entries(slice) as [keyof ContextSlice, unknown][]) {
            if (key === 'page' || value === undefined) continue
            if (key === 'labels') {
                merged.labels = { ...merged.labels, ...(value as ContextLabels) }
            } else {
                (merged as Record<string, unknown>)[key] = value
            }
        }
    }
    return merged
}

function truncate(text: string, length: number): string {
    return text.length > length ? `${text.slice(0, length - 1)}…` : text
}

export function describeContext(context: MergedContext, attachment: Attachment | null): string {
    const parts = [PAGE_NAMES[context.page]]
    const facility = attachment?.facility_id && attachment.facility_id !== context.facility_id
        ? attachment.facility_id : context.labels?.facility ?? context.facility_id
    if (facility) parts.push(facility)
    if (context.page === 'explore') {
        if (context.consumer_id) parts.push(context.labels?.consumer ?? 'Selected consumer')
        if (context.site_id) parts.push(context.labels?.site ? `Site ${context.labels.site}` : 'Selected site')
        if (context.point && !context.consumer_id) parts.push('Map point')
        if (context.scenario_inputs) parts.push('Your scenario')
    }
    const metric = normalizeMetricId(attachment?.metric_id ?? context.metric_id)
    if (metric) parts.push(METRIC_LABELS[metric])
    return parts.join(' · ')
}

export function describeAttachment(attachment: Attachment): string {
    return attachment.label ?? `Selected: “${truncate(attachment.text, 60)}”`
}

export function trimHistory(turns: HistoryTurn[]): HistoryTurn[] {
    const recent = turns.slice(-MAX_HISTORY_TURNS).map((turn) => ({ ...turn, content: truncate(turn.content, MAX_MESSAGE) }))
    let total = recent.reduce((sum, turn) => sum + turn.content.length, 0)
    while (recent.length > 0 && total > MAX_HISTORY_CHARS) {
        total -= recent.shift()!.content.length
    }
    return recent
}

export function detectLanguage(text: string): 'ro' | 'en' | null {
    if (/[ăâîșşțţ]/i.test(text) || /\b(ce|cum|de ce|este|sunt|care|pentru|unde|inseamna|asta|acest|aceasta)\b/i.test(text)) return 'ro'
    return /[a-z]/i.test(text) ? 'en' : null
}

// Radii the backend accepts (0 < r ≤ 50 km); anything else is left out rather than failing the question.
function cleanFilters(filters: ContextSlice['filters']): ContextSlice['filters'] | null {
    if (!filters) return null
    const radius = (value: number | undefined) => value !== undefined && Number.isFinite(value) && value > 0 && value <= 50 ? value : undefined
    const cleaned = { layer: filters.layer, consumer_radius_km: radius(filters.consumer_radius_km), site_radius_km: radius(filters.site_radius_km) }
    return Object.fromEntries(Object.entries(cleaned).filter(([, value]) => value !== undefined))
}

export function buildRequest(input: {
    requestId: string
    message: string
    history: HistoryTurn[]
    context: MergedContext
    attachment: Attachment | null
}): AssistantRequest {
    const { context, attachment } = input
    const message = truncate(input.message.trim(), MAX_MESSAGE)
    let selection: AssistantRequest['context']['selection'] = null
    if (attachment && attachment.text.trim()) {
        selection = {
            text: truncate(attachment.text.trim(), MAX_SELECTION),
            metric_id: normalizeMetricId(attachment.metric_id),
            facility_id: validId(attachment.facility_id),
            source_id: attachment.source_id ?? null,
            unit: attachment.unit ? truncate(attachment.unit, 16) : null,
            source_component: attachment.source_component,
        }
    }
    const explore = context.page === 'explore'
    return {
        request_id: input.requestId,
        message,
        history: trimHistory(input.history),
        context: {
            page: context.page,
            facility_id: validId(selection?.facility_id ?? context.facility_id),
            consumer_id: explore ? validId(context.consumer_id) : null,
            site_id: explore ? validId(context.site_id) : null,
            metric_id: normalizeMetricId(selection?.metric_id ?? context.metric_id),
            point: explore ? context.point ?? null : null,
            filters: explore ? cleanFilters(context.filters) : null,
            compare_ids: (context.compare_ids ?? []).map(validId).filter((id): id is string => id !== null).slice(0, 5),
            scenario_inputs: explore ? context.scenario_inputs ?? null : null,
            selection,
        },
        language_hint: detectLanguage(message),
    }
}

// One request at a time: a response is shown only if it answers the latest request.
export function isCurrentResponse(responseId: string, latestId: string | null): boolean {
    return latestId !== null && responseId === latestId
}
