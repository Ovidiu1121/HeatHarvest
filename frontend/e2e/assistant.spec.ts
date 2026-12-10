import { expect, test } from '@playwright/test'
import type { Page, Request, Route } from '@playwright/test'
import { APP_API_URL, TEST_API_URL as API, consumerResult, mockBasemapTiles, omitIllustration, useTestBackend } from './testBackend'

// The assistant endpoints are mocked; everything else uses the real test backend.
type Status = { enabled: boolean, reason: 'disabled' | 'not_configured' | null }
type Reply = (body: AssistantBody, route: Route) => Promise<void> | void
type AssistantBody = {
    request_id: string
    message: string
    history: { role: string, content: string }[]
    context: Record<string, unknown> & { page: string, facility_id: string | null, selection: Record<string, unknown> | null }
}

const ENABLED: Status = { enabled: true, reason: null }

function answer(body: AssistantBody, text = `Answer to: ${body.message}`) {
    return {
        request_id: body.request_id, status: 'ok', answer: text,
        citations: [{ id: 'kb:p99', title: 'What the p99 temperature contrast means', url: null }],
        facts_used: [], context_echo: `Echo ${body.context.page}`,
    }
}

async function mockAssistant(page: Page, status: Status = ENABLED, reply?: Reply) {
    const requests: AssistantBody[] = []
    await page.route(`${APP_API_URL}/assistant/status`, (route) => route.fulfill({ json: status }))
    await page.route(`${APP_API_URL}/assistant/messages`, async (route) => {
        const body = route.request().postDataJSON() as AssistantBody
        requests.push(body)
        if (reply) await reply(body, route)
        else await route.fulfill({ json: answer(body) })
    })
    return requests
}

const fab = (page: Page) => page.getByRole('button', { name: 'Open AI Assistant' })
const panel = (page: Page) => page.getByRole('dialog', { name: 'HeatHarvest Assistant' })
const input = (page: Page) => page.getByLabel('Ask the HeatHarvest Assistant')
const chip = (page: Page) => page.getByTestId('assistant-context-chip')
const answers = (page: Page) => panel(page).locator('.assistant-message.assistant:not(.thinking)')

async function ask(page: Page, question: string) {
    await input(page).fill(question)
    await input(page).press('Enter')
}

async function mapView(page: Page) {
    return page.locator('.facility-map').evaluate((map) => {
        const area = map.getBoundingClientRect()
        return Array.from(map.querySelectorAll('.facility-map-marker')).slice(0, 2).map((marker) => {
            const point = marker.getBoundingClientRect()
            return [Math.round(point.x - area.x), Math.round(point.y - area.y)]
        })
    })
}

function overlaps(a: { x: number, y: number, width: number, height: number }, b: { x: number, y: number, width: number, height: number }) {
    return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height
}

test.beforeEach(async ({ page }) => {
    await omitIllustration(page)
    await useTestBackend(page)
    await mockBasemapTiles(page)
})

test('with the kill switch on, nothing of the assistant is shown', async ({ page }) => {
    // The real test backend runs with the assistant disabled (the default).
    await page.goto('/?page=analysis&facility=plo_001')
    await expect(page.locator('.thermal-card').first()).toBeVisible()
    await expect(fab(page)).toHaveCount(0)
    await expect(page.locator('.assistant-ask')).toHaveCount(0)
    await page.getByRole('button', { name: 'Explore' }).click()
    await expect(page.locator('.facility-map-marker').first()).toBeVisible()
    await expect(fab(page)).toHaveCount(0)
})

test('opens and closes on every page with mouse and keyboard, returning focus', async ({ page }) => {
    await mockAssistant(page)
    await page.goto('/')
    for (const name of ['Explore', 'Opportunity Analysis', 'Compare & Audit']) {
        await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name }).click()
        await fab(page).click()
        await expect(panel(page)).toBeVisible()
        await expect(panel(page)).toHaveAttribute('aria-modal', 'false')
        await expect(input(page)).toBeFocused()
        await expect(fab(page)).toBeHidden()
        await page.keyboard.press('Escape')
        await expect(panel(page)).toHaveCount(0)
        await expect(fab(page)).toBeFocused()
        await page.keyboard.press('Enter')
        await expect(panel(page)).toBeVisible()
        await panel(page).getByRole('button', { name: 'Close AI Assistant' }).click()
        await expect(panel(page)).toHaveCount(0)
    }
})

