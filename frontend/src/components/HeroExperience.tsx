import { useEffect, useRef, useState } from 'react'
import './HeroExperience.css'

const COLLAPSED_KEY = 'heatharvest.visualization.collapsed'
const VISUALIZATION_URL = `${import.meta.env.BASE_URL}visualization/index.html?embed=1`

export default function HeroExperience({ onExplore }: { onExplore: () => void }) {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSED_KEY) === 'true'
    } catch {
      return false
    }
  })
  const resizeObserver = useRef<ResizeObserver | null>(null)

  useEffect(() => () => resizeObserver.current?.disconnect(), [])

  function resizeToContent(frame: HTMLIFrameElement) {
    resizeObserver.current?.disconnect()
    const content = frame.contentDocument?.querySelector('main')
    if (!content) return

    function updateHeight() {
      const height = content?.getBoundingClientRect().height
      if (height) frame.style.height = `${Math.ceil(height)}px`
    }

    updateHeight()
    resizeObserver.current = new ResizeObserver(updateHeight)
    resizeObserver.current.observe(content)
  }

  function toggleCollapsed() {
    const next = !collapsed
    setCollapsed(next)
    try {
      localStorage.setItem(COLLAPSED_KEY, String(next))
    } catch {
      // The disclosure still works when storage is unavailable.
    }
  }

  return (
    <section className="hero-experience" aria-labelledby="hero-experience-title">
      <div className="hero-experience__bar">
        <h3 id="hero-experience-title">Illustrative 3D demonstration</h3>
        <div className="hero-experience__actions">
          <button type="button" onClick={onExplore} aria-controls="explore-map">
            Explore real opportunities
          </button>
          <button
            type="button"
            aria-expanded={!collapsed}
            aria-controls="hero-experience-visualization"
            onClick={toggleCollapsed}
          >
            {collapsed ? 'Expand visualization' : 'Collapse visualization'}
          </button>
        </div>
      </div>
      <div id="hero-experience-visualization" hidden={collapsed}>
        <iframe
          className="hero-experience__frame"
          title="HeatHarvest interactive 3D visualization"
          src={VISUALIZATION_URL}
          loading="lazy"
          onLoad={(event) => resizeToContent(event.currentTarget)}
        />
      </div>
    </section>
  )
}
