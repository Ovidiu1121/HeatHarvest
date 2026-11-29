import { useLayoutEffect, useRef, useState } from 'react'
import './App.css'
import FacilityMap from './components/FacilityMap'
import type { FacilityMapTarget } from './components/FacilityMap'
import HeroExperience from './components/HeroExperience'
import ThermalDashboard from './components/ThermalDashboard'
import CompareAudit from './components/CompareAudit'
import type { FacilityComparison } from './comparison'

const API_URL = 'http://127.0.0.1:8000'
// Zoom used when a facility is opened from the comparison table.
const FACILITY_ZOOM = 13

type Page = 'Explore' | 'Opportunity Analysis' | 'Compare & Audit'

function App() {
  const [activePage, setActivePage] = useState<Page>('Explore')
  // Shared across pages (RH-47).
  const [selectedFacilityId, setSelectedFacilityId] = useState('')
  const [mapTarget, setMapTarget] = useState<FacilityMapTarget | null>(null)
  const mapSection = useRef<HTMLElement>(null)
  const pendingMapScroll = useRef(false)

  useLayoutEffect(() => {
    if (activePage === 'Explore' && pendingMapScroll.current) {
      pendingMapScroll.current = false
      mapSection.current?.focus({ preventScroll: true })
      mapSection.current?.scrollIntoView({ block: 'start', behavior: 'instant' })
    }
  }, [activePage])

  function scrollToMap() {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    mapSection.current?.focus({ preventScroll: true })
    mapSection.current?.scrollIntoView({ block: 'start', behavior: reducedMotion ? 'instant' : 'smooth' })
  }

  const pages: Page[] = [
    'Explore',
    'Opportunity Analysis',
    'Compare & Audit',
  ]

  function openThermalEvidence(facilityId: string) {
    setSelectedFacilityId(facilityId)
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

  return (
    <div className="app">
      <header className="header">
        <h1>HeatHarvest</h1>
        <p>Industrial Waste Heat Opportunity Platform</p>
      </header>

      <nav className="navigation" aria-label="Main navigation">
        {pages.map((page) => (
          <button
            key={page}
            className={activePage === page ? 'active' : ''}
            onClick={() => setActivePage(page)}
            aria-current={activePage === page ? 'page' : undefined}
          >
            {page}
          </button>
        ))}
      </nav>

      <main className="content">
        <h2>{activePage}</h2>


        {activePage === 'Explore' && <HeroExperience onExplore={scrollToMap} />}

        <section ref={mapSection} id="explore-map" aria-label="Opportunity map and filters" tabIndex={-1} hidden={activePage !== 'Explore'}>
          <FacilityMap
            selectedId={selectedFacilityId}
            onSelect={setSelectedFacilityId}
            onOpenThermalEvidence={openThermalEvidence}
            target={mapTarget}
          />
        </section>


        {activePage === 'Opportunity Analysis' && (
          <ThermalDashboard facilityId={selectedFacilityId} onSelectFacility={setSelectedFacilityId} />
        )}

        {activePage === 'Compare & Audit' && (
          <CompareAudit apiUrl={API_URL} onOpenFacility={openOnMap} />
        )}
      </main>
    </div>
  )
}

export default App
