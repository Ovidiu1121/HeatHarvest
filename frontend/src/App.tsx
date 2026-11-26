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
          <section className="compare-empty" aria-label="Compare and audit preview">
            <div className="compare-empty-header">
              <span className="compare-badge">Planned</span>
              <h3>Side-by-side comparison &amp; audit workspace</h3>
            </div>
            <p>Compare opportunities and review supporting data.</p>
            <div className="compare-preview-grid">
              <article className="compare-preview-card">
                <h4>Facility &amp; Site Comparison</h4>
                <p>Evaluate pilot facilities, nearby consumers, and screened land candidates side by side.</p>
              </article>
              <article className="compare-preview-card">
                <h4>Provenance &amp; Data Audit</h4>
                <p>Trace reported industrial figures, satellite observation counts, and screening limits in one log.</p>
              </article>
            </div>
            <div className="compare-actions">
              <button type="button" className="compare-action-primary" onClick={() => setActivePage('Explore')}>
                Return to Pilot Map
              </button>
              <button type="button" className="compare-action-secondary" onClick={() => setActivePage('Opportunity Analysis')}>
                View Thermal Analysis
              </button>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
