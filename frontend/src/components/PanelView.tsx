import type { ReactNode, Ref } from 'react'
import './ExplorePanel.css'

export type PanelDirection = 'forward' | 'back'

type Props = {
    // A new key replays the enter animation, so each view slides in when it opens.
    viewKey: string
    direction: PanelDirection
    title: ReactNode
    subtitle?: ReactNode
    back?: { label: string, title: string, onClick: () => void }
    backRef?: Ref<HTMLButtonElement>
    headingRef?: Ref<HTMLHeadingElement>
    regionLabel: string
    busy?: boolean
    children?: ReactNode
}

// RH-51: one view of the Explore side panel. The header stays put; only the body scrolls.
function PanelView({ viewKey, direction, title, subtitle, back, backRef, headingRef, regionLabel, busy, children }: Props) {
    return (
        <section key={viewKey} className={`panel-view panel-enter-${direction}`} aria-label={regionLabel}>
            <header className="panel-header">
                {back && (
                    <button ref={backRef} type="button" className="panel-back" aria-label={back.label} title={back.title}
                        onClick={back.onClick}>
                        <span aria-hidden="true">‹</span>
                    </button>
                )}
                <div className="panel-heading">
                    <h3 ref={headingRef} tabIndex={-1}>{title}</h3>
                    {subtitle && <p className="panel-subtitle">{subtitle}</p>}
                </div>
            </header>
            <div className="panel-body" aria-busy={busy || undefined}>{children}</div>
        </section>
    )
}

export default PanelView
