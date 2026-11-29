import { expect, test } from '@playwright/test'
import { TEST_API_URL, useTestBackend } from './testBackend'

const frameSelector = 'iframe[title="HeatHarvest interactive 3D visualization"]'
const mapSelector = '#explore-map'
const emptyTile = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)

test.beforeEach(async ({ page }) => {
    await useTestBackend(page)
    await page.route('https://*.tile.openstreetmap.org/**', (route) =>
        route.fulfill({ contentType: 'image/png', body: emptyTile }))
})

test('Explore embeds the prototype, suspends it and keeps map controls available', async ({ page, request }) => {
    test.setTimeout(90_000)
    await page.setViewportSize({ width: 1280, height: 1000 })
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
    await expect(page.getByRole('banner').getByRole('heading', { name: /HeatHarvest/ })).toBeVisible()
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
    await frame.getByRole('button', { name: 'Reset camera' }).click()
    await frame.getByRole('button', { name: 'Replay Scale animation' }).click()
    await expect(scene).toHaveAttribute('data-final', 'false')
    await expect.poll(currentProgress).not.toBe('scaleX(1)')

    const jump = page.getByRole('button', { name: 'Explore real opportunities' })
    await jump.click()
    await expect(map).toBeFocused()
    await expect(page.locator('.facility-map')).toBeInViewport()
    await expect(scene).not.toBeInViewport()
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

    const collapse = page.getByRole('button', { name: 'Collapse visualization' })
    await collapse.click()
    const expand = page.getByRole('button', { name: 'Expand visualization' })
    await expect(expand).toHaveAttribute('aria-expanded', 'false')
    await expect(hero).toBeHidden()
    await expand.click()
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
    await expect(page.getByLabel('Industrial facility')).toHaveValue(facility.facility_id)
    await expect(layer).toHaveAttribute('aria-pressed', 'true')
    await expect(map).toBeFocused()
    await expect(page.locator('.facility-map')).toBeInViewport()
    await expect(frame.locator('#scene')).not.toBeInViewport()
    await expect(frame.getByRole('button', { name: 'Resume animation' })).toBeVisible()
    expect(errors).toEqual([])
})

test('the embedded controls and credits fit on mobile with reduced motion', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 740 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.goto('/')
    const frame = page.frameLocator(frameSelector)
    await expect(frame.getByRole('button', { name: 'Resume animation' })).toBeVisible()
    await frame.getByRole('button', { name: /Scale/ }).click()
    const credits = frame.getByText('Map sources', { exact: true })
    await credits.click()
    // The globe texture is credited as "Blue Marble imagery" in the visualization's map sources.
    const earthCredit = frame.getByRole('link', { name: 'Blue Marble imagery' })
    await expect.poll(() => earthCredit.evaluate((link) => {
        const root = link.ownerDocument.documentElement
        return [root.scrollWidth - root.clientWidth, root.scrollHeight - root.clientHeight]
    })).toEqual([0, 0])
    await earthCredit.scrollIntoViewIfNeeded()
    await expect(earthCredit).toBeInViewport()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    await page.getByRole('button', { name: 'Explore real opportunities' }).click()
    await expect(page.locator(mapSelector)).toBeFocused()
    await page.getByRole('button', { name: 'Collapse visualization' }).click()
    await page.reload()
    await expect(page.getByRole('button', { name: 'Expand visualization' })).toHaveAttribute('aria-expanded', 'false')
    await page.goto('/visualization/index.html')
    await expect(page.getByRole('banner')).toBeVisible()
})
