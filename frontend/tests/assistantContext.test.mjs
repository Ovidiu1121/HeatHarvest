import assert from 'node:assert/strict'
import test from 'node:test'
import {
    MAX_HISTORY_TURNS, MAX_SELECTION, assistantPage, buildRequest, describeAttachment, describeContext, detectLanguage,
    isCurrentResponse, mergeSlices, normalizeMetricId, trimHistory,
} from '../src/assistant/assistantContext.ts'
import { parseAnswer } from '../src/assistant/answerFormat.ts'
import { errorFor, sendAssistantMessage } from '../src/assistant/assistantApi.ts'

const app = (page, facility_id = 'plo_001') => ({ key: 'app', priority: 0, slice: { page, facility_id } })
const map = { key: 'explore-map', scope: 'explore', priority: 1, slice: {
    facility_id: 'plo_002', consumer_id: 'osm_way_1', site_id: null, point: null,
    filters: { layer: 'both', consumer_radius_km: 5 }, labels: { facility: 'Brazi Power Plant', consumer: 'Hospital' },
} }
const analysis = { key: 'analysis', scope: 'analysis', priority: 1, slice: { facility_id: 'plo_003', labels: { facility: 'Petrotel' } } }

test('page names map to the ids the backend accepts', () => {
    assert.equal(assistantPage('Explore'), 'explore')
    assert.equal(assistantPage('Opportunity Analysis'), 'analysis')
    assert.equal(assistantPage('Compare & Audit'), 'compare')
})

test('the Explore map slice is merged only while Explore is open', () => {
    const explore = mergeSlices([app('explore'), map, analysis])
    assert.equal(explore.page, 'explore')
    assert.equal(explore.facility_id, 'plo_002')
    assert.equal(explore.consumer_id, 'osm_way_1')
    assert.deepEqual(explore.labels, { facility: 'Brazi Power Plant', consumer: 'Hospital' })

    const onAnalysis = mergeSlices([app('analysis'), map, analysis])
    assert.equal(onAnalysis.facility_id, 'plo_003')
    assert.equal(onAnalysis.consumer_id, undefined)
    assert.equal(onAnalysis.filters, undefined)

    const onCompare = mergeSlices([{ key: 'app', priority: 0, slice: { page: 'compare', facility_id: null } }, map, analysis])
    assert.equal(onCompare.facility_id, null)
})

test('higher priority slices win regardless of registration order', () => {
    const merged = mergeSlices([analysis, app('analysis')])
    assert.equal(merged.facility_id, 'plo_003')
})

test('legacy metric names map to the RH-10 indicator ids', () => {
    assert.equal(normalizeMetricId('mean_anomaly_c'), 'mean_p99_lst_contrast')
    assert.equal(normalizeMetricId('anomaly_frequency'), 'p99_lst_contrast_frequency')
    assert.equal(normalizeMetricId('valid_observations'), 'valid_observations')
    assert.equal(normalizeMetricId('made_up'), null)
    assert.equal(normalizeMetricId(undefined), null)
})

test('the chip describes exactly what will be sent', () => {
    const analysisContext = mergeSlices([app('analysis'), analysis])
    assert.equal(describeContext(analysisContext, null), 'Opportunity Analysis · Petrotel')
    const attached = { text: '+0.29°C', metric_id: 'mean_p99_lst_contrast', facility_id: 'plo_003', source_component: 'thermal-card' }
    assert.equal(describeContext(analysisContext, attached), 'Opportunity Analysis · Petrotel · Mean temperature contrast')
    assert.equal(describeAttachment(attached), 'Selected: “+0.29°C”')
    assert.equal(describeAttachment({ ...attached, label: 'Comparison row · Petrotel' }), 'Comparison row · Petrotel')
    assert.equal(describeContext(mergeSlices([app('explore'), map]), null), 'Explore · Brazi Power Plant · Hospital')
})

test('the request carries the current context, with the selection taking precedence', () => {
    const request = buildRequest({
        requestId: 'abc12345',
        message: '  What does this mean?  ',
        history: [],
        context: mergeSlices([app('analysis'), analysis]),
        attachment: { text: '  +0.29°C ', metric_id: 'mean_anomaly_c', facility_id: 'plo_001', unit: '°C', source_component: 'thermal-card', label: 'x' },
    })
    assert.equal(request.message, 'What does this mean?')
    assert.equal(request.context.page, 'analysis')
    assert.equal(request.context.facility_id, 'plo_001')
    assert.equal(request.context.metric_id, 'mean_p99_lst_contrast')
    assert.deepEqual(request.context.selection, {
        text: '+0.29°C', metric_id: 'mean_p99_lst_contrast', facility_id: 'plo_001', source_id: null, unit: '°C',
        source_component: 'thermal-card',
    })
    assert.equal('label' in request.context.selection, false)
    assert.equal(request.context.consumer_id, null)
    assert.equal(request.language_hint, 'en')
})

