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

// The filter controls expand in the toolbar, before the map.
function FilterPopover({ label, activeCount, onReset, children }: Props) {
    const [open, setOpen] = useState(false)
    const container = useRef<HTMLDivElement>(null)
    const button = useRef<HTMLButtonElement>(null)
    const panelId = useId()

    useEffect(() => {
        if (!open) return
        const closeOutside = (event: MouseEvent) => {
            if (!container.current?.contains(event.target as Node)) setOpen(false)
        }
        const closeOnEscape = (event: KeyboardEvent) => {
            if (event.key !== 'Escape') return
            setOpen(false)
            button.current?.focus()
        }
        document.addEventListener('click', closeOutside)
        document.addEventListener('keydown', closeOnEscape)
        return () => {
            document.removeEventListener('click', closeOutside)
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
                <Icon name="sliders" />{label}
                {activeCount > 0 && <span className="filter-chip-count" aria-label={`${activeCount} active`}>{activeCount}</span>}
            </button>
            {onReset && activeCount > 0 && !open && (
                <button type="button" className="filter-clear" onClick={onReset}>Reset</button>
            )}
            <div id={panelId} className="filter-popover" hidden={!open}>
                {open && children}
            </div>
        </div>
    )
}

export default FilterPopover
