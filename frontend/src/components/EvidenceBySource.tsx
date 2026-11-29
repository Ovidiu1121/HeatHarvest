import { useEffect, useState } from 'react'
import {
    EvidenceApiError,
    fetchFacilityEvidence,
    formatEvidenceValue,
    formatIndicator,
    formatPeriod,
    formatSourceStatus,
    formatValueClass,
    sourceLimitations,
} from '../evidence'
import type { FacilityEvidence, SourceEvidence, ValueClass } from '../evidence'
import './EvidenceBySource.css'

// Reported figures come from the facility record (GET /facilities), not from a satellite.
export type ReportedEnergy = {
    electricityMwhYear: number | null
    heatMwhYear: number | null
    reportYear: number | null
    sourceUrl: string | null
}

type Props = {
    apiUrl: string
    facilityId: string
    reported: ReportedEnergy | null
}

type State =
    | { kind: 'loading' }
    | { kind: 'error', message: string }
    | { kind: 'result', evidence: FacilityEvidence }

function ValueClassTag({ valueClass }: { valueClass: ValueClass | null }) {
    return <span className={`evidence-tag ${valueClass ?? 'unknown'}`}>{formatValueClass(valueClass)}</span>
}

function StatusTag({ available, label }: { available: boolean, label: string }) {
    return <span className={`evidence-status${available ? ' available' : ''}`}>{label}</span>
}

export function SourceCard({ source }: { source: SourceEvidence }) {
    const limitations = sourceLimitations(source)
    const first = source.values[0]
    const attributions = [...new Set(source.values.flatMap((item) => item.attribution ?? []))]
    const hasValues = source.values.length > 0

    return (
        <article className="evidence-card" aria-label={`${source.name} evidence`}>
            <header>
                <h4>{source.name}</h4>
                {/* A source without displayable values is never labelled as available. */}
                <StatusTag
                    available={hasValues}
                    label={formatSourceStatus(!hasValues && source.availability === 'complete' ? 'unavailable' : source.availability)}
                />
            </header>
            {source.product && <p className="evidence-product">{source.product}</p>}

            {hasValues ? (
                <>
                    <dl className="evidence-values">
                        {source.values.map((item) => (
                            <div key={item.id}>
                                <dt>{formatIndicator(item)}</dt>
                                <dd>
                                    <strong>{formatEvidenceValue(item)}</strong>
                                    <ValueClassTag valueClass={item.valueClass} />
                                </dd>
                            </div>
                        ))}
                    </dl>
                    <dl className="evidence-meta">
                        <div><dt>Observation period</dt><dd>{formatPeriod(first)}</dd></div>
                        {first.observationCount !== null && (
                            <div><dt>Usable observations</dt><dd>{first.observationCount.toLocaleString('en')}</dd></div>
                        )}
                        {first.timeClass && <div><dt>Time of day</dt><dd>{first.timeClass}</dd></div>}
                        <div><dt>Data confidence</dt><dd>{first.confidence ?? 'Not stated'}</dd></div>
                        {first.nominalResolutionM !== null && (
                            <div><dt>Thermal resolution</dt><dd>about {first.nominalResolutionM.toLocaleString('en')} m</dd></div>
                        )}
                    </dl>
                    {limitations.length > 0 && (
                        <details>
                            <summary>Quality limitations ({limitations.length})</summary>
                            <ul>{limitations.map((note) => <li key={note}>{note}</li>)}</ul>
                        </details>
                    )}
                </>
            ) : (
                <p className="evidence-missing">
                    {source.reason ?? 'No published values are available from this source for this facility.'}
                </p>
            )}

            {(source.url || attributions.length > 0) && (
                <footer>
                    {source.url && <a href={source.url} target="_blank" rel="noopener noreferrer">About this source</a>}
                    {attributions.map((attribution) => <small key={attribution}>{attribution}</small>)}
                </footer>
            )}
        </article>
    )
}

function formatMwh(value: number): string {
    return `${value.toLocaleString('en', { maximumFractionDigits: 0 })} MWh/year`
}

export function ReportedCard({ reported }: { reported: ReportedEnergy | null }) {
    const values = reported
        ? [
            { label: 'Electricity generation', value: reported.electricityMwhYear },
            { label: 'Heat', value: reported.heatMwhYear },
        ]
        : []
    const hasValues = values.some((item) => item.value !== null)

    return (
        <article className="evidence-card" aria-label="Reported industrial data">
            <header>
                <h4>Reported industrial data</h4>
                <StatusTag available={hasValues} label={hasValues ? 'Available' : 'Not reported'} />
            </header>
            <p className="evidence-product">Public figures published for the facility</p>
            {hasValues ? (
                <>
                    <dl className="evidence-values">
                        {values.map((item) => (
                            <div key={item.label}>
                                <dt>{item.label}</dt>
                                <dd>
                                    {item.value === null
                                        ? <span className="evidence-not-reported">Not reported</span>
                                        : <><strong>{formatMwh(item.value)}</strong><ValueClassTag valueClass="reported" /></>}
                                </dd>
                            </div>
                        ))}
                    </dl>
                    <dl className="evidence-meta">
                        <div><dt>Reporting year</dt><dd>{reported?.reportYear ?? 'Not stated'}</dd></div>
                    </dl>
                    <p className="evidence-note">Reported energy output is not the same as recoverable waste heat.</p>
                </>
            ) : (
                <p className="evidence-missing">No reported energy figures in the public data used by the pilot.</p>
            )}
            {reported?.sourceUrl && (
                <footer>
                    <a href={reported.sourceUrl} target="_blank" rel="noopener noreferrer">Public source</a>
                </footer>
            )}
        </article>
    )
}

// RH-34: every available source for the selected facility, side by side but never merged.
function EvidenceBySource({ apiUrl, facilityId, reported }: Props) {
    const [search, setSearch] = useState<{ facilityId: string, state: State } | null>(null)
    const state: State = search?.facilityId === facilityId ? search.state : { kind: 'loading' }

    useEffect(() => {
        if (!facilityId) return
        const controller = new AbortController()
        fetchFacilityEvidence(apiUrl, facilityId, controller.signal)
            .then((evidence) => setSearch({ facilityId, state: { kind: 'result', evidence } }))
            .catch((cause) => {
                if (controller.signal.aborted) return
                setSearch({
                    facilityId,
                    state: {
                        kind: 'error',
                        message: cause instanceof EvidenceApiError ? cause.message : 'Could not load the evidence for this facility.',
                    },
                })
            })
        return () => controller.abort()
    }, [apiUrl, facilityId])

    return (
        <section className="evidence-by-source" aria-labelledby="evidence-heading">
            <h3 id="evidence-heading">Evidence by source</h3>
            <p>
                Each source is shown separately. Different sensors measure at different times and resolutions,
                so their values are not averaged or compared directly.
            </p>
            <ul className="evidence-legend" aria-label="Value types">
                <li><ValueClassTag valueClass="satellite_derived" /> calculated from satellite images</li>
                <li><ValueClassTag valueClass="reported" /> published by the operator or a public source</li>
                <li><ValueClassTag valueClass="assumption_based" /> entered by you in an energy scenario, not shown here</li>
            </ul>

            {state.kind === 'loading' && <p role="status">Loading evidence by source...</p>}
            {state.kind === 'error' && <p role="alert">{state.message}</p>}
            {state.kind === 'result' && (
                <div className="evidence-grid">
                    {state.evidence.sources.map((source) => <SourceCard key={source.id} source={source} />)}
                    <ReportedCard reported={reported} />
                </div>
            )}
        </section>
    )
}

export default EvidenceBySource
