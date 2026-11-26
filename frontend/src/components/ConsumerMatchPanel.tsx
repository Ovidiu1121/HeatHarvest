import { formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Consumer, Facility } from '../consumerMatching'

// RH-45: the consumers left after the map filters; null when no filter is active.
export type FilteredConsumers = {
    consumers: Consumer[]
    total: number | null
    updating: boolean
    error: string | null
}

function formatScore(score: number | null): string {
    return score === null ? 'Unavailable' : `${score.toLocaleString('en', { maximumSignificantDigits: 5 })} / 100`
}

function ConsumerMatchPanel({ facility, filtered = null, showConsumers = true }: {
    facility: Facility
    filtered?: FilteredConsumers | null
    showConsumers?: boolean
}) {
    const { consumers: allConsumers, inventoryStatus, confirmedEmpty, opportunityScore, confidenceScore, reasons } = facility.matching
    const consumers = filtered ? filtered.consumers : allConsumers

    return (
        <section className="consumer-match-panel" aria-label={`Consumer matches for ${facility.name}`}>
            <h3>{facility.name}</h3>
            <dl className="consumer-match-scores">
                <div>
                    <dt>Preliminary geographic priority</dt>
                    <dd>{formatScore(opportunityScore)}</dd>
                </div>
                <div>
                    <dt>Inventory confidence</dt>
                    <dd>{formatScore(confidenceScore)}</dd>
                </div>
            </dl>
            {reasons.length > 0 && (
                <details>
                    <summary>Ranking details</summary>
                    <ul>{reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
                </details>
            )}

            {showConsumers && <>
            <h4>Potential heat consumers{filtered
                ? filtered.total !== null && ` (${consumers.length} of ${filtered.total} shown)`
                : consumers.length > 0 && ` (${consumers.length})`}</h4>
            {filtered?.updating && <p role="status">Updating filtered consumers...</p>}
            {filtered?.error && <p role="alert">{filtered.error}</p>}
            {filtered && !filtered.updating && !filtered.error && consumers.length === 0 && allConsumers.length > 0 && (
                <p>No consumers match the current filters. Change or reset the filters to see more.</p>
            )}
            {inventoryStatus === 'incomplete' && (
                <p>Consumer inventory is incomplete. {allConsumers.length > 0
                    ? 'Results are provisional.'
                    : 'No matches can be confirmed from the available records.'}</p>
            )}
            {inventoryStatus === 'unavailable' && <p>Consumer inventory unavailable.</p>}
            {inventoryStatus === 'unknown' && <p>Consumer inventory coverage is unavailable.</p>}
            {confirmedEmpty && <p>No potential consumers were found within {SEARCH_RADIUS_KM} km.</p>}
            {inventoryStatus === 'complete' && !confirmedEmpty && allConsumers.length === 0 && (
                <p>Usable consumer results are unavailable.</p>
            )}
            {consumers.length > 0 && (
                <>
                    <p>Heat demand and potential connections require separate verification.</p>
                    <ol className="consumer-match-list" aria-label="Consumers ordered by distance" tabIndex={0}>
                        {consumers.map((consumer) => (
                            <li key={consumer.id}>
                                <strong>{consumer.name}</strong>
                                <span>{formatConsumerCategory(consumer.category)} · {formatConsumerDistance(consumer.distanceKm)}</span>
                                <span>{formatConsumerCertainty(consumer.certainty)}</span>
                                {consumer.sourceUrl ? (
                                    <a href={consumer.sourceUrl} target="_blank" rel="noopener noreferrer">
                                        {consumer.sourceName ?? 'Consumer source'}
                                    </a>
                                ) : (
                                    <span>{consumer.sourceName ?? 'Source unavailable'}</span>
                                )}
                                {consumer.notes && (
                                    <details>
                                        <summary>Site notes</summary>
                                        <span>{consumer.notes}</span>
                                    </details>
                                )}
                            </li>
                        ))}
                    </ol>
                </>
            )}
            </>}
        </section>
    )
}

export default ConsumerMatchPanel
