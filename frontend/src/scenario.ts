// RH-44: live energy scenario estimates. The calculation itself stays in the backend
// (POST /scenarios, RH-16); this module only validates user input, calls the API and formats.

export type ScenarioField = 'thermal_power_mw' | 'hours_per_year' | 'delivered_fraction' | 'price_eur_per_mwh'

export type ScenarioInputs = Record<ScenarioField, string>

export type ScenarioRequest = {
    thermal_power_mw: number
    hours_per_year: number
    delivered_fraction: number
    price_eur_per_mwh?: number
}

export type ScenarioResult = ScenarioRequest & {
    price_eur_per_mwh: number | null
    estimated_delivered_mwh_year: number
    indicative_gross_energy_value_eur_year: number | null
    assumptions_only: true
}

type FieldSpec = { name: ScenarioField, label: string, unit: string, max?: number, required: boolean }

// Same limits as backend/app/models/scenario.py (ScenarioRequest).
export const SCENARIO_FIELDS: FieldSpec[] = [
    { name: 'thermal_power_mw', label: 'Assumed thermal power (MW)', unit: 'MW', required: true },
    { name: 'hours_per_year', label: 'Operating hours per year', unit: 'h/year', max: 8760, required: true },
    { name: 'delivered_fraction', label: 'Delivered fraction (0–1)', unit: '', max: 1, required: true },
    { name: 'price_eur_per_mwh', label: 'Energy price (EUR/MWh, optional)', unit: 'EUR/MWh', required: false },
]

export const EMPTY_INPUTS: ScenarioInputs = {
    thermal_power_mw: '', hours_per_year: '', delivered_fraction: '', price_eur_per_mwh: '',
}

// Wait this long after the last keystroke before asking the backend (avoids one request per key).
export const SCENARIO_DEBOUNCE_MS = 400

export type ParsedScenario =
    | { status: 'incomplete' }
    | { status: 'invalid', errors: Partial<Record<ScenarioField, string>> }
    | { status: 'valid', request: ScenarioRequest }

export function parseScenario(inputs: ScenarioInputs): ParsedScenario {
    const errors: Partial<Record<ScenarioField, string>> = {}
    const request: Partial<ScenarioRequest> = {}
    let missing = false

    for (const { name, max, required } of SCENARIO_FIELDS) {
        const raw = inputs[name].trim()
        if (raw === '') {
            if (required) missing = true
            continue
        }
        const value = Number(raw)
        if (!Number.isFinite(value)) {
            errors[name] = 'Enter a number.'
        } else if (value < 0) {
            errors[name] = 'Must be 0 or more.'
        } else if (max !== undefined && value > max) {
            errors[name] = `Must be at most ${max.toLocaleString('en')}.`
        } else {
            request[name] = value
        }
    }

    if (Object.keys(errors).length > 0) return { status: 'invalid', errors }
    if (missing) return { status: 'incomplete' }
    return { status: 'valid', request: request as ScenarioRequest }
}

export class ScenarioApiError extends Error {}

export async function fetchScenario(apiUrl: string, request: ScenarioRequest, signal?: AbortSignal): Promise<ScenarioResult> {
    let response: Response
    try {
        response = await fetch(`${apiUrl}/scenarios`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(request),
            signal,
        })
    } catch (cause) {
        if (signal?.aborted) throw cause
        throw new ScenarioApiError('Could not reach the HeatHarvest API. The estimate is unavailable.')
    }
    if (response.status === 422) {
        throw new ScenarioApiError('These assumptions are outside the range the calculation supports.')
    }
    if (!response.ok) throw new ScenarioApiError('Could not calculate the scenario estimate.')
    return await response.json() as ScenarioResult
}

// Same rounding idea as the PDF report (8 significant digits, thousands separators).
export function formatScenarioNumber(value: number | null, unit: string): string {
    if (value === null || !Number.isFinite(value)) return 'Unavailable'
    const number = value === 0 ? '0' : value.toLocaleString('en', { maximumSignificantDigits: 8 })
    return unit ? `${number} ${unit}` : number
}

export function scenarioKey(request: ScenarioRequest): string {
    return SCENARIO_FIELDS.map(({ name }) => String(request[name] ?? '')).join('|')
}
