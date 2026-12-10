import { formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, formatCoordinates, formatReportedEnergy, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Consumer } from '../consumerMatching'
import { formatThermalStatus } from '../heatSources'
import { screeningNote } from '../screeningCopy'
import Collapsible from './Collapsible'
import { assistantAttributes } from '../assistant/selection'
import type { HeatSourceSearch } from '../heatSources'

export type HeatSourceState =
    | { kind: 'loading' }
    | { kind: 'error', message: string }
    | { kind: 'result', search: HeatSourceSearch }

type Props = {
    state: HeatSourceState
    onSelectFacility: (facilityId: string) => void
    // RH-45: the search radius used for this result (10 km unless the map filters narrow it).
    radiusKm?: number
} & ({ consumer: Consumer, point?: never } | { consumer?: never, point: NonNullable<Consumer['position']> })

// RH-43: industrial facilities near a selected consumer or map point, nearest first.
// RH-51: rendered inside the Explore panel view, which supplies the title and the back button.
function HeatSourcePanel({ consumer, point, state, onSelectFacility, radiusKm = SEARCH_RADIUS_KM }: Props) {
    const radius = `${radiusKm.toLocaleString('en', { maximumFractionDigits: 1 })} km`
    const sources = state.kind === 'result' ? state.search.sources : []

    return (
        <div className="heat-source-panel" {...assistantAttributes({ consumer: consumer?.id, component: consumer ? 'consumer' : undefined })}>
            {consumer && (
                <>
                    <p className="heat-source-consumer">
                        {formatConsumerCategory(consumer.category)} · {formatConsumerCertainty(consumer.certainty)}
                    </p>
                    {/* Only safe http(s) links become links; anything else is shown as plain text. */}
                    <p className="heat-source-consumer-source"><span>Source · </span>{consumer.sourceUrl
                        ? <a href={consumer.sourceUrl} target="_blank" rel="noopener noreferrer">{consumer.sourceName ?? 'Consumer source'}</a>
                        : <span>{consumer.sourceName ?? 'Source unavailable'}</span>}</p>

                </>
            )}
            <p className="source-coordinates">{formatCoordinates(consumer?.position ?? point ?? null)}</p>

            <h3>Potential heat sources within {radius}{state.kind === 'result' && ` (${sources.length})`}</h3>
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
                            <span className="source-satellite">Satellite evidence · {formatThermalStatus(source.thermal)}</span>
                        </li>
                    ))}
                </ol>
            )}
            {consumer?.notes && <Collapsible title="Site notes"><p>{screeningNote(consumer.notes)}</p></Collapsible>}
            {state.kind === 'result' && state.search.notes.length > 0 && (
                <Collapsible title="Distance and screening notes">
                    {state.search.notes.map((note) => <p className="heat-source-note" key={note}>{screeningNote(note)}</p>)}
                </Collapsible>
            )}
        </div>
    )
}

export default HeatSourcePanel
