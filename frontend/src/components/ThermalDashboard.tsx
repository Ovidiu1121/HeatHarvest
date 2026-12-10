
import { useEffect, useState } from 'react'
import './ThermalDashboard.css'
import ThermalAnomalyChart from './ThermalAnomalyChart'
import EvidenceBySource from './EvidenceBySource'
import Icon from './Icon'
import { screeningNote } from '../screeningCopy'
import Collapsible from './Collapsible'
import type { ReportedEnergy } from './EvidenceBySource'
import { API_URL } from '../apiUrl'
import AskAboutButton from '../assistant/AskAboutButton'
import { useAssistantContext } from '../assistant/useAssistantContext'
import { metricAttachment, metricAttributes } from '../assistant/selection'
import QuickReportButton from './QuickReportButton'

type Facility = {
    facility_id: string
    name: string
    satellite_analysis: {
        valid_observations: number
    }
    public_industrial_data?: {
        reported_electricity_mwh_per_year: number | null
        reported_heat_mwh_per_year: number | null
        report_year: number | null
        source_url: string | null
    }
}

function nonnegative(value: unknown): number | null {
    return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null
}

// RH-34: reported figures from the facility record, kept apart from satellite evidence.
function reportedEnergy(facility: Facility | undefined): ReportedEnergy | null {
    const data = facility?.public_industrial_data
    if (!data) return null
    const year = nonnegative(data.report_year)
    const url = typeof data.source_url === 'string' && /^https?:\/\//i.test(data.source_url) ? data.source_url : null
    return {
        electricityMwhYear: nonnegative(data.reported_electricity_mwh_per_year),
        heatMwhYear: nonnegative(data.reported_heat_mwh_per_year),
        reportYear: year !== null && Number.isInteger(year) ? year : null,
        sourceUrl: url,
    }
}

type ThermalAnalysis = {
    sensor: string | null
    start_date: string | null
    end_date: string | null
    valid_observations: number
    mean_anomaly_c: number | null
    anomaly_frequency: number | null
    data_confidence: string
    quality_notes: string[]
}


type Props = {
    // Facility chosen elsewhere (e.g. "See Thermal Evidence" in Explore); empty means pick the first with data.
    facilityId?: string
    onSelectFacility?: (facilityId: string) => void
}

