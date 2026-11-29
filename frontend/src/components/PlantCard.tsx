import type { Ref } from 'react'
import type { Facility } from '../consumerMatching'

type Props = {
    facility: Facility
    onDetails: () => void
    onReport: () => void
    onClear: () => void
    detailsRef?: Ref<HTMLButtonElement>
}

function priority(score: number | null): string {
    return score === null ? 'Unavailable' : `${score.toLocaleString('en', { maximumFractionDigits: 1 })} / 100`
}

function satellite(facility: Facility): string {
    const { validObservations, dataConfidence } = facility.profile.satellite
    if (validObservations === 0) return 'No published observations'
    const observations = `${validObservations.toLocaleString('en')} observations`
    return dataConfidence ? `${observations} · ${dataConfidence} confidence` : observations
}

function reported(facility: Facility): string {
    const { electricityMwhYear, heatMwhYear } = facility.profile.reported
    const mwh = (value: number) => `${value.toLocaleString('en', { maximumFractionDigits: 0 })} MWh/year`
    if (electricityMwhYear !== null) return `${mwh(electricityMwhYear)} electricity`
    if (heatMwhYear !== null) return `${mwh(heatMwhYear)} heat`
    return 'No reported figures'
}

// RH-51: a short summary of the selected plant at the top of the results; the full profile is one click away.
function PlantCard({ facility, onDetails, onReport, onClear, detailsRef }: Props) {
    return (
        <section className="plant-card" aria-label={`Facility profile for ${facility.name}`}>
            <h4>{facility.name}</h4>
            <p className="plant-card-sector">{facility.sector ?? 'Sector unavailable'}</p>
            <dl className="plant-card-facts">
                <div><dt>Geographic priority</dt><dd>{priority(facility.matching.opportunityScore)}</dd></div>
                <div><dt>Satellite evidence</dt><dd>{satellite(facility)}</dd></div>
                <div><dt>Reported energy</dt><dd>{reported(facility)}</dd></div>
            </dl>
            <p className="plant-card-caveat">Surface temperature is not recoverable heat. Values are preliminary.</p>
            <div className="plant-card-actions">
                <button ref={detailsRef} type="button" className="plant-card-action" onClick={onDetails}>Details</button>
                <button type="button" className="plant-card-action secondary" onClick={onReport}>Report</button>
                <button type="button" className="plant-card-clear" aria-label="Clear selected facility" onClick={onClear}>
                    Clear
                </button>
            </div>
        </section>
    )
}

export default PlantCard
