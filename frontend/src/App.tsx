import { useState } from 'react'
import './App.css'
import FacilityMap from './components/FacilityMap'
import type { MapView } from './components/FacilityMap'
import ThermalDashboard from './components/ThermalDashboard'
import CompareAudit from './components/CompareAudit'
import type { FacilityComparison } from './comparison'

const API_URL = 'http://127.0.0.1:8000'
// Zoom used when a facility is opened from the comparison table.
const FACILITY_ZOOM = 13

type Page = 'Explore' | 'Opportunity Analysis' | 'Compare & Audit'

function App() {
  const [activePage, setActivePage] = useState<Page>('Explore')
  // Shared across pages: the selected facility and the Explore map position (RH-47).
  // A future interactive thermal map can read the same state.
  const [selectedFacilityId, setSelectedFacilityId] = useState('')
  const [mapView, setMapView] = useState<MapView | null>(null)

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
    if (facility.position) setMapView({ center: facility.position, zoom: FACILITY_ZOOM })
    setActivePage('Explore')
    window.scrollTo({ top: 0 })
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


        {activePage === 'Explore' && (
          <FacilityMap
            selectedId={selectedFacilityId}
            onSelect={setSelectedFacilityId}
            onOpenThermalEvidence={openThermalEvidence}
            view={mapView}
            onViewChange={setMapView}
          />
        )}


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
