import Icon from './Icon'
import type { Ref } from 'react'
import type { Facility } from '../consumerMatching'

type Props = {
    facility: Facility
    onDetails: () => void
    onClear: () => void
    detailsRef?: Ref<HTMLButtonElement>
}

function PlantCard({ facility, onDetails, onClear, detailsRef }: Props) {
    return (
        <section className="plant-card" aria-label={`Facility profile for ${facility.name}`}>
            <span className="selected-label"><Icon name="factory" />Selected facility</span>
            <button type="button" className="plant-card-clear" aria-label="Clear selected facility" onClick={onClear}><Icon name="close" /></button>
            <h3>{facility.name}</h3>
            <button ref={detailsRef} type="button" className="plant-card-action" onClick={onDetails}>Details</button>
        </section>
    )
}

export default PlantCard