test('Explore-only fields are never sent from other pages, and bad ids are dropped', () => {
    const explore = mergeSlices([app('explore'), map])
    const fromExplore = buildRequest({ requestId: 'abc12345', message: 'Hi', history: [], context: explore, attachment: null })
    assert.equal(fromExplore.context.consumer_id, 'osm_way_1')
    assert.deepEqual(fromExplore.context.filters, { layer: 'both', consumer_radius_km: 5 })

    const compare = { ...explore, page: 'compare', facility_id: '../etc', compare_ids: ['plo_001', 'bad id', 'plo_002'] }
    const fromCompare = buildRequest({ requestId: 'abc12345', message: 'Hi', history: [], context: compare, attachment: null })
    assert.equal(fromCompare.context.consumer_id, null)
    assert.equal(fromCompare.context.filters, null)
    assert.equal(fromCompare.context.facility_id, null)
    assert.deepEqual(fromCompare.context.compare_ids, ['plo_001', 'plo_002'])
})

test('messages and selections are capped', () => {
    const request = buildRequest({
        requestId: 'abc12345', message: 'x'.repeat(3000), history: [],
        context: mergeSlices([app('analysis')]), attachment: { text: 'y'.repeat(1500), source_component: 'text' },
    })
    assert.equal(request.message.length, 2000)
    assert.equal(request.context.selection.text.length, MAX_SELECTION)
})

test('history keeps the last turns within the character budget', () => {
    const turns = Array.from({ length: 10 }, (_, index) => ({ role: index % 2 ? 'assistant' : 'user', content: `turn ${index}` }))
    const recent = trimHistory(turns)
    assert.equal(recent.length, MAX_HISTORY_TURNS)
    assert.equal(recent[0].content, 'turn 4')
    const long = Array.from({ length: 6 }, () => ({ role: 'user', content: 'z'.repeat(1900) }))
    assert.ok(trimHistory(long).reduce((sum, turn) => sum + turn.content.length, 0) <= 6000)
})

test('language detection for the hint', () => {
    assert.equal(detectLanguage('Ce înseamnă contrastul?'), 'ro')
    assert.equal(detectLanguage('De ce lipseste ECOSTRESS'), 'ro')
    assert.equal(detectLanguage('Why is ECOSTRESS missing?'), 'en')
    assert.equal(detectLanguage('123'), null)
})

test('only the latest request may update the conversation', () => {
    assert.equal(isCurrentResponse('b', 'b'), true)
    assert.equal(isCurrentResponse('a', 'b'), false)
    assert.equal(isCurrentResponse('a', null), false)
})

test('answers render as paragraphs, lists and bold text only', () => {
    const blocks = parseAnswer('The **p99** contrast.\nSecond line.\n\n- one\n- **two**\n1. first\n2. second\n<script>alert(1)</script>')
    assert.deepEqual(blocks[0], { kind: 'paragraph', parts: [
        { text: 'The ', bold: false }, { text: 'p99', bold: true }, { text: ' contrast. Second line.', bold: false }] })
    assert.equal(blocks[1].kind, 'list')
    assert.equal(blocks[1].ordered, false)
    assert.deepEqual(blocks[1].items[1], [{ text: 'two', bold: true }])
    assert.equal(blocks[2].ordered, true)
    assert.deepEqual(blocks[3], { kind: 'paragraph', parts: [{ text: '<script>alert(1)</script>', bold: false }] })
})

test('HTTP errors map to user-facing states', () => {
    assert.equal(errorFor(429), 'rate_limited')
    assert.equal(errorFor(504), 'timeout')
    assert.equal(errorFor(503), 'unavailable')
    assert.equal(errorFor(422), 'invalid')
})

test('a response for another request id is rejected, and a slow answer times out', async () => {
    const original = globalThis.fetch
    const request = { request_id: 'mine1234', message: 'q', history: [], context: { page: 'explore' }, language_hint: null }
    try {
        globalThis.fetch = async () => new Response(JSON.stringify({ request_id: 'other123', answer: 'x', citations: [] }))
        assert.deepEqual(await sendAssistantMessage('http://api', request, new AbortController().signal),
            { kind: 'error', error: 'unavailable' })

        globalThis.fetch = async () => new Response(JSON.stringify({
            request_id: 'mine1234', status: 'ok', answer: 'Hello', facts_used: [], context_echo: 'Explore' }))
        const ok = await sendAssistantMessage('http://api', request, new AbortController().signal)
        assert.equal(ok.kind, 'ok')
        assert.deepEqual(ok.response.citations, [])

        globalThis.fetch = (_url, init) => new Promise((_, reject) => {
            init.signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
        })
        assert.deepEqual(await sendAssistantMessage('http://api', request, new AbortController().signal, 10),
            { kind: 'error', error: 'timeout' })
        const user = new AbortController()
        const pending = sendAssistantMessage('http://api', request, user.signal, 1000)
        user.abort()
        assert.deepEqual(await pending, { kind: 'aborted' })
    } finally {
        globalThis.fetch = original
    }
})

test('radii outside what the backend accepts are left out', () => {
    const context = mergeSlices([app('explore'), { ...map, slice: { ...map.slice, filters: { layer: 'sites', consumer_radius_km: 0, site_radius_km: 10 } } }])
    const request = buildRequest({ requestId: 'abc12345', message: 'Hi', history: [], context, attachment: null })
    assert.deepEqual(request.context.filters, { layer: 'sites', site_radius_km: 10 })
})
