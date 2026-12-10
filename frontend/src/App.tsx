import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import './App.css'
import Icon from './components/Icon'
import FacilityMap from './components/FacilityMap'
import SiteFooter from './components/SiteFooter'
import type { Attribution } from './developmentSites'
import type { FacilityMapTarget } from './components/FacilityMap'
import HeroExperience from './components/HeroExperience'
import type { FacilityComparison } from './comparison'
import { API_URL } from './apiUrl'
import { readUrlState, writeUrlState } from './urlState'
import type { Page } from './urlState'
import AssistantProvider from './assistant/AssistantProvider'
import AssistantBoundary from './assistant/AssistantBoundary'
import AssistantPagePublisher from './assistant/AssistantPagePublisher'
import AssistantUiLoader from './assistant/AssistantUiLoader'
import './assistant/Assistant.css'

const ThermalDashboard = lazy(() => import('./components/ThermalDashboard'))
const CompareAudit = lazy(() => import('./components/CompareAudit'))

// Zoom used when a facility is opened from the comparison table.
const FACILITY_ZOOM = 13

function App() {
  // The page and the selected facility start from the address, so a refresh or a sent link opens the same view.
  const [activePage, setActivePage] = useState<Page>(() => readUrlState(window.location.search).page)
  // Shared across pages (RH-47).
  const [selectedFacilityId, setSelectedFacilityId] = useState(() => readUrlState(window.location.search).facilityId)
  const [mapTarget, setMapTarget] = useState<FacilityMapTarget | null>(null)
  const [siteSources, setSiteSources] = useState<Attribution[]>([])
  const mapSection = useRef<HTMLElement>(null)
  const pendingMapScroll = useRef(false)
  const mainRef = useRef<HTMLElement>(null)
  const pendingAnalysisFocus = useRef(false)

  useLayoutEffect(() => {
    if (activePage === 'Opportunity Analysis' && pendingAnalysisFocus.current) {
      pendingAnalysisFocus.current = false
      mainRef.current?.focus({ preventScroll: true })
    }
    if (activePage === 'Explore' && pendingMapScroll.current) {
      pendingMapScroll.current = false
      mapSection.current?.focus({ preventScroll: true })
      mapSection.current?.scrollIntoView({ block: 'start', behavior: 'instant' })
    }
  }, [activePage])

  // Keep the address in step: a page change adds a history entry (so Back works), a facility change replaces it.
  useEffect(() => {
    const next = writeUrlState({ page: activePage, facilityId: selectedFacilityId })
    if (next === window.location.search) return
    const samePage = readUrlState(window.location.search).page === activePage
    const url = `${window.location.pathname}${next}${samePage ? window.location.hash : ''}`
    if (samePage) window.history.replaceState(null, '', url)
    else window.history.pushState(null, '', url)
  }, [activePage, selectedFacilityId])

  useEffect(() => {
    function followAddress() {
      const state = readUrlState(window.location.search)
      setActivePage(state.page)
      setSelectedFacilityId(state.facilityId)
    }
    window.addEventListener('popstate', followAddress)
    return () => window.removeEventListener('popstate', followAddress)
  }, [])

  const pages: Page[] = [
    'Explore',
    'Opportunity Analysis',
    'Compare & Audit',
  ]

  function openThermalEvidence(facilityId: string) {
    setSelectedFacilityId(facilityId)
    pendingAnalysisFocus.current = true
    setActivePage('Opportunity Analysis')
    window.scrollTo({ top: 0 })
  }

  // RH-46: open a compared facility on the Explore map, centred on its location.
  function openOnMap(facility: FacilityComparison) {
    setSelectedFacilityId(facility.id)
    setMapTarget({ view: facility.position ? { center: facility.position, zoom: FACILITY_ZOOM } : null })
    pendingMapScroll.current = true
    setActivePage('Explore')
  }

  const icons = { Explore: 'map', 'Opportunity Analysis': 'chart', 'Compare & Audit': 'table' } as const
  return (
    <AssistantProvider apiUrl={API_URL}>
    <div className="app">
      <a className="skip-link" href={activePage === 'Explore' ? '#explore-map' : '#main'}>Skip to workspace</a>
      <header className="header">
        <div className="header-inner">
          <span className="wordmark"><Icon name="brand" />HeatHarvest</span>
          <nav className="navigation" aria-label="Main navigation">
            {pages.map((page) => (
              <button
                key={page}
                className={activePage === page ? 'active' : ''}
                onClick={() => setActivePage(page)}
                aria-current={activePage === page ? 'page' : undefined}
              >
                <Icon name={icons[page]} /><span>{page}</span>
              </button>
            ))}
          </nav>
          <span className="pilot-location"><Icon name="pin" />Ploiești–Brazi <span>pilot</span></span>
        </div>
      </header>

      <main ref={mainRef} className="content" id="main" tabIndex={-1}>

        {activePage === 'Explore' && <HeroExperience />}

        <section ref={mapSection} id="explore-map" aria-label="Opportunity map and filters" tabIndex={-1} hidden={activePage !== 'Explore'}>
          <FacilityMap
            selectedId={selectedFacilityId}
            onSelect={setSelectedFacilityId}
            onOpenThermalEvidence={openThermalEvidence}
            target={mapTarget}
            onSiteSources={setSiteSources}
          />
        </section>

        <Suspense fallback={<p role="status">Loading workspace…</p>}>
          {activePage === 'Opportunity Analysis' && (
            <ThermalDashboard facilityId={selectedFacilityId} onSelectFacility={setSelectedFacilityId} />
          )}

          {activePage === 'Compare & Audit' && (
            <CompareAudit apiUrl={API_URL} onOpenFacility={openOnMap} />
          )}
        </Suspense>
      </main>

      <SiteFooter siteSources={siteSources} />

      {/* The assistant sits outside <main>, so it survives page switches and never re-mounts page content. */}
      <AssistantBoundary>
        <AssistantPagePublisher page={activePage} facilityId={selectedFacilityId} />
        <AssistantUiLoader />
      </AssistantBoundary>
    </div>
    </AssistantProvider>
  )
}

export default App
