import { useEffect, useState } from 'react'
import {
    ComparisonApiError,
    fetchComparison,
    formatCategories,
    formatEnergy,
    formatKm,
    formatPriority,
    formatSites,
    formatThermal,
    sharedGaps,
} from '../comparison'
import type { Comparison, FacilityComparison } from '../comparison'
import { formatSourceName, formatSourceStatus } from '../evidence'
import './CompareAudit.css'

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
            {inventoryStatus === 'incomplete' && <small>Identified in partial inventory</small>}
            <strong>{consumers.total ?? 'Total not available'}</strong>
            {' '}({consumers.verified === null ? 'verified count not available' : `${consumers.verified} verified`})
            <small>{formatCategories(consumers.byCategory)}</small>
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
                        <tr key={facility.id} onClick={() => onOpenFacility(facility)}>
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
                                <a href={`#audit-${facility.id}`} onClick={(event) => event.stopPropagation()}>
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
        <article className="audit-card" id={`audit-${facility.id}`} aria-label={`Sources and data gaps for ${facility.name}`}>
            <h4>{facility.name}</h4>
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
                        {facility.sites.availability === 'available' ? 'RH-39 land screening'
                            : facility.sites.availability === 'partial' ? 'RH-39 land screening (partial)'
                                : facility.sites.reason ?? 'Not available'}
                    </dd>
                </div>
            </dl>
            {gaps.length > 0 ? (
                <>
                    <h5>{shared.length > 0 ? 'Also missing for this facility' : 'Missing or limited data'}</h5>
                    <ul>{gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul>
                </>
            ) : <p>{shared.length > 0 ? 'No further gaps for this facility.' : 'No missing values for the indicators above.'}</p>}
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

    if (state.kind === 'loading') return <p role="status">Loading the facility comparison...</p>
    if (state.kind === 'error') return <p role="alert">{state.message}</p>

    const { comparison } = state
    if (comparison.facilities.length === 0) return <p>No facilities are available to compare.</p>
    const shared = sharedGaps(comparison.facilities)

    return (
        <div className="compare-audit">
            <p>
                The {comparison.facilities.length} pilot facilities side by side, using the same data as the map.
                Select a facility to open it on the map.
            </p>
            <ComparisonTable comparison={comparison} onOpenFacility={onOpenFacility} />
            {comparison.notes.length > 0 && (
                <details className="compare-notes">
                    <summary>How to read this comparison</summary>
                    <ul>{comparison.notes.map((note) => <li key={note}>{note}</li>)}</ul>
                </details>
            )}

            <section className="audit" aria-labelledby="audit-heading">
                <h3 id="audit-heading">Sources &amp; data gaps</h3>
                {shared.length > 0 && (
                    <div className="audit-shared" role="note" aria-label="Gaps for all facilities">
                        <h4>Applies to all facilities</h4>
                        <ul>{shared.map((gap) => <li key={gap}>{gap}</li>)}</ul>
                    </div>
                )}
                <div className="audit-grid">
                    {comparison.facilities.map((facility) => <AuditCard key={facility.id} facility={facility} shared={shared} />)}
                </div>
            </section>
        </div>
    )
}

export default CompareAudit