for (const viewport of [{ width: 1440, height: 900 }, { width: 1280, height: 800 }, { width: 375, height: 812 }]) {
    test(`the button never covers the map controls at ${viewport.width}×${viewport.height}`, async ({ page }) => {
        await page.setViewportSize(viewport)
        await mockAssistant(page)
        await page.goto('/')
        await expect(page.locator('.facility-map-marker').first()).toBeVisible()
        for (const block of ['start', 'center', 'end'] as const) {
            await page.locator('.facility-map').evaluate((map, where) => map.scrollIntoView({ block: where }), block)
            for (const selector of ['.leaflet-control-attribution', '.leaflet-control-zoom', '.map-legend-overlay']) {
                await expect.poll(async () => {
                    const [button, control] = await Promise.all([fab(page).boundingBox(), page.locator(selector).boundingBox()])
                    return button !== null && control !== null && overlaps(button, control)
                }, { message: `${selector} with the map scrolled to ${block}` }).toBe(false)
            }
        }
    })
}

test('using the assistant leaves the map, selection, filters and address unchanged', async ({ page, request }) => {
    const requests = await mockAssistant(page)
    const { nearby_consumers: [consumer] } = await (await request.get(`${API}/facilities/plo_001`)).json()
    await page.goto('/?facility=plo_001')
    await page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name: 'Existing Consumers', exact: true }).click()
    await consumerResult(page, consumer.consumer_id).click()
    const explorePanel = page.locator(`section.explore-panel[data-consumer-id="${consumer.consumer_id}"]`)
    await expect(explorePanel).toBeVisible()
    const before = { url: page.url(), view: await mapView(page) }

    await fab(page).click()
    await expect(chip(page)).toContainText('Explore')
    await ask(page, 'Which facilities are near this consumer?')
    await expect(answers(page)).toHaveCount(1)
    await page.keyboard.press('Escape')

    expect(requests).toHaveLength(1)
    expect(requests[0].context).toMatchObject({ page: 'explore', facility_id: 'plo_001', consumer_id: consumer.consumer_id })
    expect(requests[0].context.filters).toMatchObject({ layer: 'consumers' })
    expect(page.url()).toBe(before.url)
    await expect(explorePanel).toBeVisible()
    await expect(page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name: 'Existing Consumers', exact: true }))
        .toHaveAttribute('aria-pressed', 'true')
    expect(await mapView(page)).toEqual(before.view)
})

test('the conversation survives page switches and each question uses the current page', async ({ page }) => {
    const requests = await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await expect(chip(page)).toHaveText(/^Opportunity Analysis · /)
    await ask(page, 'First question')
    await expect(answers(page)).toHaveCount(1)
    await page.keyboard.press('Escape')

    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Compare & Audit' }).click()
    await fab(page).click()
    await expect(panel(page).locator('.assistant-message.user')).toHaveCount(1)
    await expect(chip(page)).toHaveText('Compare & Audit')
    await ask(page, 'Second question')
    await expect(answers(page)).toHaveCount(2)

    expect(requests.map((body) => [body.context.page, body.context.facility_id])).toEqual([['analysis', 'plo_001'], ['compare', null]])
    expect(requests[1].history).toEqual([
        { role: 'user', content: 'First question' },
        { role: 'assistant', content: 'Answer to: First question' },
    ])
    // Earlier messages keep the context they were asked in.
    await expect(panel(page).locator('.assistant-message.user .assistant-message-context').first()).toHaveText(/^Opportunity Analysis/)
})

