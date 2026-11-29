// RH-51: helpers for the Explore side panel (results lists and which view it shows).
import { SEARCH_RADIUS_KM } from './consumerMatching.ts'
import type { Facility } from './consumerMatching'
import type { DevelopmentSite, SiteFilters } from './developmentSites'

export type PanelViewKind = 'home' | 'plant' | 'site' | 'consumer' | 'point'
export type PlantTab = 'overview' | 'evidence' | 'report'

// How deep each view sits; going deeper slides the panel in from the right, going back from the left.
export const VIEW_DEPTH: Record<PanelViewKind, number> = { home: 0, plant: 1, site: 2, consumer: 2, point: 2 }

// The most specific selection wins, matching the order the map uses today.
export function resolvePanelView(args: {
    point: boolean
    consumer: boolean
    site: boolean
    plantSelected: boolean
    plantDetailsOpen: boolean
}): PanelViewKind {
    if (args.point) return 'point'
    if (args.consumer) return 'consumer'
    if (args.site) return 'site'
    return args.plantSelected && args.plantDetailsOpen ? 'plant' : 'home'
}

// Plain substring match for the "Find by name" box; the query is never treated as a pattern.
export function matchesName(name: string, query: string): boolean {
    const needle = query.trim().toLocaleLowerCase()
    return !needle || name.toLocaleLowerCase().includes(needle)
}

function landUseLabel(landUse: string | null): string {
    if (!landUse) return 'Land use unavailable'
    const words = landUse.replaceAll('_', ' ')
    return words.charAt(0).toUpperCase() + words.slice(1)
}

export function siteRowLabel(site: DevelopmentSite): string {
    const area = site.properties.area_ha
    const areaText = area === null ? 'Area unavailable' : `${area.toLocaleString('en', { maximumFractionDigits: 1 })} ha`
    return `${landUseLabel(site.properties.land_use)} · ${areaText}`
}

export function siteSearchText(site: DevelopmentSite): string {
    return `${siteRowLabel(site)} ${site.properties.candidate_id}`
}

export function siteDistanceKm(site: DevelopmentSite, facilityId: string): number | null {
    return site.properties.associations?.find((pair) => pair.facility_id === facilityId)?.distance_km ?? null
}

// Nearest first; sites without a distance to this facility keep their order at the end.
export function sortSitesForFacility(sites: DevelopmentSite[], facilityId: string): DevelopmentSite[] {
    const distance = (site: DevelopmentSite) => siteDistanceKm(site, facilityId) ?? Number.POSITIVE_INFINITY
    return [...sites].sort((a, b) => distance(a) - distance(b))
}

// "Consumers (n)", or "Consumers (x of y)" while filters hide some; no count while a filtered result is loading.
export function consumerGroupHeader(shown: number, total: number | null, filtered: boolean): string {
    if (!filtered) return `Consumers (${shown})`
    return total === null ? 'Consumers' : `Consumers (${shown} of ${total})`
}

// RH-51: the inventory sentences shown above the consumer list in the Explore results.
export function consumerInventoryNotes(facility: Facility): string[] {
    const { consumers, inventoryStatus, confirmedEmpty } = facility.matching
    const notes: string[] = []
    if (inventoryStatus === 'incomplete') {
        notes.push(`Consumer inventory is incomplete. ${consumers.length > 0
            ? 'Results are provisional.'
            : 'No matches can be confirmed from the available records.'}`)
    }
    if (inventoryStatus === 'unavailable') notes.push('Consumer inventory unavailable.')
    if (inventoryStatus === 'unknown') notes.push('Consumer inventory coverage is unavailable.')
    if (confirmedEmpty) notes.push(`No potential consumers were found within ${SEARCH_RADIUS_KM} km.`)
    if (inventoryStatus === 'complete' && !confirmedEmpty && consumers.length === 0) {
        notes.push('Usable consumer results are unavailable.')
    }
    if (consumers.length > 0) notes.push('Heat demand and potential connections require separate verification.')
    return notes
}

// How many site filters differ from the defaults (shown on the "Site filters" button).
export function siteFilterActiveCount(filters: SiteFilters, maximumRadius: number, scoped: boolean): number {
    return Number(filters.screening !== 'priority')
        + Number(!!filters.minArea.trim())
        + Number(!!filters.maxArea.trim())
        + Number(scoped && filters.radiusKm < maximumRadius)
}
