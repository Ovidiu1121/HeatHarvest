import { useEffect, useRef } from 'react'
import './HeroExperience.css'

const VISUALIZATION_URL = `${import.meta.env.BASE_URL}visualization/index.html?embed=1`

export default function HeroExperience() {
  const pendingResize = useRef(0)
  const resizeObserver = useRef<ResizeObserver | null>(null)

  useEffect(() => () => {
    resizeObserver.current?.disconnect()
    cancelAnimationFrame(pendingResize.current)
  }, [])

  function resizeToContent(frame: HTMLIFrameElement) {
    resizeObserver.current?.disconnect()
    const content = frame.contentDocument?.querySelector('main')
    if (!content) return

    function updateHeight() {
      const height = content?.getBoundingClientRect().height
      if (height) frame.style.height = `${Math.ceil(height)}px`
    }

    updateHeight()
    resizeObserver.current = new ResizeObserver(() => {
      cancelAnimationFrame(pendingResize.current)
      pendingResize.current = requestAnimationFrame(updateHeight)
    })
    resizeObserver.current.observe(content)
  }

  return (
    <section className="hero-experience" aria-label="Illustrative heat recovery model">
      <iframe
        className="hero-experience__frame"
        title="HeatHarvest interactive 3D visualization"
        src={VISUALIZATION_URL}
        onLoad={(event) => resizeToContent(event.currentTarget)}
      />
    </section>
  )
}