function ThermalDashboard({ facilityId = '', onSelectFacility }: Props) {
    const [facilities, setFacilities] = useState<Facility[] | null>(null)
    const [selectedId, setSelectedId] = useState(facilityId)
    const [analysis, setAnalysis] = useState<ThermalAnalysis | null>(null)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const selectedName = facilities?.find((facility) => facility.facility_id === selectedId)?.name
    useAssistantContext('analysis', { facility_id: selectedId || null, labels: { facility: selectedName } }, { scope: 'analysis' })

    useEffect(() => {
        const controller = new AbortController()

        async function loadFacilities() {
            try {
                const response = await fetch(`${API_URL}/facilities`, {
                    signal: controller.signal,
                })

                if (!response.ok) {
                    throw new Error('Could not load facilities')
                }

                const data: { facilities: Facility[] } = await response.json()

                if (controller.signal.aborted) return

                setFacilities(data.facilities)

                const firstAvailable = data.facilities.find(
                    (facility) => facility.satellite_analysis.valid_observations > 0
                )

                setSelectedId((current) =>
                    data.facilities.some((facility) => facility.facility_id === current)
                        ? current
                        : firstAvailable?.facility_id ?? data.facilities[0]?.facility_id ?? ''
                )
            } catch {
                if (!controller.signal.aborted) {
                    setError('Could not load facilities from the API.')
                }
            }
        }

        void loadFacilities()
        return () => controller.abort()
    }, [])

    useEffect(() => {
        if (!selectedId) return

        const controller = new AbortController()

        async function loadThermalAnalysis() {
            // The previous facility's analysis stays on screen, dimmed, until the new one arrives.
            setLoading(true)
            setError(null)

            try {
                const response = await fetch(
                    `${API_URL}/facilities/${selectedId}/thermal`,
                    { signal: controller.signal }
                )

                if (!response.ok) {
                    throw new Error('Could not load thermal analysis')
                }

                const data: ThermalAnalysis = await response.json()

                if (!controller.signal.aborted) {
                    setAnalysis(data)
                }
            } catch {
                if (!controller.signal.aborted) {
                    setAnalysis(null)
                    setError('Could not load thermal analysis.')
                }
            } finally {
                if (!controller.signal.aborted) {
                    setLoading(false)
                }
            }
        }

        void loadThermalAnalysis()
        return () => controller.abort()
    }, [selectedId])

    const hasPublishedData =
        analysis !== null &&
        analysis.valid_observations > 0 &&
        analysis.mean_anomaly_c !== null

    return (
        <section className="thermal-dashboard">
            <header className="analysis-header">
                <div><h1 className="page-heading">Opportunity Analysis</h1>
                    <p className="page-intro">Review the satellite evidence for an industrial facility.</p></div>

                <div className="analysis-actions">
                    <div className="thermal-selector">
                        <label htmlFor="facility-select">Industrial facility</label>

                        <select
                            id="facility-select"
                            value={selectedId}
                            onChange={(event) => {
                                setSelectedId(event.target.value)
                                onSelectFacility?.(event.target.value)
                            }}
                        >
                            {facilities?.map((facility) => (
                                <option
                                    key={facility.facility_id}
                                    value={facility.facility_id}
                                >
                                    {facility.name}
                                </option>
                            ))}
                        </select>
                    </div>
                    {selectedId && (
                        <QuickReportButton key={selectedId} facilityId={selectedId} apiUrl={API_URL} />
                    )}
                </div>
            </header>
            {facilities === null && !error && <p role="status">Loading facilities…</p>}
            {facilities?.length === 0 && <p role="status">No pilot facilities are available.</p>}
            {loading && <p role="status" className={analysis ? 'visually-hidden' : undefined}>Loading thermal analysis...</p>}

            {error && <p role="alert">{error}</p>}

            {!error && analysis && !hasPublishedData && (
                <div className="thermal-empty" aria-busy={loading}>
                    No published Landsat thermal analysis is available for this facility.
                </div>
            )}

            {!error && analysis && hasPublishedData && (
                <>
                    <div className="thermal-cards" aria-busy={loading}>
                        <article className="thermal-card assistant-ask-host" {...metricAttributes('mean_p99_lst_contrast', selectedId, '°C')}>
                            <span><Icon name="heat" />Mean temperature contrast</span>
                            <strong>
                                {analysis.mean_anomaly_c! > 0 ? '+' : ''}
                                {analysis.mean_anomaly_c!.toFixed(2)}°C
                            </strong>
                            <small>High-end surface temperatures</small>
                            <AskAboutButton label="Mean temperature contrast" attachment={metricAttachment('mean_p99_lst_contrast', selectedId,
                                `Mean temperature contrast: ${analysis.mean_anomaly_c! > 0 ? '+' : ''}${analysis.mean_anomaly_c!.toFixed(2)}°C`, '°C')} />
                        </article>

                        <article className="thermal-card assistant-ask-host" {...metricAttributes('valid_observations', selectedId)}>
                            <span><Icon name="satellite" />Valid observations</span>
                            <strong>{analysis.valid_observations}</strong>
                            <small>{analysis.sensor}</small>
                            <AskAboutButton label="Valid observations" attachment={metricAttachment('valid_observations', selectedId,
                                `Valid observations: ${analysis.valid_observations} (${analysis.sensor})`)} />
                        </article>

                        <article className="thermal-card assistant-ask-host" {...metricAttributes('p99_lst_contrast_frequency', selectedId, '%')}>
                            <span><Icon name="chart" />Anomaly frequency</span>
                            <strong>
                                {analysis.anomaly_frequency === null
                                    ? 'N/A'
                                    : `${(analysis.anomaly_frequency * 100).toFixed(1)}%`}
                            </strong>
                            <small>Share above the anomaly threshold</small>
                            <AskAboutButton label="Anomaly frequency" attachment={metricAttachment('p99_lst_contrast_frequency', selectedId,
                                `Anomaly frequency: ${analysis.anomaly_frequency === null ? 'N/A' : `${(analysis.anomaly_frequency * 100).toFixed(1)}%`}`, '%')} />
                        </article>

                        <article className="thermal-card assistant-ask-host" {...metricAttributes('data_confidence', selectedId)}>
                            <span><Icon name="shield" />Data confidence</span>
                            <strong>{analysis.data_confidence}</strong>
                            <small>Landsat evidence quality</small>
                            <AskAboutButton label="Data confidence" attachment={metricAttachment('data_confidence', selectedId,
                                `Data confidence: ${analysis.data_confidence}`)} />
                        </article>
                    </div>

                    <div className="analysis-plot" aria-busy={loading}>
                        <ThermalAnomalyChart facilityId={selectedId} />
                        <div className="thermal-details">
                            <p><Icon name="clock" /> Analysis period <strong>{analysis.start_date ?? 'Unknown'} — {analysis.end_date ?? 'Unknown'}</strong></p>
                            <Collapsible title="Technical details">
                                <p>High-end temperatures use the 99th percentile of each surface in the same satellite image. Seasonal conditions can affect the contrast.</p>
                                <ul>{analysis.quality_notes.map((note, index) => <li key={index}>{screeningNote(note)}</li>)}</ul>
                            </Collapsible>
                        </div>
                    </div>
                </>
            )}

            <p className="thermal-disclaimer">Satellite observations describe surface temperatures. Recoverable heat requires an on-site assessment.</p>
            {selectedId && facilities && facilities.length > 0 && (
                <EvidenceBySource
                    apiUrl={API_URL}
                    facilityId={selectedId}
                    reported={reportedEnergy(facilities.find((facility) => facility.facility_id === selectedId))}
                />
            )}


        </section>
    )
}

export default ThermalDashboard
