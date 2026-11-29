import { useId, useRef } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import './ExplorePanel.css'

type Tab = { id: string, label: string, content: ReactNode }

type Props = {
    label: string
    tabs: Tab[]
    selected: string
    onSelect: (id: string) => void
}

// RH-51: accessible tabs (ARIA tabs pattern). Only the selected panel is rendered.
function Tabs({ label, tabs, selected, onSelect }: Props) {
    const id = useId()
    const buttons = useRef<(HTMLButtonElement | null)[]>([])
    const current = tabs.find((tab) => tab.id === selected) ?? tabs[0]
    const index = tabs.indexOf(current)

    function onKeyDown(event: KeyboardEvent) {
        const last = tabs.length - 1
        const next = event.key === 'ArrowRight' ? (index === last ? 0 : index + 1)
            : event.key === 'ArrowLeft' ? (index === 0 ? last : index - 1)
                : event.key === 'Home' ? 0
                    : event.key === 'End' ? last
                        : null
        if (next === null) return
        event.preventDefault()
        onSelect(tabs[next].id)
        buttons.current[next]?.focus()
    }

    return (
        <div className="tabs">
            <div role="tablist" aria-label={label} className="tab-list" onKeyDown={onKeyDown}>
                {tabs.map((tab, position) => (
                    <button
                        key={tab.id}
                        ref={(element) => { buttons.current[position] = element }}
                        type="button"
                        role="tab"
                        id={`${id}-tab-${tab.id}`}
                        aria-selected={tab === current}
                        aria-controls={`${id}-panel`}
                        tabIndex={tab === current ? 0 : -1}
                        className="tab"
                        onClick={() => onSelect(tab.id)}
                    >
                        {tab.label}
                    </button>
                ))}
                <span className="tab-indicator" aria-hidden="true"
                    style={{ width: `${100 / tabs.length}%`, transform: `translateX(${index * 100}%)` }} />
            </div>
            <div key={current.id} role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-tab-${current.id}`}
                className="tab-panel" tabIndex={0}>
                {current.content}
            </div>
        </div>
    )
}

export default Tabs
