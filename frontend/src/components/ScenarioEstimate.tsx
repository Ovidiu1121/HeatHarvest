import { formatScenarioNumber } from '../scenario'
import type { ScenarioResult } from '../scenario'
import { assistantAttributes } from '../assistant/selection'

export type ScenarioEstimateState =
    | { kind: 'incomplete' }
    | { kind: 'invalid' }
    | { kind: 'loading', previous: ScenarioResult | null }
    | { kind: 'error', message: string }
    | { kind: 'result', result: ScenarioResult }

const exact = (value: number) => value.toLocaleString('en', { maximumSignificantDigits: 15 })

function ScenarioEstimate({ state }: { state: ScenarioEstimateState }) {
    const result = state.kind === 'result' ? state.result : state.kind === 'loading' ? state.previous : null

    return (
        <section className="scenario-estimate" aria-label="Live scenario estimate" aria-busy={state.kind === 'loading'}
            {...assistantAttributes({ metric: 'estimated_delivered_mwh_year', unit: 'MWh/year', component: 'scenario' })}>
            <h4>Live scenario estimate</h4>
            {state.kind === 'incomplete' && (
                <p className="scenario-hint">Enter thermal power, operating hours and delivered fraction to see the estimate.</p>
            )}
            {state.kind === 'invalid' && (
                <p className="scenario-hint">Correct the highlighted assumptions to update the estimate.</p>
            )}
            {state.kind === 'error' && <p role="alert">{state.message}</p>}
            {state.kind === 'loading' && <p className="scenario-hint" aria-live="polite">Calculating…</p>}
            {result && (
                <>
                    <dl className="scenario-results">
                        <div>
                            <dt>Estimated delivered energy</dt>
                            <dd>{formatScenarioNumber(result.estimated_delivered_mwh_year, 'MWh/year')}</dd>
                        </div>
                        <div>
                            <dt>Indicative gross energy value</dt>
                            <dd>{result.price_eur_per_mwh === null
                                ? 'Add an energy price to estimate'
                                : formatScenarioNumber(result.indicative_gross_energy_value_eur_year, 'EUR/year')}</dd>
                        </div>
                    </dl>
                    <details className="scenario-assumptions">
                        <summary>Assumptions used</summary>
                        <ul>
                            <li>Assumed thermal power: {exact(result.thermal_power_mw)} MW</li>
                            <li>Operating hours: {exact(result.hours_per_year)} h/year</li>
                            <li>Delivered fraction: {exact(result.delivered_fraction)}</li>
                            {result.price_eur_per_mwh !== null && (
                                <li>User-supplied energy price: {exact(result.price_eur_per_mwh)} EUR/MWh</li>
                            )}
                            <li>Delivered energy = thermal power × operating hours × delivered fraction.</li>
                        </ul>
                    </details>
                </>
            )}
            <p className="scenario-disclaimer">
                Hypothetical estimate based only on your assumptions. It is not a measurement of recoverable heat,
                and the value is not confirmed revenue, profitability or net savings: investment and operating costs
                are excluded.
            </p>
        </section>
    )
}

export default ScenarioEstimate
