import { useEffect, useRef, useState } from 'react'
import Icon from './Icon'
import { downloadOpportunityReport } from '../reportDownload'
import './ReportDownload.css'

type Props = {
    facilityId: string
    apiUrl: string
    // Shown under the button, e.g. where to add a scenario.
    hint?: string
}

// One click to the PDF without a scenario, so the report is easy to find.
function QuickReportButton({ facilityId, apiUrl, hint }: Props) {
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const active = useRef<AbortController | null>(null)

    // Callers key this component by facility, so a different facility starts clean.
    useEffect(() => () => active.current?.abort(), [])

    async function download() {
        if (active.current) return
        const controller = new AbortController()
        active.current = controller
        setLoading(true)
        setError(null)
        try {
            await downloadOpportunityReport(apiUrl, facilityId, {}, controller.signal)
        } catch (cause) {
            if (!controller.signal.aborted) {
                setError(cause instanceof Error ? cause.message : 'Could not download the opportunity report.')
            }
        } finally {
            if (active.current === controller) active.current = null
            if (!controller.signal.aborted) setLoading(false)
        }
    }

    return (
        <div className="quick-report">
            <button type="button" className="quick-report-button" onClick={download} disabled={loading} aria-busy={loading}>
                <Icon name="download" />
                {loading ? 'Generating PDF…' : 'Download PDF report'}
            </button>
            {hint && !error && <small className="quick-report-hint">{hint}</small>}
            {error && <p role="alert" className="quick-report-error">{error}</p>}
        </div>
    )
}

export default QuickReportButton
