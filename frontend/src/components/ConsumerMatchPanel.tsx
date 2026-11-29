import { screeningNote } from '../screeningCopy'
import type { Facility } from '../consumerMatching'

function formatScore(score: number | null): string {
    return score === null ? 'Unavailable' : `${score.toLocaleString('en', { maximumSignificantDigits: 5 })} / 100`
}

// The facility's preliminary geographic ranking (RH-17), shown in the plant details.
function RankingSummary({ facility }: { facility: Facility }) {
    const { opportunityScore, confidenceScore, reasons } = facility.matching
    return (
        <section className="consumer-match-panel" aria-label={`Consumer matches for ${facility.name}`}>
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
                    <ul>{reasons.map((reason, index) => <li key={index}>{screeningNote(reason)}</li>)}</ul>
                </details>
            )}
        </section>
    )
}

export default RankingSummary
