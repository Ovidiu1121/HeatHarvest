import { useId, useState } from 'react'
import type { ReactNode } from 'react'
import './ExplorePanel.css'

type Props = {
    title: string
    defaultOpen?: boolean
    children?: ReactNode
}

// RH-51: a foldable section whose height animates (grid rows 0fr → 1fr).
function Collapsible({ title, defaultOpen = false, children }: Props) {
    const [open, setOpen] = useState(defaultOpen)
    const id = useId()
    return (
        <div className={`collapsible${open ? ' open' : ''}`}>
            <button type="button" className="collapsible-toggle" aria-expanded={open} aria-controls={id}
                onClick={() => setOpen(!open)}>
                <span className="collapsible-chevron" aria-hidden="true">▸</span>
                {title}
            </button>
            <div id={id} className="collapsible-content" inert={!open || undefined}>
                <div className="collapsible-inner">{children}</div>
            </div>
        </div>
    )
}

export default Collapsible
