import { useEffect, useState } from 'react'
import {
    EvidenceApiError,
    fetchFacilityEvidence,
    formatEvidenceValue,
    formatIndicator,
    formatPeriod,
    formatSourceStatus,
    formatValueClass,
    formatSourceName,
} from '../evidence'
import type { EvidenceCohort, FacilityEvidence, SourceEvidence, ValueClass } from '../evidence'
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

function cohortLabel(time: string | null): string {
    switch (time) {
        case 'day': return 'Daytime'
        case 'night': return 'Nighttime'
        case 'twilight': return 'Twilight'
        default: return 'Unknown time of day'
    }
}

function Cohort({ cohort, sourceId }: { cohort: EvidenceCohort, sourceId: string }) {
    const { metadata, values } = cohort
    const time = metadata.timeClass ?? 'Unknown'
    const label = cohortLabel(metadata.timeClass)
    return (
        <section className="evidence-cohort" aria-label={`${formatSourceName(sourceId)} · ${label}`}>
            {sourceId === 'ecostress' && <h5>{label}</h5>}
            {(metadata.sourceName || metadata.product) && (
                <p className="evidence-product">{[metadata.sourceName, metadata.product].filter(Boolean).join(' · ')}</p>
            )}
            <dl className="evidence-values">
                {values.map((item) => (
                    <div key={item.id} data-evidence-id={item.id}>
                        <dt>{formatIndicator(item)}</dt>
                        <dd>
                            <strong>{formatEvidenceValue(item)}</strong>
                            {item.value !== null && <ValueClassTag valueClass={item.valueClass} />}
                        </dd>
                        {item.reason && <dd className="evidence-description">{item.reason}</dd>}
                        {item.definition && <dd className="evidence-description">{item.definition}</dd>}
                    </div>
                ))}
            </dl>
            <dl className="evidence-meta">
                <div><dt>Observation period</dt><dd>{formatPeriod(metadata)}</dd></div>
                <div><dt>Usable observations</dt><dd>{metadata.observationCount?.toLocaleString('en') ?? 'Not stated'}</dd></div>
                {sourceId !== 'ecostress' && <div><dt>Time of day</dt><dd>{time}</dd></div>}
                <div><dt>Data confidence</dt><dd>{metadata.confidence ?? 'Not stated'}</dd></div>
                {metadata.validation && <div><dt>Scientific validation</dt><dd>{metadata.validation.replaceAll('_', ' ')}</dd></div>}
                {metadata.nominalResolutionM !== null && (
                    <div><dt>Nominal thermal resolution</dt><dd>about {metadata.nominalResolutionM.toLocaleString('en')} m</dd></div>
                )}
                {metadata.gridSpacingM !== null && (
                    <div><dt>Product grid spacing</dt><dd>{metadata.gridSpacingM.toLocaleString('en')} m</dd></div>
                )}
                {metadata.support && <div><dt>Spatial support</dt><dd>{metadata.support.replaceAll('_', ' ')}</dd></div>}
                {metadata.reference && <div><dt>Reference area</dt><dd>{metadata.reference}</dd></div>}
            </dl>
            {metadata.limitations.length > 0 && (
                <details>
                    <summary>Quality limitations ({metadata.limitations.length})</summary>
                    <ul>{metadata.limitations.map((note, i) => <li key={i}>{note}</li>)}</ul>
                </details>
            )}
            {(metadata.url || metadata.attribution) && (
                <footer>
                    {metadata.url && <a href={metadata.url} target="_blank" rel="noopener noreferrer">About this source</a>}
                    {metadata.attribution && <small>{metadata.attribution}</small>}
                </footer>
            )}
        </section>
    )
}

export function SourceCard({ source }: { source: SourceEvidence }) {
    const name = formatSourceName(source.id)
    const hasValues = source.cohorts.some((cohort) => cohort.values.some((item) => item.value !== null))
    const empty = !source.invalid && source.availability === 'complete' && source.cohorts.length === 0
    return (
        <article className="evidence-card" aria-label={`${name} evidence`}>
            <header>
                <h4>{name}</h4>
                <StatusTag
                    available={!source.invalid && source.availability === 'complete'}
                    label={source.invalid ? 'Publication data error' : empty ? 'Complete · zero results' : formatSourceStatus(source.availability)}
                />
            </header>
            {source.reason && <p className="evidence-missing">{source.reason}</p>}
            {source.invalid && <p className="evidence-missing">The evidence response contains invalid publication data.</p>}
            {empty && <p>No results were reported within the evaluated scope.</p>}
            {source.coverage && (empty || source.availability === 'incomplete') && <p>Coverage: {source.coverage}</p>}
            {!source.invalid && source.availability === 'incomplete' && !hasValues && (
                <p className="evidence-missing">No usable values were published.</p>
            )}
            {source.cohorts.map((cohort) => <Cohort key={cohort.values[0].id} cohort={cohort} sourceId={source.id} />)}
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
            .then((evidence) => {
                if (!controller.signal.aborted) setSearch({ facilityId, state: { kind: 'result', evidence } })
            })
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
