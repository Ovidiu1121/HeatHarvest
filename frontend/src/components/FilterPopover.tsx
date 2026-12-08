import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import Icon from './Icon'
import './ExplorePanel.css'

type Props = {
    label: string
    activeCount: number
    onReset?: () => void
    children?: ReactNode
}

// Both filter panels are anchored to the toolbar, including when its controls wrap.
function FilterPopover({ label, activeCount, onReset, children }: Props) {
    const [open, setOpen] = useState(false)
    const container = useRef<HTMLDivElement>(null)
    const button = useRef<HTMLButtonElement>(null)
    const panelId = useId()

    useEffect(() => {
        if (!open) return
        const closeOutside = (event: Event) => {
            if (!container.current?.contains(event.target as Node)) setOpen(false)
        }
        const closeOnEscape = (event: KeyboardEvent) => {
            if (event.key !== 'Escape') return
            setOpen(false)
            button.current?.focus({ preventScroll: true })
        }
        document.addEventListener('click', closeOutside)
        document.addEventListener('focusin', closeOutside)
        document.addEventListener('keydown', closeOnEscape)
        return () => {
            document.removeEventListener('click', closeOutside)
            document.removeEventListener('focusin', closeOutside)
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
                {activeCount === 0 && <Icon name="sliders" />}{label}
                {activeCount > 0 && <span className="icon filter-chip-count" aria-label={`${activeCount} active`}>{activeCount}</span>}
            </button>
            {onReset && (
                <span className="filter-quick-reset">
                    {activeCount > 0 && !open && <button type="button" className="filter-clear" onClick={onReset}>Reset</button>}
                </span>
            )}
            <div id={panelId} className="filter-popover" hidden={!open}>
                {open && children}
            </div>
        </div>
    )
}

export default FilterPopover
