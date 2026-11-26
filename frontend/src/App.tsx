import { useState } from 'react'
import './App.css'
import FacilityMap from './components/FacilityMap'
import type { MapView } from './components/FacilityMap'
import ThermalDashboard from './components/ThermalDashboard'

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
          <>
            <p>Explore industrial facilities, potential development sites, and existing consumers in the pilot area.</p>
            <FacilityMap
              selectedId={selectedFacilityId}
              onSelect={setSelectedFacilityId}
              onOpenThermalEvidence={openThermalEvidence}
              view={mapView}
              onViewChange={setMapView}
            />
          </>
        )}


        {activePage === 'Opportunity Analysis' && (
          <ThermalDashboard facilityId={selectedFacilityId} onSelectFacility={setSelectedFacilityId} />
        )}

        {activePage === 'Compare & Audit' && (
          <p>Compare opportunities and review supporting data.</p>
        )}
      </main>
    </div>
  )
}

export default App
