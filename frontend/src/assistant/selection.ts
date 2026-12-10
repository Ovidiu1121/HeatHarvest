// Pure rules for the "Ask AI Assistant" selection action. DOM access is limited to `closest` and
// `getAttribute`, so the unit tests can pass small stand-in objects.
import { MAX_SELECTION, normalizeMetricId } from './assistantContext.ts'
import type { Attachment, SourceComponent } from './assistantContext'

type ElementLike = {
    closest(selector: string): ElementLike | null
    getAttribute(name: string): string | null
}

// Never offer the action inside these: form fields, the map, the assistant itself, or opted-out areas.
export const BLOCKED_SELECTOR = [
    'input', 'textarea', 'select', 'button', '[contenteditable=""]', '[contenteditable="true"]',
    '.leaflet-container', '.leaflet-control', '.assistant-panel', '.assistant-selection-action', 'iframe',
    '[data-assistant-ignore]',
].join(',')

const DATA_SELECTOR = '[data-assistant-metric],[data-assistant-facility],[data-assistant-source],[data-assistant-site],[data-assistant-consumer]'
const COMPONENTS: SourceComponent[] = ['text', 'thermal-card', 'evidence-card', 'comparison-row', 'chart-point', 'scenario', 'site', 'consumer']
const SOURCES = ['landsat', 'ecostress', 'reported'] as const

export function cleanSelectionText(raw: string): string | null {
    const text = raw.replace(/\s+/g, ' ').trim()
    if (text.length < 2 || !/[\p{L}\p{N}]/u.test(text)) return null
    return text.length > MAX_SELECTION ? text.slice(0, MAX_SELECTION) : text
}

export function selectionAllowed(start: ElementLike | null, end: ElementLike | null, main: ElementLike | null): boolean {
    if (!start || !end || !main) return false
    for (const element of [start, end]) {
        if (element.closest('#main') !== main) return false
        if (element.closest(BLOCKED_SELECTOR)) return false
    }
    return true
}

// Structured context from the nearest element that carries data-assistant-* attributes.
export function attachmentFor(text: string, element: ElementLike | null): Attachment {
    const holder = element?.closest(DATA_SELECTOR) ?? null
    const read = (name: string) => holder?.getAttribute(`data-assistant-${name}`) || null
    const component = read('component') as SourceComponent | null
    const source = read('source')
    return {
        text,
        metric_id: normalizeMetricId(read('metric')),
        facility_id: read('facility'),
        source_id: SOURCES.find((value) => value === source) ?? null,
        unit: read('unit'),
        source_component: component && COMPONENTS.includes(component) ? component : 'text',
    }
}

export type Rect = { top: number, bottom: number, left: number, right: number }

// Above the end of the selection (below it on touch screens, clear of the native copy menu), inside the viewport.
export function actionPosition(rect: Rect, viewport: { width: number, height: number }, touch: boolean,
    size = { width: 150, height: 34 }): { top: number, left: number } {
    const gap = 8
    let top = touch ? rect.bottom + gap + 24 : rect.top - size.height - gap
    if (top < gap) top = rect.bottom + gap
    if (top + size.height > viewport.height - gap) top = Math.max(gap, rect.top - size.height - gap)
    const left = Math.min(Math.max(gap, rect.right - size.width / 2), viewport.width - size.width - gap)
    return { top: Math.round(top), left: Math.round(Math.max(gap, left)) }
}

// data-assistant-* attributes for an element, so a text selection inside it carries structured context.
export function assistantAttributes(values: {
    metric?: string, facility?: string, unit?: string, source?: string, site?: string, consumer?: string, component?: SourceComponent,
}): Record<string, string> {
    const attributes: Record<string, string> = {}
    for (const [key, value] of Object.entries(values)) {
        if (value) attributes[`data-assistant-${key}`] = value
    }
    return attributes
}

export function metricAttributes(metric: string, facility: string, unit?: string): Record<string, string> {
    return assistantAttributes({ metric, facility, unit, component: 'thermal-card' })
}

export function metricAttachment(metric: string, facility: string, text: string, unit?: string,
    component: SourceComponent = 'thermal-card'): Attachment {
    return { text, metric_id: normalizeMetricId(metric), facility_id: facility || null, unit: unit ?? null, source_component: component }
}

// Map controls the floating button must never cover (the attribution is a licence requirement).
export const FAB_OBSTACLES = '.leaflet-control-attribution, .leaflet-control-zoom, .map-legend-overlay'

// How far to raise the button (resting at `base`) so it clears every visible obstacle it would overlap.
export function liftToAvoid(base: Rect, obstacles: Rect[], gap = 8): number {
    let lift = 0
    for (let pass = 0; pass < obstacles.length + 1; pass++) {
        const top = base.top - lift
        const bottom = base.bottom - lift
        const hit = obstacles.find((rect) => rect.right > base.left && rect.left < base.right
            && rect.bottom > top - gap && rect.top < bottom + gap && rect.bottom > rect.top)
        if (!hit) break
        lift = base.bottom - hit.top + gap
    }
    return Math.max(0, Math.round(lift))
}
