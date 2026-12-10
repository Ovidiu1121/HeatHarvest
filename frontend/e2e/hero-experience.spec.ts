import { expect, test } from '@playwright/test'
import { TEST_API_URL, selectedMarker, useTestBackend, mockBasemapTiles } from './testBackend'

const frameSelector = 'iframe[title="HeatHarvest interactive 3D visualization"]'
const mapSelector = '#explore-map'

test.beforeEach(async ({ page }) => {
    await useTestBackend(page)
    await mockBasemapTiles(page)
})

test('Explore embeds the prototype, suspends it and keeps map controls available', async ({ page, request }) => {
    test.setTimeout(90_000)
    await page.setViewportSize({ width: 1280, height: 650 })
    const errors: string[] = []
    page.on('pageerror', (error) => errors.push(error.message))
    page.on('console', (message) => {
        if (message.type() === 'error') errors.push(message.text())
    })

    await page.goto('/')
    const hero = page.locator(frameSelector)
    const frame = hero.contentFrame()
    const map = page.locator(mapSelector)
    await expect(frame.locator('.webgl')).toBeVisible()
    await expect(frame.locator('header')).toBeHidden()
    await expect(page.getByRole('banner').getByText('HeatHarvest', { exact: true })).toBeVisible()
    expect((await hero.boundingBox())!.y + (await hero.boundingBox())!.height).toBeLessThan((await map.boundingBox())!.y)

    const stages = frame.getByRole('navigation', { name: 'Visualization stages' })
    for (const name of ['Identify', 'Connect', 'Detect', 'Scale']) {
        const stage = stages.getByRole('button', { name: new RegExp(name) })
        await stage.click()
        await expect(stage).toHaveAttribute('aria-pressed', 'true')
    }

    const scene = frame.locator('#scene')
    const progress = frame.locator('#progressFill')
    const currentProgress = () => progress.evaluate((bar) => (bar as HTMLElement).style.transform)
    await expect(scene).toHaveAttribute('data-space', 'true', { timeout: 55_000 })
    await expect(scene).toHaveAttribute('data-final', 'true', { timeout: 25_000 })
    const canvas = frame.locator('.webgl')
    await canvas.dragTo(canvas, { sourcePosition: { x: 170, y: 150 }, targetPosition: { x: 225, y: 170 } })
    await stages.getByRole('button', { name: 'Connect' }).click()
    await stages.getByRole('button', { name: 'Scale' }).click()
    await expect(scene).toHaveAttribute('data-final', 'false')
    await expect.poll(currentProgress).not.toBe('scaleX(1)')
    await map.evaluate(el => el.scrollIntoView({ block: 'start' }))
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
    await expect(page.locator('.facility-map')).toBeInViewport()
    // Give a running animation time to advance if the visibility check regresses.
    async function expectSuspended() {
        const before = await currentProgress()
        await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 350)))
        expect(await currentProgress()).toBe(before)
        return before
    }
    const offscreenProgress = await expectSuspended()
    await scene.scrollIntoViewIfNeeded()
    await expect.poll(currentProgress).not.toBe(offscreenProgress)

    // Override the iframe document's visibility while leaving Chromium able to tick.
    await scene.evaluate(({ ownerDocument }) => {
        Object.defineProperty(ownerDocument, 'hidden', { configurable: true, value: true })
        ownerDocument.dispatchEvent(new Event('visibilitychange'))
    })
    const hiddenProgress = await expectSuspended()
    await scene.evaluate(({ ownerDocument }) => {
        Reflect.deleteProperty(ownerDocument, 'hidden')
        ownerDocument.dispatchEvent(new Event('visibilitychange'))
    })
    await expect.poll(currentProgress).not.toBe(hiddenProgress)
    await frame.getByRole('button', { name: 'Pause animation' }).click()

    await expect(frame.getByRole('button', { name: 'Resume animation' })).toBeVisible()

    const layer = page.getByRole('button', { name: 'Existing Consumers', exact: true })
    await layer.click()
    const nav = page.getByRole('navigation', { name: 'Main navigation' })
    await nav.getByRole('button', { name: 'Opportunity Analysis' }).click()
    await expect(hero).toHaveCount(0)
    await nav.getByRole('button', { name: 'Compare & Audit' }).click()
    await expect(hero).toHaveCount(0)
    const comparison = await (await request.get(`${TEST_API_URL}/comparison`)).json()
    const facility = comparison.facilities[0]
    await page.getByRole('button', { name: facility.name, exact: true }).click()
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facility.facility_id)
    await expect(layer).toHaveAttribute('aria-pressed', 'true')
    await expect(map).toBeFocused()
    await expect(page.locator('.facility-map')).toBeInViewport()
    await expect(frame.getByRole('button', { name: 'Resume animation' })).toBeVisible()
    expect(errors).toEqual([])
})

test('the embedded controls fit on mobile with reduced motion, and the imagery is credited in the page footer', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 740 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.goto('/')
    const frame = page.frameLocator(frameSelector)
    await expect(frame.getByRole('button', { name: 'Resume animation' })).toBeVisible()
    await frame.getByRole('button', { name: /Scale/ }).click()
    // Inside the app the visualization hides its own credits; the page footer carries them.
    await expect(frame.getByText('Imagery credits', { exact: true })).toBeHidden()
    await expect.poll(() => frame.locator('html').evaluate((root) =>
        [root.scrollWidth - root.clientWidth, root.scrollHeight - root.clientHeight])).toEqual([0, 0])
    const footer = page.getByRole('contentinfo')
    await footer.getByText('Data sources & credits', { exact: true }).click()
    // The globe texture is credited as "Blue Marble imagery".
    const earthCredit = footer.getByRole('link', { name: 'Blue Marble imagery' })
    await expect(earthCredit).toHaveAttribute('href', 'https://svs.gsfc.nasa.gov/2915/')
    await expect(footer).toContainText('Contains modified Copernicus Sentinel data 2024')
    await earthCredit.scrollIntoViewIfNeeded()
    await expect(earthCredit).toBeInViewport()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    await page.getByRole('link', { name: 'Skip to workspace' }).focus()
    await page.keyboard.press('Enter')
    await expect(page.locator(mapSelector)).toBeFocused()
    await page.goto('/visualization/index.html')
    await expect(page.getByRole('banner')).toBeVisible()
    // Opened on its own, the visualization keeps its credits.
    await expect(page.getByText('Imagery credits', { exact: true })).toBeVisible()
})
