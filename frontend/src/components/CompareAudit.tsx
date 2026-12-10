import { useEffect, useState } from 'react'
import {
    byPriority,
    ComparisonApiError,
    fetchComparison,
    formatCategories,
    formatEnergy,
    formatKm,
    formatPriority,
    formatSites,
    formatThermal,
    sharedGapNote,
    sharedGaps,
} from '../comparison'
import type { Comparison, FacilityComparison } from '../comparison'
import { formatSourceName, formatSourceStatus } from '../evidence'
import { screeningNote } from '../screeningCopy'
import './CompareAudit.css'
import AskAboutButton from '../assistant/AskAboutButton'
import { assistantAttributes } from '../assistant/selection'

type Props = {
    apiUrl: string
    onOpenFacility: (facility: FacilityComparison) => void
}

type State = { kind: 'loading' } | { kind: 'error', message: string } | { kind: 'result', comparison: Comparison }

function plural(count: number, word: string): string {
    return `${count} ${word}${count === 1 ? '' : 's'}`
}

function ConsumerCounts({ facility }: { facility: FacilityComparison }) {
    const { consumers, inventoryStatus } = facility
    if (inventoryStatus !== 'incomplete' && inventoryStatus !== 'complete') {
        return inventoryStatus === 'unavailable' ? 'Inventory unavailable' : 'Inventory status unknown'
    }
    return (
        <>

            <strong>{consumers.total ?? 'Total not available'}</strong>
            {' '}({consumers.verified === null ? 'verified count not available' : `${consumers.verified} verified`})

            {inventoryStatus === 'incomplete' && <small>Partial inventory</small>}
        </>
    )
}

