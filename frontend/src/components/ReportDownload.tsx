import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './ReportDownload.css'

const assumptions = [
    { name: 'thermal_power_mw', label: 'Assumed thermal power (MW)', required: true },
    { name: 'hours_per_year', label: 'Operating hours per year', max: 8760, required: true },
    { name: 'delivered_fraction', label: 'Delivered fraction (0–1)', max: 1, required: true },
    { name: 'price_eur_per_mwh', label: 'Energy price (EUR/MWh, optional)', required: false },
]

function ReportDownload({ facilityId, apiUrl }: { facilityId: string, apiUrl: string }) {
    const [includeScenario, setIncludeScenario] = useState(false)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const activeRequest = useRef<AbortController | null>(null)

    useEffect(() => () => activeRequest.current?.abort(), [])

    async function download(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (activeRequest.current) return

        const values = new FormData(event.currentTarget)
        const scenario = Object.fromEntries(assumptions.flatMap(({ name }) => {
            const value = values.get(name)
            return typeof value === 'string' && value !== '' ? [[name, Number(value)]] : []
        }))
        const controller = new AbortController()
        activeRequest.current = controller
        setLoading(true)
        setError(null)

        try {
            const response = await fetch(`${apiUrl}/facilities/${encodeURIComponent(facilityId)}/opportunity-report`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(includeScenario ? { scenario } : {}),
                signal: controller.signal,
            })
            if (response.status === 422) throw new Error('Check the scenario assumptions and try again.')
            if (response.status === 404) throw new Error('This facility is unavailable for report export.')
            if (!response.ok || !response.headers.get('Content-Type')?.startsWith('application/pdf')) {
                throw new Error('Could not generate the opportunity report.')
            }

            const pdf = await response.blob()
            if (controller.signal.aborted) return
            const disposition = response.headers.get('Content-Disposition') ?? ''
            const filename = /filename="([A-Za-z0-9_-]+\.pdf)"/i.exec(disposition)?.[1]
                ?? 'heatharvest-opportunity-report.pdf'
            const objectUrl = URL.createObjectURL(pdf)
            const link = document.createElement('a')
            link.href = objectUrl
            link.download = filename
            document.body.append(link)
            link.click()
            link.remove()
            window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
        } catch (cause) {
            if (!controller.signal.aborted) {
                setError(cause instanceof Error ? cause.message : 'Could not download the opportunity report.')
            }
        } finally {
            activeRequest.current = null
            if (!controller.signal.aborted) setLoading(false)
        }
    }

    return (
        <form className="report-download" onSubmit={download}>
            <fieldset disabled={loading}>
                <legend>Opportunity report</legend>
                <label className="report-scenario-toggle">
                    <input type="checkbox" checked={includeScenario} onChange={(event) => setIncludeScenario(event.target.checked)} />
                    Include a scenario with my assumptions
                </label>
                {includeScenario && assumptions.map(({ name, label, max, required }) => (
                    <label className="report-assumption" key={name}>
                        {label}
                        <input name={name} type="number" min={0} max={max} step="any" required={required} />
                    </label>
                ))}
                <button type="submit">Download report (PDF)</button>
            </fieldset>
            {loading && <p role="status">Generating report…</p>}
            {error && <p role="alert">{error}</p>}
        </form>
    )
}

export default ReportDownload
