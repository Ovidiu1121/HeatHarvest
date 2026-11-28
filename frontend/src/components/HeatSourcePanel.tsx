import type { ReactNode } from 'react'
import { formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, formatCoordinates, formatReportedEnergy, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Consumer } from '../consumerMatching'
import { formatThermalStatus } from '../heatSources'
import type { HeatSourceSearch } from '../heatSources'

export type HeatSourceState =
    | { kind: 'loading' }
    | { kind: 'error', message: string }
    | { kind: 'result', search: HeatSourceSearch }

type Props = {
    state: HeatSourceState
    onSelectFacility: (facilityId: string) => void
    closeControl: ReactNode
    // RH-45: the search radius used for this result (10 km unless the map filters narrow it).
    radiusKm?: number
} & ({ consumer: Consumer, point?: never } | { consumer?: never, point: NonNullable<Consumer['position']> })

// RH-43: industrial facilities near a selected consumer or map point, nearest first.
function HeatSourcePanel({ consumer, point, state, onSelectFacility, closeControl, radiusKm = SEARCH_RADIUS_KM }: Props) {
    const radius = `${radiusKm.toLocaleString('en', { maximumFractionDigits: 1 })} km`
    const sources = state.kind === 'result' ? state.search.sources : []
    const title = consumer?.name ?? 'selected map point'

    return (
        <section className="heat-source-panel" aria-label={`Heat sources near ${title}`} aria-busy={state.kind === 'loading'}>
            {closeControl}
            <h3>{consumer?.name ?? 'Selected map point'}</h3>
            {consumer && (
                <>
                    <p className="heat-source-consumer">
                        {formatConsumerCategory(consumer.category)} · {formatConsumerCertainty(consumer.certainty)}
                    </p>
                    {consumer.sourceUrl && <p><a href={consumer.sourceUrl} target="_blank" rel="noopener noreferrer">{consumer.sourceName ?? 'Consumer source'}</a></p>}
                    {consumer.notes && <p>{consumer.notes}</p>}
                </>
            )}
            <p>{formatCoordinates(consumer?.position ?? point ?? null)}</p>

            <h4>Potential heat sources within {radius}{state.kind === 'result' && ` (${sources.length})`}</h4>
            {state.kind === 'loading' && <p role="status">Searching for nearby industrial facilities…</p>}
            {state.kind === 'error' && <p role="alert">{state.message}</p>}
            {state.kind === 'result' && sources.length === 0 && (
                <p>No industrial facilities in the pilot data are within {radius} of this {consumer ? 'consumer' : 'map point'}.</p>
            )}
            {sources.length > 0 && (
                <ol className="heat-source-list" aria-label="Heat sources ordered by distance">
                    {sources.map((source) => (
                        <li key={source.id}>
                            <button type="button" className="heat-source-select" onClick={() => onSelectFacility(source.id)}>
                                {source.name}
                            </button>
                            <span>{formatConsumerDistance(source.distanceKm)} straight-line distance</span>
                            <span>{[source.operator, source.sector].filter(Boolean).join(' · ') || 'Operator and sector unavailable'}</span>
                            {source.reported.electricityMwhYear !== null && (
                                <span>Reported electricity: {formatReportedEnergy(source.reported.electricityMwhYear)}
                                    {source.reported.reportYear !== null && ` (${source.reported.reportYear})`}</span>
                            )}
                            {source.reported.heatMwhYear !== null && (
                                <span>Reported heat: {formatReportedEnergy(source.reported.heatMwhYear)}
                                    {source.reported.reportYear !== null && ` (${source.reported.reportYear})`}</span>
                            )}
                            <span>{formatThermalStatus(source.thermal)}</span>
                        </li>
                    ))}
                </ol>
            )}
            {state.kind === 'result' && state.search.notes.map((note) => (
                <p className="heat-source-note" key={note}>{note}</p>
            ))}
        </section>
    )
}

export default HeatSourcePanel
