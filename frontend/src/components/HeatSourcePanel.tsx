import { formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, formatReportedEnergy, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Consumer } from '../consumerMatching'
import { formatThermalStatus } from '../heatSources'
import type { HeatSourceSearch } from '../heatSources'

export type HeatSourceState =
    | { kind: 'loading' }
    | { kind: 'error', message: string }
    | { kind: 'result', search: HeatSourceSearch }

type Props = {
    consumer: Consumer
    state: HeatSourceState
    onSelectFacility: (facilityId: string) => void
    // RH-45: the search radius used for this result (10 km unless the map filters narrow it).
    radiusKm?: number
}

// RH-43: industrial facilities near a selected consumer, nearest first.
function HeatSourcePanel({ consumer, state, onSelectFacility, radiusKm = SEARCH_RADIUS_KM }: Props) {
    const radius = `${radiusKm.toLocaleString('en', { maximumFractionDigits: 1 })} km`
    const sources = state.kind === 'result' ? state.search.sources : []

    return (
        <section className="heat-source-panel" aria-label={`Heat sources near ${consumer.name}`} aria-busy={state.kind === 'loading'}>
            <h3>{consumer.name}</h3>
            <p className="heat-source-consumer">
                {formatConsumerCategory(consumer.category)} · {formatConsumerCertainty(consumer.certainty)}
            </p>

            <h4>Potential heat sources within {radius}{state.kind === 'result' && ` (${sources.length})`}</h4>
            {state.kind === 'loading' && <p role="status">Searching for nearby industrial facilities…</p>}
            {state.kind === 'error' && <p role="alert">{state.message}</p>}
            {state.kind === 'result' && sources.length === 0 && (
                <p>No industrial facilities in the pilot data are within {radius} of this consumer.</p>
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
