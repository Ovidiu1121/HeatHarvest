import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { EMPTY_INPUTS, fetchScenario, formatScenarioNumber, parseScenario, ScenarioApiError } from '../src/scenario.ts'

// Fictional assumptions, used only to test the interface.
const inputs = (overrides = {}) => ({ ...EMPTY_INPUTS, thermal_power_mw: '2.5', hours_per_year: '4000', delivered_fraction: '0.8', ...overrides })

const fictionalResult = {
    thermal_power_mw: 2.5, hours_per_year: 4000, delivered_fraction: 0.8, price_eur_per_mwh: 50,
    estimated_delivered_mwh_year: 8000, indicative_gross_energy_value_eur_year: 400000, assumptions_only: true,
}

test('waits until the three required assumptions are filled', () => {
    assert.deepEqual(parseScenario(EMPTY_INPUTS), { status: 'incomplete' })
    assert.deepEqual(parseScenario(inputs({ delivered_fraction: '' })), { status: 'incomplete' })
})

test('builds the backend request and omits an empty price', () => {
    assert.deepEqual(parseScenario(inputs()), {
        status: 'valid', request: { thermal_power_mw: 2.5, hours_per_year: 4000, delivered_fraction: 0.8 },
    })
    assert.equal(parseScenario(inputs({ price_eur_per_mwh: '50' })).request.price_eur_per_mwh, 50)
})

test('rejects values outside the backend limits without calling it', () => {
    const parsed = parseScenario(inputs({ hours_per_year: '9000', delivered_fraction: '1.5', thermal_power_mw: '-1', price_eur_per_mwh: 'abc' }))
    assert.equal(parsed.status, 'invalid')
    assert.deepEqual(Object.keys(parsed.errors).sort(), ['delivered_fraction', 'hours_per_year', 'price_eur_per_mwh', 'thermal_power_mw'])
    assert.equal(parseScenario(inputs({ hours_per_year: '8760', delivered_fraction: '1' })).status, 'valid')
})

test('posts to /scenarios and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url, init) => {
        calls.push({ url, body: JSON.parse(init.body) })
        return new Response(JSON.stringify(fictionalResult), { status: 200 })
    })
    const result = await fetchScenario('http://api.test', { thermal_power_mw: 2.5, hours_per_year: 4000, delivered_fraction: 0.8 })
    assert.equal(calls[0].url, 'http://api.test/scenarios')
    assert.deepEqual(calls[0].body, { thermal_power_mw: 2.5, hours_per_year: 4000, delivered_fraction: 0.8 })
    assert.equal(result.estimated_delivered_mwh_year, 8000)

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 422 }))
    await assert.rejects(fetchScenario('http://api.test', fictionalResult), ScenarioApiError)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchScenario('http://api.test', fictionalResult), /Could not reach/)
})

test('formats numbers like the PDF report', () => {
    assert.equal(formatScenarioNumber(8000, 'MWh/year'), '8,000 MWh/year')
    assert.equal(formatScenarioNumber(0, 'EUR/year'), '0 EUR/year')
    assert.equal(formatScenarioNumber(null, 'EUR/year'), 'Unavailable')
})

test('shows the estimate, assumptions and hypothetical wording', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { default: ScenarioEstimate } = await server.ssrLoadModule('/src/components/ScenarioEstimate.tsx')
        const html = renderToStaticMarkup(createElement(ScenarioEstimate, { state: { kind: 'result', result: fictionalResult } }))
        assert.match(html, /8,000 MWh\/year/)
        assert.match(html, /400,000 EUR\/year/)
        assert.match(html, /Assumed thermal power: 2.5 MW/)
        assert.match(html, /Hypothetical estimate/)
        assert.match(html, /not confirmed revenue/)

        const noPrice = renderToStaticMarkup(createElement(ScenarioEstimate, {
            state: { kind: 'result', result: { ...fictionalResult, price_eur_per_mwh: null, indicative_gross_energy_value_eur_year: null } },
        }))
        assert.match(noPrice, /Add an energy price to estimate/)

        const failed = renderToStaticMarkup(createElement(ScenarioEstimate, { state: { kind: 'error', message: 'Could not calculate the scenario estimate.' } }))
        assert.match(failed, /role="alert"/)
    } finally {
        await server.close()
    }
})
