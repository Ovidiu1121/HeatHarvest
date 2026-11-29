import type { ReactNode, Ref } from 'react'
import { formatConsumerCategory } from '../consumerMatching'
import type { Consumer } from '../consumerMatching'
import type { DevelopmentSite } from '../developmentSites'
import { matchesName, siteDistanceKm, siteRowLabel, siteSearchText } from '../exploreList'

type Props = {
    plant: ReactNode | null
    query: string
    onQuery: (query: string) => void
    findRef?: Ref<HTMLInputElement>
    // null means the layer is hidden.
    sites: DevelopmentSite[] | null
    consumers: Consumer[] | null
    facilityId: string
    selectedSiteId?: string
    selectedConsumerId?: string
    consumerHeader: string
    consumerNotes: string[]
    siteStatus?: ReactNode
    consumerStatus?: ReactNode
    onSelectSite: (id: string) => void
    onSelectConsumer: (consumer: Consumer) => void
    onHover: (id: string | null) => void
}

function km(distance: number | null): string | null {
    return distance === null ? null : `${distance.toLocaleString('en', { maximumFractionDigits: 1 })} km`
}

const NO_MATCHES = 'No matches for this name.'

// RH-51: the results view of the Explore panel: plant card, a find box and the visible layers as lists.
function ExploreHome(props: Props) {
    const { plant, query, onQuery, findRef, sites, consumers, facilityId, onHover } = props
    const shownSites = sites?.filter((site) => matchesName(siteSearchText(site), query)) ?? null
    const shownConsumers = consumers?.filter((consumer) => matchesName(consumer.name, query)) ?? null
    const hover = (id: string) => ({
        onMouseEnter: () => onHover(id),
        onMouseLeave: () => onHover(null),
        onFocus: () => onHover(id),
        onBlur: () => onHover(null),
    })

    return (
        <div className="explore-home">
            {plant}
            <input ref={findRef} type="search" className="find-box" aria-label="Find by name" placeholder="Find by name"
                value={query} onChange={(event) => onQuery(event.target.value)} />

            {sites && shownSites && (
                <section className="result-group">
                    <h4>Development sites ({sites.length})</h4>
                    {props.siteStatus}
                    {sites.length > 0 && shownSites.length === 0 && <p className="result-empty">{NO_MATCHES}</p>}
                    <ul className="result-list" aria-label="Development sites">
                        {shownSites.map((site) => {
                            const id = site.properties.candidate_id
                            const priority = site.properties.status === 'priority'
                            const distance = facilityId ? km(siteDistanceKm(site, facilityId)) : null
                            return (
                                <li key={id}>
                                    <button type="button" className="result-row" data-result-id={id} aria-pressed={id === props.selectedSiteId}
                                        onClick={() => props.onSelectSite(id)} {...hover(id)}>
                                        <span className="row-title">{siteRowLabel(site)}</span>
                                        <span className="row-meta">
                                            <span className={`row-badge ${priority ? 'priority' : 'review'}`}>{priority ? 'Priority' : 'Review'}</span>
                                            {distance && <span>{distance}</span>}
                                        </span>
                                    </button>
                                </li>
                            )
                        })}
                    </ul>
                </section>
            )}

            {consumers && shownConsumers && (
                <section className="result-group">
                    <h4>{props.consumerHeader}</h4>
                    {props.consumerStatus}
                    {props.consumerNotes.length > 0 && <p className="result-note">{props.consumerNotes.join(' ')}</p>}
                    {consumers.length > 0 && shownConsumers.length === 0 && <p className="result-empty">{NO_MATCHES}</p>}
                    <ul className="result-list" aria-label="Consumers">
                        {shownConsumers.map((consumer) => {
                            const distance = facilityId ? km(consumer.distanceKm) : null
                            return (
                                <li key={consumer.id}>
                                    <button type="button" className="result-row" data-result-id={consumer.id}
                                        aria-pressed={consumer.id === props.selectedConsumerId}
                                        onClick={() => props.onSelectConsumer(consumer)} {...hover(consumer.id)}>
                                        <span className="row-title">{consumer.name}</span>
                                        <span className="row-meta">
                                            {consumer.certainty === 'confirmed' && <span className="row-badge verified">Verified</span>}
                                            <span>{formatConsumerCategory(consumer.category)}</span>
                                            {distance && <span>{distance}</span>}
                                        </span>
                                    </button>
                                </li>
                            )
                        })}
                    </ul>
                </section>
            )}
        </div>
    )
}

export default ExploreHome