export function ComparisonTable({ comparison, onOpenFacility }: { comparison: Comparison, onOpenFacility: Props['onOpenFacility'] }) {
    const radius = `${comparison.consumerRadiusKm.toLocaleString('en')} km`
    return (
        <div className="compare-table-wrap" role="region" aria-label="Facility comparison table" tabIndex={0}>
            <table className="compare-table">
                <thead>
                    <tr>
                        <th scope="col">Facility</th>
                        <th scope="col">Geographic priority</th>
                        <th scope="col">Nearest consumer</th>
                        <th scope="col">Consumers within {radius}</th>
                        <th scope="col">Development sites</th>
                        <th scope="col">Satellite evidence</th>
                        <th scope="col">Reported energy</th>
                        <th scope="col">Data gaps</th>
                    </tr>
                </thead>
                <tbody>
                    {comparison.facilities.map((facility) => (
                        <tr key={facility.id} onClick={() => onOpenFacility(facility)}
                            {...assistantAttributes({ facility: facility.id, component: 'comparison-row' })}>
                            <th scope="row">
                                <button
                                    type="button"
                                    className="compare-open"
                                    title="Show on the map"
                                    onClick={(event) => {
                                        event.stopPropagation()
                                        onOpenFacility(facility)
                                    }}
                                >
                                    {facility.name}
                                </button>
                                <small>{facility.sector ?? 'Sector not available'}</small>
                                <AskAboutButton label={`${facility.name} in the comparison`} attachment={{
                                    text: `${facility.name} (comparison row)`,
                                    facility_id: facility.id,
                                    source_component: 'comparison-row',
                                    label: `Comparison row · ${facility.name}`,
                                }} />
                            </th>
                            <td className={facility.opportunityScore === null ? 'missing' : undefined}>
                                {formatPriority(facility.opportunityScore)}
                            </td>
                            <td className={facility.consumers.nearestKm === null ? 'missing' : undefined}>
                                {formatKm(facility.consumers.nearestKm)}
                            </td>
                            <td>
                                <ConsumerCounts facility={facility} />
                            </td>
                            <td className={facility.sites.availability === 'unavailable' ? 'missing' : undefined}>
                                {formatSites(facility.sites)}
                                {facility.sites.availability === 'partial' && <small>Partial data</small>}
                            </td>
                            <td>
                                <span>Landsat: {formatThermal(facility.thermal)}</span>
                                <small>ECOSTRESS: {formatSourceStatus(facility.sources.find((source) => source.id === 'ecostress')?.availability)}</small>
                            </td>
                            <td>
                                <span className={facility.reported.electricityMwhYear === null ? 'missing' : undefined}>
                                    Electricity: {formatEnergy(facility.reported.electricityMwhYear)}
                                </span>
                                <span className={facility.reported.heatMwhYear === null ? 'missing' : undefined}>
                                    Heat: {formatEnergy(facility.reported.heatMwhYear)}
                                </span>
                            </td>
                            <td>
                                <a href={`#audit-${facility.id}`} onClick={(event) => {
                                    event.stopPropagation()
                                    const details = document.getElementById(`audit-${facility.id}`)?.querySelector('details')
                                    if (details) details.open = true
                                }}>
                                    {facility.dataGaps.length === 0 ? 'None' : plural(facility.dataGaps.length, 'gap')}
                                </a>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    )
}

export function AuditCard({ facility, shared = [] }: { facility: FacilityComparison, shared?: string[] }) {
    const { thermal, reported } = facility
    const gaps = facility.dataGaps.filter((gap) => !shared.includes(gap))
    return (
        <article id={`audit-${facility.id}`} className="audit-card" tabIndex={-1} aria-label={`Sources and data gaps for ${facility.name}`}>
            <details>
                <summary><span><strong>{facility.name}</strong><small>{facility.sector ?? 'Sector unavailable'}</small></span></summary>
                <div className="audit-data">
                    <dl className="audit-sources">
                        {facility.sources.map((source) => (
                            <div key={source.id}>
                                <dt>{formatSourceName(source.id)}</dt>
                                <dd className={source.availability === 'complete' ? 'available' : source.availability === 'incomplete' ? undefined : 'missing'}>
                                    {formatSourceStatus(source.availability)}
                                    {source.id === 'landsat' && thermal.startDate && thermal.endDate && ` · ${thermal.startDate} to ${thermal.endDate}`}
                                </dd>
                            </div>
                        ))}
                        <div>
                            <dt>Reported energy</dt>
                            <dd className={reported.sourceUrl ? 'available' : 'missing'}>
                                {reported.sourceUrl ? (
                                    <a href={reported.sourceUrl} target="_blank" rel="noopener noreferrer">
                                        Public report{reported.reportYear !== null && ` (${reported.reportYear})`}
                                    </a>
                                ) : 'No public source'}
                            </dd>
                        </div>
                        <div>
                            <dt>Development sites</dt>
                            <dd className={facility.sites.availability === 'available' ? 'available' : 'missing'}>
                                {facility.sites.availability === 'available' ? 'Screened'
                                    : facility.sites.availability === 'partial' ? 'Partially screened'
                                        : screeningNote(facility.sites.reason ?? 'Not available')}
                            </dd>
                        </div>
                        <div><dt>Consumer categories</dt><dd>{formatCategories(facility.consumers.byCategory)}</dd></div>
                    </dl>
                    {gaps.length > 0 ? (
                        <>
                            <h3>{shared.length > 0 ? 'Also missing for this facility' : 'Missing or limited data'}</h3>
                            <ul>{gaps.map((gap) => <li key={gap}>{screeningNote(gap)}</li>)}</ul>
                        </>
                    ) : <p>{shared.length > 0 ? 'No further gaps for this facility.' : 'No missing values for the indicators above.'}</p>}
                </div>
            </details>
        </article>
    )
}

// RH-46: the five pilot facilities side by side, with where each value comes from and what is missing.
function CompareAudit({ apiUrl, onOpenFacility }: Props) {
    const [state, setState] = useState<State>({ kind: 'loading' })

    useEffect(() => {
        const controller = new AbortController()
        fetchComparison(apiUrl, controller.signal)
            .then((comparison) => setState({ kind: 'result', comparison }))
            .catch((cause) => {
                if (controller.signal.aborted) return
                setState({
                    kind: 'error',
                    message: cause instanceof ComparisonApiError ? cause.message : 'Could not load the facility comparison.',
                })
            })
        return () => controller.abort()
    }, [apiUrl])

    // Ranked by geographic priority, so the strongest candidate comes first in the table and the audit.
    const comparison = state.kind === 'result' ? { ...state.comparison, facilities: byPriority(state.comparison.facilities) } : null
    const shared = comparison ? sharedGaps(comparison.facilities) : []

    return (
        <div className="compare-audit">
            <header className="compare-header"><h1 className="page-heading">Compare &amp; Audit</h1>
                <p className="page-intro">Compare geographic opportunity and evidence coverage across the pilot.</p>
            </header>
            {state.kind === 'loading' && <p role="status">Loading the facility comparison...</p>}
            {state.kind === 'error' && <p role="alert">{state.message}</p>}
            {comparison && comparison.facilities.length === 0 && <p>No facilities are available to compare.</p>}
            {comparison && comparison.facilities.length > 0 && <>
                <div className="comparison-title"><h2 className="section-title">Facility comparison</h2>
                    <span>{comparison.facilities.length} {comparison.facilities.length === 1 ? 'facility' : 'facilities'}</span></div>
                <p className="compare-scroll-hint">Swipe sideways to see every column.</p>
                <ComparisonTable comparison={comparison} onOpenFacility={onOpenFacility} />
                {comparison.notes.length > 0 && (
                    <details className="compare-notes">
                        <summary>How to read this comparison</summary>
                        <ul>
                            <li>Geographic priority reflects the distance to the nearest identified consumer within {comparison.consumerRadiusKm} km. A higher score indicates a closer match.</li>
                            <li>Verified consumers have a documented location. Heat demand, parcel availability and pipeline routes need separate checks.</li>
                            <li>Satellite observations describe surface temperature. Assessing recoverable heat requires facility measurements.</li>
                        </ul>
                    </details>
                )}

                <section className="audit" aria-labelledby="audit-heading">
                    <h2 className="section-title" id="audit-heading">Sources &amp; data gaps</h2>
                    {shared.length > 0 && (
                        <div className="audit-shared" role="note" aria-label="Gaps for all facilities">
                            <h3>Applies to all facilities</h3>
                            <ul>{shared.map((gap) => <li key={gap}>{sharedGapNote(screeningNote(gap))}</li>)}</ul>
                        </div>
                    )}
                    <div className="audit-grid">
                        {comparison.facilities.map((facility) => <AuditCard key={facility.id} facility={facility} shared={shared} />)}
                    </div>
                </section>
            </>}
        </div>
    )
}

export default CompareAudit
