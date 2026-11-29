import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'

// RH-51: shared building blocks for the Explore panel (rendered on the server, no browser).
async function withModules(run) {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const load = async (path) => (await server.ssrLoadModule(path)).default
        // Components with hooks must share the React copy the server loads for them.
        render = (await server.ssrLoadModule('/tests/ssrRender.ts')).render
        await run({
            PanelView: await load('/src/components/PanelView.tsx'),
            Tabs: await load('/src/components/Tabs.tsx'),
            Collapsible: await load('/src/components/Collapsible.tsx'),
            FilterPopover: await load('/src/components/FilterPopover.tsx'),
        })
    } finally {
        await server.close()
    }
}

let render

test('panel view: back button, focusable heading, direction class and scrolling body', async () => {
    await withModules(({ PanelView }) => {
        const html = render(PanelView, {
            viewKey: 'site:a', direction: 'back', title: 'Farmland · 11.5 ha', subtitle: 'osm_way_1',
            regionLabel: 'Development site osm_way_1', busy: true,
            back: { label: 'Close development site details', title: 'Back to results', onClick: () => {} },
        }, 'Body text')
        assert.match(html, /<section[^>]*aria-label="Development site osm_way_1"/)
        assert.match(html, /class="panel-view panel-enter-back"/)
        assert.match(html, /<button[^>]*aria-label="Close development site details"[^>]*title="Back to results"/)
        assert.match(html, /<h3[^>]*tabindex="-1"[^>]*>Farmland · 11\.5 ha<\/h3>/)
        assert.match(html, /class="panel-body"[^>]*aria-busy="true"[^>]*>Body text/)

        const home = render(PanelView, { viewKey: 'home', direction: 'forward', title: 'Results', regionLabel: 'Results' })
        assert.match(home, /panel-enter-forward/)
        assert.doesNotMatch(home, /<button/)
    })
})

test('tabs: one tab list, only the selected panel is rendered', async () => {
    await withModules(({ Tabs }) => {
        const html = render(Tabs, {
            label: 'Facility details sections',
            selected: 'evidence',
            onSelect: () => {},
            tabs: [
                { id: 'overview', label: 'Overview', content: 'Overview content' },
                { id: 'evidence', label: 'Evidence', content: 'Evidence content' },
                { id: 'report', label: 'Report', content: 'Report content' },
            ],
        })
        assert.match(html, /role="tablist"[^>]*aria-label="Facility details sections"/)
        assert.equal(html.match(/role="tab"/g).length, 3)
        assert.equal(html.match(/aria-selected="true"/g).length, 1)
        assert.match(html, /aria-selected="true"[^>]*>Evidence</)
        assert.equal(html.match(/role="tabpanel"/g).length, 1)
        assert.match(html, /Evidence content/)
        assert.doesNotMatch(html, /Overview content|Report content/)
    })
})

test('collapsible: closed by default, open on request', async () => {
    await withModules(({ Collapsible }) => {
        const closed = render(Collapsible, { title: 'Automated screening' }, 'Rows')
        assert.match(closed, /<button[^>]*aria-expanded="false"[^>]*>.*Automated screening/)
        assert.match(closed, /class="collapsible-content"/)
        assert.match(render(Collapsible, { title: 'Automated screening', defaultOpen: true }, 'Rows'), /aria-expanded="true"/)
    })
})

test('filter popover: badge and quick reset only when filters are active', async () => {
    await withModules(({ FilterPopover }) => {
        const idle = render(FilterPopover, { label: 'Site filters', activeCount: 0, onReset: () => {} }, 'Inputs')
        // An empty, hidden placeholder keeps the badge's space so the popover never moves.
        assert.match(idle, /<button[^>]*aria-expanded="false"[^>]*>Site filters<span class="filter-chip-count placeholder" aria-hidden="true"><\/span><\/button>/)
        assert.doesNotMatch(idle, /active</)
        assert.match(idle, /<button[^>]*class="filter-clear is-hidden"[^>]*disabled=""[^>]*aria-hidden="true"/)
        const active = render(FilterPopover, { label: 'Site filters', activeCount: 2, onReset: () => {} }, 'Inputs')
        assert.match(active, /aria-label="2 active"[^>]*>2</)
        assert.match(active, /<button type="button" class="filter-clear">Reset<\/button>/)
        assert.doesNotMatch(render(FilterPopover, { label: 'Site filters', activeCount: 2 }, 'Inputs'), />Reset</)
    })
})
