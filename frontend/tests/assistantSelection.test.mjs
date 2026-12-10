import assert from 'node:assert/strict'
import test from 'node:test'
import {
    BLOCKED_SELECTOR, actionPosition, assistantAttributes, attachmentFor, cleanSelectionText, metricAttachment, selectionAllowed,
} from '../src/assistant/selection.ts'

// A tiny stand-in for DOM elements: `matches` lists the selectors an element (or an ancestor) matches.
function element(matches = {}, attributes = {}) {
    return {
        closest(selector) {
            for (const part of selector.split(',')) {
                if (part in matches) return matches[part]
            }
            return null
        },
        getAttribute(name) {
            return attributes[name] ?? null
        },
    }
}

const main = element()
const inMain = (extra = {}) => element({ '#main': main, ...extra })

test('selection text is trimmed, collapsed and capped', () => {
    assert.equal(cleanSelectionText('  +0.29 °C\n\n mean  '), '+0.29 °C mean')
    assert.equal(cleanSelectionText('x'), null)
    assert.equal(cleanSelectionText('   '), null)
    assert.equal(cleanSelectionText('—  ·  …'), null)
    assert.equal(cleanSelectionText('42'), '42')
    assert.equal(cleanSelectionText('a'.repeat(1200)).length, 1000)
})

test('the action is offered only for text inside the page content', () => {
    assert.equal(selectionAllowed(inMain(), inMain(), main), true)
    assert.equal(selectionAllowed(element(), inMain(), main), false, 'starts outside main')
    assert.equal(selectionAllowed(inMain(), element(), main), false, 'ends outside main')
    assert.equal(selectionAllowed(null, inMain(), main), false)
    assert.equal(selectionAllowed(inMain(), inMain(), null), false)
})

test('the action is never offered in fields, the map, the assistant or opted-out areas', () => {
    for (const selector of ['input', 'textarea', 'select', '.leaflet-container', '.leaflet-control', '.assistant-panel',
        '[data-assistant-ignore]', '[contenteditable="true"]']) {
        assert.ok(BLOCKED_SELECTOR.split(',').includes(selector), selector)
        const blocked = inMain({ [selector]: element() })
        assert.equal(selectionAllowed(blocked, inMain(), main), false, selector)
        assert.equal(selectionAllowed(inMain(), blocked, main), false, selector)
    }
})

test('structured context comes from the nearest data-assistant element', () => {
    const card = element({}, {
        'data-assistant-metric': 'mean_anomaly_c', 'data-assistant-facility': 'plo_001',
        'data-assistant-unit': '°C', 'data-assistant-component': 'thermal-card',
    })
    const text = element({ '[data-assistant-metric]': card })
    assert.deepEqual(attachmentFor('+0.29°C', text), {
        text: '+0.29°C', metric_id: 'mean_p99_lst_contrast', facility_id: 'plo_001', source_id: null, unit: '°C',
        source_component: 'thermal-card',
    })
    const evidence = element({ '[data-assistant-source]': element({}, { 'data-assistant-source': 'ecostress', 'data-assistant-component': 'evidence-card' }) })
    assert.equal(attachmentFor('Missing', evidence).source_id, 'ecostress')
    assert.equal(attachmentFor('Missing', evidence).source_component, 'evidence-card')

    const plain = attachmentFor('Some text', element())
    assert.deepEqual(plain, { text: 'Some text', metric_id: null, facility_id: null, source_id: null, unit: null, source_component: 'text' })
    const odd = element({ '[data-assistant-source]': element({}, { 'data-assistant-source': 'aim', 'data-assistant-component': 'evil' }) })
    assert.equal(attachmentFor('x y', odd).source_id, null)
    assert.equal(attachmentFor('x y', odd).source_component, 'text')
})

test('data attributes and metric attachments', () => {
    assert.deepEqual(assistantAttributes({ metric: 'valid_observations', facility: 'plo_001', unit: undefined, component: 'thermal-card' }), {
        'data-assistant-metric': 'valid_observations', 'data-assistant-facility': 'plo_001', 'data-assistant-component': 'thermal-card',
    })
    assert.deepEqual(metricAttachment('anomaly_frequency', 'plo_002', 'Anomaly frequency: 24.5%', '%'), {
        text: 'Anomaly frequency: 24.5%', metric_id: 'p99_lst_contrast_frequency', facility_id: 'plo_002', unit: '%',
        source_component: 'thermal-card',
    })
})

test('the action sits above the selection, inside the viewport, and below it on touch screens', () => {
    const viewport = { width: 1280, height: 800 }
    const rect = { top: 300, bottom: 320, left: 400, right: 500 }
    const mouse = actionPosition(rect, viewport, false)
    assert.ok(mouse.top + 34 <= rect.top, 'does not cover the text')
    const touch = actionPosition(rect, viewport, true)
    assert.ok(touch.top >= rect.bottom + 24, 'clear of the native copy menu')
    const nearTop = actionPosition({ top: 4, bottom: 20, left: 0, right: 10 }, viewport, false)
    assert.ok(nearTop.top >= 20 && nearTop.left >= 8)
    const nearRight = actionPosition({ top: 300, bottom: 320, left: 1270, right: 1280 }, viewport, false)
    assert.ok(nearRight.left + 150 <= 1280 - 8)
})

test('the floating button lifts above map controls it would cover, and only then', async () => {
    const { liftToAvoid } = await import('../src/assistant/selection.ts')
    const fab = { left: 311, top: 748, right: 359, bottom: 796 }
    assert.equal(liftToAvoid(fab, []), 0)
    assert.equal(liftToAvoid(fab, [{ left: 13, top: 418, right: 363, bottom: 446 }]), 0, 'attribution far above')
    assert.equal(liftToAvoid(fab, [{ left: 22, top: 729, right: 202, bottom: 788 }]), 0, 'legend to the left')
    const attribution = { left: 13, top: 783, right: 363, bottom: 811 }
    const lift = liftToAvoid(fab, [attribution])
    assert.equal(lift, 796 - 783 + 8)
    assert.ok(fab.bottom - lift + 8 <= attribution.top)
    // Two stacked controls: clear both.
    const both = liftToAvoid(fab, [attribution, { left: 300, top: 740, right: 370, bottom: 780 }])
    assert.ok(fab.bottom - both <= 740 - 8)
    assert.equal(liftToAvoid(fab, [{ left: 0, top: 0, right: 0, bottom: 0 }]), 0, 'hidden controls have no size')
})
