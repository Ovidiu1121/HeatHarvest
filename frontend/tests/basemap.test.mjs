import assert from 'node:assert/strict'
import test from 'node:test'
import { IMAGERY_TILE_URL, resolveBasemap, STREETS_TILE_URL } from '../src/basemap.ts'

test('uses Esri World Imagery with the API key and credits Esri and its sources', () => {
    const basemap = resolveBasemap(' test-key/+= ')
    assert.equal(basemap.kind, 'imagery')
    assert.equal(basemap.url, `${IMAGERY_TILE_URL}?token=test-key%2F%2B%3D`)
    assert.match(basemap.attribution, /Powered by <a href="https:\/\/www\.esri\.com"[^>]*>Esri<\/a>/)
    assert.match(basemap.attribution, /Sources: Esri, Vantor, Earthstar Geographics, and the GIS User Community/)
    assert.equal(basemap.className, 'basemap-imagery')
})

test('falls back to OpenStreetMap streets without an API key', () => {
    for (const key of [undefined, '', '   ']) {
        const basemap = resolveBasemap(key)
        assert.equal(basemap.kind, 'streets')
        assert.equal(basemap.url, STREETS_TILE_URL)
        assert.match(basemap.attribution, /OpenStreetMap/)
        assert.equal(basemap.className, 'basemap-streets')
    }
})
