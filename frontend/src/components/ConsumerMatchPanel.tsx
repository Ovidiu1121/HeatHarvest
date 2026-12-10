import { screeningNote } from '../screeningCopy'
import type { Facility } from '../consumerMatching'

// One decimal, as in Compare & Audit: the extra digits suggest a precision the screening does not have.
function formatScore(score: number | null): string {
    return score === null ? 'Unavailable' : `${score.toLocaleString('en', { maximumFractionDigits: 1 })} / 100`
}

// The facility's preliminary geographic ranking (RH-17), shown in the plant details.
function RankingSummary({ facility }: { facility: Facility }) {
    const { opportunityScore, confidenceScore, reasons } = facility.matching
    return (
        <section className="consumer-match-panel" aria-label={`Consumer matches for ${facility.name}`}>
            <dl className="consumer-match-scores">
                <div>
                    <dt>Preliminary geographic priority</dt>
                    <dd className={opportunityScore === null ? 'unavailable' : undefined}>{formatScore(opportunityScore)}</dd>
                </div>
                <div>
                    <dt>Inventory confidence</dt>
                    <dd className={confidenceScore === null ? 'unavailable' : undefined}>{formatScore(confidenceScore)}</dd>
                </div>
            </dl>
            {reasons.length > 0 && (
                <details>
                    <summary>Ranking details</summary>
                    <ul>{reasons.map((reason, index) => <li key={index}>{screeningNote(reason)}</li>)}</ul>
                </details>
            )}
        </section>
    )
}

export default RankingSummary
