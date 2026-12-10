import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './ReportDownload.css'
import ScenarioEstimate from './ScenarioEstimate'
import type { ScenarioEstimateState } from './ScenarioEstimate'
import {
    EMPTY_INPUTS, SCENARIO_DEBOUNCE_MS, SCENARIO_FIELDS, ScenarioApiError, fetchScenario, parseScenario, scenarioKey,
} from '../scenario'
import type { ScenarioField, ScenarioInputs, ScenarioResult } from '../scenario'
import { useAssistantContext } from '../assistant/useAssistantContext'

type Fetched = { key: string, result: ScenarioResult | null, error: string | null }

function ReportDownload({ facilityId, apiUrl }: { facilityId: string, apiUrl: string }) {
    const [includeScenario, setIncludeScenario] = useState(false)
    const [inputs, setInputs] = useState<ScenarioInputs>(EMPTY_INPUTS)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const [fetched, setFetched] = useState<Fetched | null>(null)
    const [lastResult, setLastResult] = useState<ScenarioResult | null>(null)
    const activeRequest = useRef<AbortController | null>(null)

    const parsed = useMemo(() => parseScenario(inputs), [inputs])
    const validKey = parsed.status === 'valid' ? scenarioKey(parsed.request) : null
    // The assistant gets the inputs only; the backend recomputes the estimate itself.
    useAssistantContext('scenario', includeScenario && parsed.status === 'valid'
        ? { scenario_inputs: { ...parsed.request, price_eur_per_mwh: parsed.request.price_eur_per_mwh ?? null } }
        : null, { scope: 'explore' })

    useEffect(() => () => activeRequest.current?.abort(), [])

    // RH-44: ask the backend for the estimate shortly after the user stops typing.
    useEffect(() => {
        if (!includeScenario || parsed.status !== 'valid' || validKey === null) return
        if (fetched?.key === validKey) return
        const request = parsed.request
        const controller = new AbortController()
        const timer = window.setTimeout(async () => {
            try {
                const result = await fetchScenario(apiUrl, request, controller.signal)
                if (controller.signal.aborted) return
                setFetched({ key: validKey, result, error: null })
                setLastResult(result)
            } catch (cause) {
                if (controller.signal.aborted) return
                const message = cause instanceof ScenarioApiError ? cause.message : 'Could not calculate the scenario estimate.'
                setFetched({ key: validKey, result: null, error: message })
            }
        }, SCENARIO_DEBOUNCE_MS)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [apiUrl, includeScenario, parsed, validKey, fetched?.key])

    let estimate: ScenarioEstimateState
    if (parsed.status === 'incomplete') estimate = { kind: 'incomplete' }
    else if (parsed.status === 'invalid') estimate = { kind: 'invalid' }
    else if (fetched?.key === validKey && fetched.result) estimate = { kind: 'result', result: fetched.result }
    else if (fetched?.key === validKey && fetched.error) estimate = { kind: 'error', message: fetched.error }
    else estimate = { kind: 'loading', previous: lastResult }

    function update(name: ScenarioField, value: string) {
        setInputs((current) => ({ ...current, [name]: value }))
    }

    async function download(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (activeRequest.current) return

        const scenario = Object.fromEntries(SCENARIO_FIELDS.flatMap(({ name }) => {
            const value = inputs[name].trim()
            return value !== '' ? [[name, Number(value)]] : []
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

    const fieldErrors = parsed.status === 'invalid' ? parsed.errors : {}

    return (
        <form className="report-download" onSubmit={download}>
            <fieldset disabled={loading}>
                <legend>Opportunity report</legend>
                <label className="report-scenario-toggle">
                    <input type="checkbox" checked={includeScenario} onChange={(event) => setIncludeScenario(event.target.checked)} />
                    Include a scenario with my assumptions
                </label>
                {includeScenario && SCENARIO_FIELDS.map(({ name, label, max, required }) => (
                    <label className="report-assumption" key={name}>
                        {label}
                        <input
                            name={name}
                            type="number"
                            min={0}
                            max={max}
                            step="any"
                            required={required}
                            value={inputs[name]}
                            onChange={(event) => update(name, event.target.value)}
                            aria-invalid={fieldErrors[name] ? true : undefined}
                        />
                        {fieldErrors[name] && <span className="report-field-error">{fieldErrors[name]}</span>}
                    </label>
                ))}
                {includeScenario && <ScenarioEstimate state={estimate} />}
                <button type="submit">Download report (PDF)</button>
            </fieldset>
            {loading && <p role="status">Generating report…</p>}
            {error && <p role="alert">{error}</p>}
        </form>
    )
}

export default ReportDownload
