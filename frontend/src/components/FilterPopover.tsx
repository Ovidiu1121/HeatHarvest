import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import './ExplorePanel.css'

type Props = {
    label: string
    activeCount: number
    onReset?: () => void
    children?: ReactNode
}

// A compact filter button; the filters open in a panel that floats over the map,
// so the page layout and the map position never change. Closes on outside click or Escape.
function FilterPopover({ label, activeCount, onReset, children }: Props) {
    const [open, setOpen] = useState(false)
    const container = useRef<HTMLDivElement>(null)
    const button = useRef<HTMLButtonElement>(null)
    const panelId = useId()

    useEffect(() => {
        if (!open) return
        const closeOutside = (event: PointerEvent) => {
            if (!container.current?.contains(event.target as Node)) setOpen(false)
        }
        const closeOnEscape = (event: KeyboardEvent) => {
            if (event.key !== 'Escape') return
            setOpen(false)
            button.current?.focus()
        }
        document.addEventListener('pointerdown', closeOutside)
        document.addEventListener('keydown', closeOnEscape)
        return () => {
            document.removeEventListener('pointerdown', closeOutside)
            document.removeEventListener('keydown', closeOnEscape)
        }
    }, [open])

    return (
        <div className="filter-menu" ref={container}>
            <button
                ref={button}
                type="button"
                className={`filter-toggle${activeCount ? ' active' : ''}`}
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => setOpen(!open)}
            >
                {label}
                {/* The badge keeps its place even when empty, so the popover never moves while filters change. */}
                {activeCount > 0
                    ? <span className="filter-chip-count" aria-label={`${activeCount} active`}>{activeCount}</span>
                    : <span className="filter-chip-count placeholder" aria-hidden="true" />}
            </button>
            {/* The quick reset keeps its place too and is only shown while filters are on and the popover is closed,
                so showing it never reflows the controls or moves the map. */}
            {onReset && (() => {
                const shown = activeCount > 0 && !open
                return (
                    <button type="button" className={`filter-clear${shown ? '' : ' is-hidden'}`} onClick={onReset}
                        disabled={!shown} aria-hidden={!shown || undefined} tabIndex={shown ? undefined : -1}>
                        Reset
                    </button>
                )
            })()}
            <div id={panelId} className="filter-popover" hidden={!open}>
                {open && children}
            </div>
        </div>
    )
}

export default FilterPopover