test('an answer in flight keeps its context when the facility changes', async ({ page }) => {
    let release: () => void = () => {}
    const gate = new Promise<void>((resolve) => { release = resolve })
    const requests = await mockAssistant(page, ENABLED, async (body, route) => {
        if (requests.length === 1) await gate
        await route.fulfill({ json: answer(body) })
    })
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await ask(page, 'About the first facility')
    await expect(panel(page).getByRole('status').filter({ hasText: 'Thinking…' })).toBeVisible()

    await page.locator('.thermal-selector').getByLabel('Industrial facility').selectOption('plo_002')
    release()
    await expect(answers(page)).toHaveCount(1)
    await expect(answers(page).first()).toContainText('About the first facility')
    expect(requests[0].context.facility_id).toBe('plo_001')

    await ask(page, 'About the second facility')
    await expect(answers(page)).toHaveCount(2)
    expect(requests[1].context.facility_id).toBe('plo_002')
})

test('selecting text on a thermal card attaches the metric; the map and fields never offer it', async ({ page }) => {
    const requests = await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    const value = page.locator('.thermal-card[data-assistant-metric="mean_p99_lst_contrast"] strong')
    await value.click({ clickCount: 3 })
    const action = page.getByRole('button', { name: 'Ask AI Assistant', exact: true })
    await expect(action).toBeVisible()
    // The page selection is untouched, so copying still works.
    expect(await page.evaluate(() => window.getSelection()?.toString().trim())).toMatch(/°C$/)
    await action.click()
    await expect(panel(page)).toBeVisible()
    await expect(page.getByTestId('assistant-attachment')).toContainText('Selected: “')
    await expect(chip(page)).toContainText('Mean temperature contrast')
    await ask(page, 'What does this mean?')
    await expect(answers(page)).toHaveCount(1)
    expect(requests[0].context.selection).toMatchObject({
        metric_id: 'mean_p99_lst_contrast', facility_id: 'plo_001', unit: '°C', source_component: 'thermal-card',
    })
    expect(requests[0].context.metric_id).toBe('mean_p99_lst_contrast')

    // Inside the assistant's own field: nothing.
    await input(page).fill('some typed words here')
    await input(page).selectText()
    await expect(action).toHaveCount(0)
    await page.keyboard.press('Escape')

    // On the map: nothing, and the map still pans.
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Explore' }).click()
    await expect(page.locator('.facility-map-marker').first()).toBeVisible()
    await page.locator('.leaflet-control-attribution').click({ clickCount: 3 })
    await expect(action).toHaveCount(0)
    const before = await mapView(page)
    const box = (await page.locator('.facility-map').boundingBox())!
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    await page.mouse.down()
    await page.mouse.move(box.x + box.width / 2 + 120, box.y + box.height / 2 + 40, { steps: 8 })
    await page.mouse.up()
    await expect(action).toHaveCount(0)
    await expect.poll(async () => JSON.stringify(await mapView(page))).not.toBe(JSON.stringify(before))
})

test('Ask buttons on metric cards and comparison rows attach the right ids', async ({ page }) => {
    const requests = await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    await page.getByRole('button', { name: 'Ask AI Assistant about Anomaly frequency' }).click()
    await expect(page.getByTestId('assistant-attachment')).toHaveText('Anomaly frequency')
    await ask(page, 'Explain')
    await expect(answers(page)).toHaveCount(1)
    expect(requests[0].context.selection).toMatchObject({
        metric_id: 'p99_lst_contrast_frequency', facility_id: 'plo_001', source_component: 'thermal-card',
    })
    await page.keyboard.press('Escape')

    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Compare & Audit' }).click()
    const row = page.locator('tr[data-assistant-facility="plo_003"]')
    await row.getByRole('button', { name: /^Ask AI Assistant about/ }).click()
    // The row's own click (open on map) did not fire.
    await expect(page.locator('.compare-table')).toBeVisible()
    await expect(page.getByTestId('assistant-attachment')).toContainText('Comparison row')
    await ask(page, 'How does it compare?')
    await expect(answers(page)).toHaveCount(2)
    expect(requests[1].context).toMatchObject({ page: 'compare', facility_id: 'plo_003' })
    expect(requests[1].context.selection).toMatchObject({ facility_id: 'plo_003', source_component: 'comparison-row' })
    expect(new URL(page.url()).searchParams.get('page')).toBe('compare')
})

