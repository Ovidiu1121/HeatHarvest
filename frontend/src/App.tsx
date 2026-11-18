
import { useState } from 'react'
import './App.css'
import FacilityMap from './components/FacilityMap'
import ThermalDashboard from './components/ThermalDashboard'

type Page = 'Explore' | 'Opportunity Analysis' | 'Compare & Audit'

function App() {
  const [activePage, setActivePage] = useState<Page>('Explore')

  const pages: Page[] = [
    'Explore',
    'Opportunity Analysis',
    'Compare & Audit',
  ]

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
            <p>Explore industrial facilities and thermal observations.</p>
            <FacilityMap />
          </>
        )}


        {activePage === 'Opportunity Analysis' && (
          <ThermalDashboard />
        )}

        {activePage === 'Compare & Audit' && (
          <p>Compare opportunities and review supporting data.</p>
        )}
      </main>
    </div>
  )
}

export default App