test('a removed attachment is not sent', async ({ page }) => {
    const requests = await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    await page.getByRole('button', { name: 'Ask AI Assistant about Data confidence' }).click()
    await page.getByRole('button', { name: 'Remove attached selection' }).click()
    await expect(page.getByTestId('assistant-attachment')).toHaveCount(0)
    await ask(page, 'General question')
    await expect(answers(page)).toHaveCount(1)
    expect(requests[0].context.selection).toBeNull()
})

test('error states: unavailable with retry, rate limit, timeout, not configured', async ({ page }) => {
    let mode: 'unavailable' | 'ok' | 'limited' | 'timeout' = 'unavailable'
    await mockAssistant(page, ENABLED, async (body, route) => {
        if (mode === 'unavailable') await route.fulfill({ status: 503, json: { detail: 'assistant_unavailable' } })
        else if (mode === 'limited') await route.fulfill({ status: 429, json: { detail: 'rate_limited' } })
        else if (mode === 'timeout') await route.fulfill({ status: 504, json: { detail: 'assistant_timeout' } })
        else await route.fulfill({ json: answer(body) })
    })
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await ask(page, 'Hello?')
    await expect(panel(page).getByRole('alert')).toHaveText(/not available right now/)
    mode = 'ok'
    await panel(page).getByRole('button', { name: 'Retry' }).click()
    await expect(answers(page)).toHaveCount(1)
    await expect(answers(page).first()).toContainText('Answer to: Hello?')

    mode = 'limited'
    await ask(page, 'Again')
    await expect(panel(page).getByRole('alert')).toHaveText(/Too many requests/)
    mode = 'timeout'
    await ask(page, 'And again')
    await expect(panel(page).getByRole('alert').last()).toHaveText(/took too long/)
    // The rest of the app keeps working.
    await page.locator('.thermal-selector').getByLabel('Industrial facility').selectOption('plo_002')
    await expect(page.locator('.thermal-card').first()).toBeVisible()
})

test('not configured: the panel explains it and the app is unaffected', async ({ page }) => {
    const requests = await mockAssistant(page, { enabled: false, reason: 'not_configured' })
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await expect(panel(page)).toContainText('The assistant is not configured.')
    await expect(input(page)).toHaveCount(0)
    await page.keyboard.press('Escape')
    await expect(page.locator('.thermal-card').first()).toBeVisible()
    expect(requests).toHaveLength(0)
})

test('answers are shown as text, never as HTML', async ({ page }) => {
    await mockAssistant(page, ENABLED, (body, route) => route.fulfill({
        json: answer(body, '**Bold** point\n- <img src=x onerror="window.__pwned=1"> item'),
    }))
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await ask(page, 'Show me')
    await expect(answers(page).locator('strong')).toHaveText('Bold')
    await expect(answers(page).locator('li').first()).toContainText('<img src=x')
    await expect(answers(page).locator('img')).toHaveCount(0)
    expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined()
})

test('on a phone the panel is a full-height sheet', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 })
    await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    const box = await panel(page).boundingBox()
    expect(box).toMatchObject({ x: 0, y: 0, width: 375, height: 812 })
    await expect(input(page)).toBeInViewport()
})

test('requests never carry anything but ids and the user text', async ({ page }) => {
    const seen: Request[] = []
    page.on('request', (request) => { if (request.url().includes('/assistant/messages')) seen.push(request) })
    const requests = await mockAssistant(page)
    await page.goto('/?page=analysis&facility=plo_001')
    await fab(page).click()
    await ask(page, 'Check')
    await expect(answers(page)).toHaveCount(1)
    expect(Object.keys(requests[0]).sort()).toEqual(['context', 'history', 'language_hint', 'message', 'request_id'])
    expect(JSON.stringify(requests[0])).not.toMatch(/mean_anomaly_c|0\.29|Petrobrazi/)
    expect(seen[0].headers()['authorization']).toBeUndefined()
})
