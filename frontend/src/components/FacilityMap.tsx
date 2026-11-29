import { useEffect, useMemo, useRef, useState } from 'react'
import { Control, geoJSON, latLngBounds } from 'leaflet'
import type { Map as LeafletMap } from 'leaflet'
import {
    AttributionControl,
    MapContainer,
    TileLayer,
    Circle,
    CircleMarker,
    Pane,
    Polyline,
    Popup,
    SVGOverlay,
    useMap,
    useMapEvents,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { adaptFacilitiesResponse, formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance } from '../consumerMatching'
import type { Consumer, Facility } from '../consumerMatching'
import { allConsumers, fetchHeatSources, HeatSourceApiError } from '../heatSources'
import { ConsumerSearchApiError, DEFAULT_FILTERS, fetchConsumerSearch, formatRadius, isDefaultFilters } from '../consumerFilters'
import type { ConsumerFilters, ConsumerSearch } from '../consumerFilters'
import {
    buildDevelopmentSiteQuery, DEFAULT_SITE_FILTERS, fetchDevelopmentSites, MAX_SITE_RADIUS_KM, siteAreaError,
} from '../developmentSites'
import type { DevelopmentSite, DevelopmentSites, SiteFilters } from '../developmentSites'
import { developmentSiteFootprint } from '../developmentSiteFootprints'
import {
    consumerGroupHeader, consumerInventoryNotes, resolvePanelView, siteFilterActiveCount, siteRowLabel, sortSitesForFacility, VIEW_DEPTH,
} from '../exploreList'
import type { PlantTab } from '../exploreList'
import { ConsumerFilterMenu } from './ConsumerFilterBar'
import ExploreHome from './ExploreHome'
import PlantCard from './PlantCard'
import DevelopmentSiteFilters from './DevelopmentSiteFilters'
import DevelopmentSiteLayer from './DevelopmentSiteLayer'
import DevelopmentSitePanel from './DevelopmentSitePanel'
import FilterPopover from './FilterPopover'
import PlantDetails from './PlantDetails'
import HeatSourcePanel from './HeatSourcePanel'
import MapLegend from './MapLegend'
import PanelView from './PanelView'
import type { PanelDirection } from './PanelView'
import type { HeatSourceState } from './HeatSourcePanel'
import './FacilityMap.css'

const API_URL = 'http://127.0.0.1:8000'
const leafletPrefix = Control.Attribution.prototype.options.prefix
const externalLeafletPrefix = typeof leafletPrefix === 'string'
    ? leafletPrefix.replace('<a href=', '<a target="_blank" rel="noopener noreferrer" href=')
    : leafletPrefix

type Position = NonNullable<Facility['position']>
type MapView = { center: Position, zoom: number }
export type FacilityMapTarget = { view: MapView | null }
const DEFAULT_VIEW: MapView = { center: [44.92, 26.03], zoom: 11 }

type OpportunityLayer = 'sites' | 'consumers' | 'both'
const OPPORTUNITY_LAYERS: { value: OpportunityLayer, label: string }[] = [
    { value: 'sites', label: 'Potential Development Sites' },
    { value: 'consumers', label: 'Existing Consumers' },
    { value: 'both', label: 'Both' },
]

type Focus = { kind: 'consumer', pin?: boolean } | { kind: 'site' } | { kind: 'point', position: Position }
type Result<T> = { kind: 'result', data: T } | { kind: 'error', message: string }
type RequestResult<T> = { key: string, state: Result<T> }
type SitePublication = Pick<DevelopmentSites, 'max_association_radius_km' | 'attribution' | 'notes'>

type Props = {
    selectedId: string
    onSelect: (facilityId: string) => void
    onOpenThermalEvidence: (facilityId: string) => void
    target: FacilityMapTarget | null
}

function MapInteractions({ initialFit, ready, facilities, sites, target, onPick }: {
    initialFit: boolean
    ready: boolean
    facilities: Facility[]
    sites: DevelopmentSite[]
    target: Props['target']
    onPick: ((point: Position) => void) | null
}) {
    const map = useMap()
    const fitPending = useRef(initialFit)
    useMapEvents({
        click: ({ latlng }) => {
            const point = latlng.wrap()
            onPick?.([point.lat, point.lng])
        },
        dragstart: () => { fitPending.current = false },
        zoomstart: () => { fitPending.current = false },
    })

    useEffect(() => {
        const container = map.getContainer()
        const observer = new ResizeObserver(() => {
            // Leaflet adjusts its pane offset for the new size, preserving the geographic center.
            if (container.clientWidth) map.invalidateSize({ animate: false })
        })
        observer.observe(container)
        return () => observer.disconnect()
    }, [map])

    useEffect(() => {
        if (!target) return
        fitPending.current = false
        map.closePopup()
        if (target.view) {
            map.invalidateSize({ animate: false })
            map.setView(target.view.center, target.view.zoom, { animate: false })
        }
    }, [map, target])

    useEffect(() => {
        if (!initialFit) fitPending.current = false
        if (!fitPending.current || !ready) return
        fitPending.current = false
        const bounds = latLngBounds([])
        for (const facility of facilities) {
            if (facility.position) bounds.extend(facility.position)
        }
        for (const site of sites) bounds.extend(geoJSON(site).getBounds())
        if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 13, animate: false })
    }, [initialFit, ready, facilities, sites, map])

    return null
}

function FacilityMap({ selectedId, onSelect, onOpenThermalEvidence, target }: Props) {
    const mapRef = useRef<LeafletMap>(null)
    const facilitySelectRef = useRef<HTMLSelectElement>(null)
    const consumerSelectRef = useRef<HTMLSelectElement>(null)
    const pointSearchRef = useRef<HTMLButtonElement>(null)
    const findBoxRef = useRef<HTMLInputElement>(null)
    // The list row that opened the current site or consumer, so closing it returns focus there.
    // The results view is drawn again on the way back, so the row is found again by its id.
    const listOpenerRef = useRef<string | null>(null)
    const [query, setQuery] = useState('')
    // A row hovered or focused in the results list is highlighted on the map.
    const [hoveredId, setHoveredId] = useState<string | null>(null)
    const closeDetailsRef = useRef<HTMLButtonElement>(null)
    const panelHeadingRef = useRef<HTMLHeadingElement>(null)
    const plantDetailsButtonRef = useRef<HTMLButtonElement>(null)
    const [facilityState, setFacilityState] = useState<Result<Facility[]> | null>(null)
    const facilities = facilityState?.kind === 'result' ? facilityState.data : []
    const selected = facilities.find((facility) => facility.id === selectedId)

    const [layer, setLayer] = useState<OpportunityLayer>('sites')
    const [focus, setFocus] = useState<Focus | null>(null)
    const [rememberedConsumer, setRememberedConsumer] = useState<Consumer>()
    const [rememberedSiteId, setRememberedSiteId] = useState('')
    const [pickingPoint, setPickingPoint] = useState(false)
    const [allowInitialFit, setAllowInitialFit] = useState(!selectedId)
    const [previousTarget, setPreviousTarget] = useState(target)
    if (previousTarget !== target) {
        setPreviousTarget(target)
        setFocus(null)
        setPickingPoint(false)
    }
    const showSites = layer !== 'consumers'
    const showConsumers = layer !== 'sites'

    const [siteFilters, setSiteFilters] = useState<SiteFilters>(DEFAULT_SITE_FILTERS)
    const [siteRequest, setSiteRequest] = useState<RequestResult<DevelopmentSites> | null>(null)
    const [sitePublication, setSitePublication] = useState<SitePublication | null>(null)
    const publishedLimit = sitePublication?.max_association_radius_km ?? MAX_SITE_RADIUS_KM
    const siteLimit = Math.floor(publishedLimit * 100 + 1e-9) / 100 || publishedLimit
    const areaError = siteAreaError(siteFilters)
    const siteRadius = Math.min(siteFilters.radiusKm, siteLimit)
    const siteKey = buildDevelopmentSiteQuery(selectedId, { ...siteFilters, radiusKm: siteRadius }).toString()
    const siteState = showSites && !areaError && siteRequest?.key === siteKey ? siteRequest.state : null
    const siteResult = siteState?.kind === 'result' ? siteState.data : null
    const sites = siteResult?.features ?? []
    const matchingSite = sites.find((site) => site.properties.candidate_id === rememberedSiteId)

    const [filters, setFilters] = useState<ConsumerFilters>(DEFAULT_FILTERS)
    const [inventory, setInventory] = useState<Result<ConsumerSearch> | null>(null)
    const inventoryData = inventory?.kind === 'result' ? inventory.data : null
    const matchedConsumers = useMemo(() => facilityState?.kind === 'result' ? allConsumers(facilityState.data) : [], [facilityState])
    const [consumerRequest, setConsumerRequest] = useState<RequestResult<ConsumerSearch> | null>(null)
    const consumerRadius = filters.radiusKm
    const categoryFiltersActive = filters.hiddenCategories.length > 0 || filters.hiddenCertainties.length > 0
    const filtersActive = selectedId ? !isDefaultFilters(filters) : categoryFiltersActive
    const scopedConsumerFilters = useMemo(() => ({
        radiusKm: selectedId ? consumerRadius : DEFAULT_FILTERS.radiusKm,
        hiddenCategories: filters.hiddenCategories,
        hiddenCertainties: filters.hiddenCertainties,
    }), [selectedId, consumerRadius, filters.hiddenCategories, filters.hiddenCertainties])
    const consumerKey = JSON.stringify([selectedId, scopedConsumerFilters])
    const needsConsumerSearch = showConsumers && !!inventoryData && (!!selectedId || categoryFiltersActive)
    const consumerState = needsConsumerSearch && consumerRequest?.key === consumerKey ? consumerRequest.state : null
    const consumerUpdating = needsConsumerSearch && consumerState === null
    const consumerResult = consumerState?.kind === 'result' ? consumerState.data : null
    const scopedConsumers = selected?.matching.consumers ?? []
    const consumers = consumerResult?.consumers ?? (filtersActive ? [] : selectedId ? scopedConsumers : inventoryData?.consumers ?? matchedConsumers)
    const matchingConsumer = showConsumers ? consumers.find((consumer) => consumer.id === rememberedConsumer?.id) : undefined
    const focusedSite = focus?.kind === 'site' ? matchingSite : undefined
    // An explicit consumer selection stays pinned during filtering. Layer restoration uses current matches.
    const selectedConsumer = showConsumers && focus?.kind === 'consumer'
        ? matchingConsumer ?? (focus.pin ? rememberedConsumer : undefined)
        : focus?.kind === 'site' && !focusedSite && (siteState !== null || !!areaError || !showSites) ? matchingConsumer : undefined
    const selectedSite = focusedSite ?? (
        focus?.kind === 'consumer' && !selectedConsumer && inventory !== null && !consumerUpdating ? matchingSite : undefined
    )
    const visibleConsumers = selectedConsumer && !consumers.some((consumer) => consumer.id === selectedConsumer.id)
        ? [...consumers, selectedConsumer] : consumers

    const point = focus?.kind === 'point' ? focus.position : null
    const targetPosition = point ?? selectedConsumer?.position ?? null
    const heatKey = targetPosition ? JSON.stringify([targetPosition, consumerRadius]) : null
    const [heatRequest, setHeatRequest] = useState<{ key: string, state: HeatSourceState } | null>(null)
    const heatSources: HeatSourceState = heatRequest && heatRequest.key === heatKey ? heatRequest.state : { kind: 'loading' }
    const associatedIds = new Set(selectedSite?.properties.associations?.map((pair) => pair.facility_id) ??
        (heatSources.kind === 'result' ? heatSources.search.sources.map((source) => source.id) : []))
    const radiusCenter = targetPosition ?? (showConsumers ? selected?.position : null)
    const siteFootprint = showSites && selected ? developmentSiteFootprint(selected.id) : undefined

    // RH-51: the side panel always shows one view: results, plant details, or a site/consumer/map point.
    // Plant details stay open only for the plant they were opened for.
    const [detailsFor, setDetailsFor] = useState('')
    // The chosen tab is remembered when switching between plants.
    const [plantTab, setPlantTab] = useState<PlantTab>('overview')
    const plantDetailsOpen = !!selectedId && detailsFor === selectedId
    const panelView = resolvePanelView({
        point: !!point, consumer: !!selectedConsumer, site: !!selectedSite, plantSelected: !!selected, plantDetailsOpen,
    })
    const viewKey = `${panelView}:${point?.join(',') ?? selectedConsumer?.id ?? selectedSite?.properties.candidate_id ?? selectedId}`
    // Deeper views slide in from the right, going back slides in from the left.
    const [shownView, setShownView] = useState<{ key: string, kind: typeof panelView, direction: PanelDirection }>(
        { key: viewKey, kind: panelView, direction: 'forward' })
    if (shownView.key !== viewKey) {
        setShownView({ key: viewKey, kind: panelView, direction: VIEW_DEPTH[panelView] >= VIEW_DEPTH[shownView.kind] ? 'forward' : 'back' })
        // The hovered row leaves with the old view without a mouse-leave event, so its map highlight is cleared here.
        setHoveredId(null)
    }
    const panelDirection = shownView.direction

    function selectLayer(next: OpportunityLayer) {
        if (next === layer) return
        mapRef.current?.closePopup()
        setAllowInitialFit(false)
        setLayer(next)
        if (focus?.kind === 'point') return

        // For Both, try to restore the layer that has just become visible.
        const nextKind = next === 'sites' || (next === 'both' && layer === 'consumers') ? 'site' : 'consumer'
        if (nextKind === focus?.kind) return
        if (nextKind === 'site' ? rememberedSiteId : rememberedConsumer) setFocus({ kind: nextKind })
        else if (next !== 'both') setFocus(null)
    }

    function selectFacility(facilityId: string, fromMarker = false) {
        if (!fromMarker) mapRef.current?.closePopup()
        setAllowInitialFit(false)
        setDetailsFor('')
        setFocus(null)
        setPickingPoint(false)
        onSelect(facilityId)
    }

    function selectConsumer(consumer: Consumer | undefined) {
        setAllowInitialFit(false)
        setRememberedConsumer(consumer)
        setFocus(consumer ? { kind: 'consumer', pin: true } : null)
    }

    function selectSite(id: string) {
        mapRef.current?.closePopup()
        setAllowInitialFit(false)
        setRememberedSiteId(id)
        setFocus(id ? { kind: 'site' } : null)
    }

    // After a view closes, focus goes back to the control that opened it, or to the new view's heading.
    function focusAfterView(target: () => HTMLElement | null) {
        requestAnimationFrame(() => {
            const element = target()
            if (element?.isConnected) element.focus({ preventScroll: true })
            else panelHeadingRef.current?.focus({ preventScroll: true })
        })
    }

    function listRow(id: string | undefined): () => HTMLElement | null {
        const fromList = !!id && listOpenerRef.current === id
        return () => fromList ? document.querySelector<HTMLElement>(`.explore-panel [data-result-id="${CSS.escape(id)}"]`) : null
    }

    function closeDetails() {
        mapRef.current?.closePopup()
        if (selectedConsumer) {
            const row = listRow(selectedConsumer.id)
            setRememberedConsumer(undefined)
            focusAfterView(() => row() ?? consumerSelectRef.current)
        } else if (selectedSite) {
            const row = listRow(selectedSite.properties.candidate_id)
            setRememberedSiteId('')
            focusAfterView(() => row() ?? findBoxRef.current)
        } else if (point) {
            focusAfterView(() => pointSearchRef.current)
        } else {
            onSelect('')
            setDetailsFor('')
            focusAfterView(() => facilitySelectRef.current)
        }
        setFocus(null)
    }

    function openPlantDetails(facilityId = selectedId, tab?: PlantTab) {
        setDetailsFor(facilityId)
        if (tab) setPlantTab(tab)
    }

    function closePlantDetails() {
        setDetailsFor('')
        focusAfterView(() => plantDetailsButtonRef.current)
    }

    // Choosing from the results list moves focus to the details' back button (keyboard users land in the details).
    function selectSiteFromList(id: string) {
        listOpenerRef.current = id
        selectSite(id)
        requestAnimationFrame(() => closeDetailsRef.current?.focus())
    }

    function selectConsumerFromList(consumer: Consumer) {
        listOpenerRef.current = consumer.id
        mapRef.current?.closePopup()
        selectConsumer(consumer)
        requestAnimationFrame(() => closeDetailsRef.current?.focus())
    }

    // "Open this facility" from a site, consumer or map point goes straight to its details.
    function openFacilityDetails(facilityId: string) {
        selectFacility(facilityId)
        openPlantDetails(facilityId)
    }

    function pickPoint(position: Position) {
        mapRef.current?.closePopup()
        setFocus({ kind: 'point', position })
        setPickingPoint(false)
    }

    useEffect(() => {
        const controller = new AbortController()
        async function loadFacilities() {
            try {
                const response = await fetch(API_URL + '/facilities', { signal: controller.signal })
                if (!response.ok) throw new Error('Could not load facilities.')
                const data = adaptFacilitiesResponse(await response.json())
                if (!controller.signal.aborted) setFacilityState({ kind: 'result', data })
            } catch {
                if (!controller.signal.aborted) setFacilityState({ kind: 'error', message: 'Could not load facilities from the API.' })
            }
        }
        void loadFacilities()
        return () => controller.abort()
    }, [])

    useEffect(() => {
        if (!showSites || areaError) return
        const controller = new AbortController()
        const timer = window.setTimeout(async () => {
            try {
                const data = await fetchDevelopmentSites(API_URL, new URLSearchParams(siteKey), controller.signal)
                if (!controller.signal.aborted) {
                    const { max_association_radius_km, attribution, notes } = data
                    setSitePublication({ max_association_radius_km, attribution, notes })
                    setSiteRequest({ key: siteKey, state: { kind: 'result', data } })
                }
            } catch {
                if (!controller.signal.aborted) setSiteRequest({
                    key: siteKey, state: { kind: 'error', message: 'Development site data is unavailable.' },
                })
            }
        }, siteKey ? 150 : 0)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [showSites, siteKey, areaError])

    const needsInventory = showConsumers && inventory === null
    useEffect(() => {
        if (!needsInventory) return
        const controller = new AbortController()
        fetchConsumerSearch(API_URL, { filters: DEFAULT_FILTERS, knownCategories: [], knownCertainties: [] }, controller.signal)
            .then((data) => {
                if (!controller.signal.aborted) setInventory({ kind: 'result', data })
            })
            .catch(() => {
                if (!controller.signal.aborted) setInventory({ kind: 'error', message: 'Consumer inventory could not be loaded. Showing available facility matches.' })
            })
        return () => controller.abort()
    }, [needsInventory])

    useEffect(() => {
        if (!needsConsumerSearch || !inventoryData) return
        const controller = new AbortController()
        const timer = window.setTimeout(async () => {
            try {
                const data = await fetchConsumerSearch(API_URL, {
                    facilityId: selectedId || undefined,
                    filters: scopedConsumerFilters,
                    knownCategories: inventoryData.categories.map((option) => option.value),
                    knownCertainties: inventoryData.certainties.map((option) => option.value),
                }, controller.signal)
                if (!controller.signal.aborted) setConsumerRequest({ key: consumerKey, state: { kind: 'result', data } })
            } catch (cause) {
                if (!controller.signal.aborted) setConsumerRequest({
                    key: consumerKey,
                    state: { kind: 'error', message: cause instanceof ConsumerSearchApiError ? cause.message : 'Could not load the filtered consumers.' },
                })
            }
        }, 150)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [needsConsumerSearch, inventoryData, selectedId, scopedConsumerFilters, consumerKey])

    useEffect(() => {
        if (!targetPosition || !heatKey) return
        const controller = new AbortController()
        const timer = window.setTimeout(async () => {
            try {
                const search = await fetchHeatSources(API_URL, targetPosition, controller.signal, consumerRadius)
                if (!controller.signal.aborted) setHeatRequest({ key: heatKey, state: { kind: 'result', search } })
            } catch (cause) {
                if (!controller.signal.aborted) setHeatRequest({
                    key: heatKey,
                    state: { kind: 'error', message: cause instanceof HeatSourceApiError ? cause.message : 'Could not load nearby industrial facilities.' },
                })
            }
        }, 150)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [targetPosition, heatKey, consumerRadius])

    useEffect(() => {
        if (!pickingPoint) return
        function cancelOnEscape(event: KeyboardEvent) {
            if (event.key === 'Escape') setPickingPoint(false)
        }
        document.addEventListener('keydown', cancelOnEscape)
        return () => document.removeEventListener('keydown', cancelOnEscape)
    }, [pickingPoint])

    const consumerError = consumerState?.kind === 'error' ? consumerState.message : null
    const consumerCount = selectedId
        ? consumerResult && `${consumers.length} of ${consumerResult.total} consumers in the search area match`
        : inventoryData && `${consumers.length} of ${inventoryData.total} consumers match`
    const heatPanelProps = { state: heatSources, radiusKm: consumerRadius, onSelectFacility: openFacilityDetails }

    const legendItems = [
        { className: 'legend-facility', label: 'Industrial facilities' },
        ...(showConsumers ? [{ className: 'legend-consumer', label: 'Existing consumers' }] : []),
        ...(showSites && siteFilters.screening !== 'review' ? [{ className: 'legend-priority', label: 'Preliminary priority sites' }] : []),
        ...(showSites && siteFilters.screening !== 'priority' ? [{ className: 'legend-review', label: 'Sites requiring additional review' }] : []),
        ...(siteFootprint ? [{ className: 'legend-site-radius', label: 'Development site search area (approx.)' }] : []),
    ]

    // RH-51: every message about the map sits in one slim line under the controls.
    const statusMessages = [
        !facilityState && <p key="facilities-loading" role="status">Loading industrial facilities…</p>,
        facilityState?.kind === 'error' && <p key="facilities-error" role="alert">{facilityState.message}</p>,
        facilityState?.kind === 'result' && facilities.length === 0 && <p key="facilities-empty" role="status">No industrial facilities are available.</p>,
        pickingPoint && <p key="picking" role="status">Click a point on the map or use the current map center.</p>,
        showSites && selected && !siteFootprint && <p key="footprint">Facility footprint unavailable for the search area overlay.</p>,
        showConsumers && selected && !selected.position && <p key="coordinates">Facility coordinates unavailable for point-based matching.</p>,
        showSites && !areaError && !siteState && <p key="sites-loading" role="status">Loading development sites…</p>,
        siteState?.kind === 'error' && <p key="sites-error" role="alert">{siteState.message}</p>,
        siteResult?.data_status === 'partial' && <p key="sites-partial" role="status">Some development site or association data is unavailable. Results may be incomplete.</p>,
        siteResult && sites.length === 0 && <p key="sites-empty" role="status">No published development sites match these filters.</p>,
        showConsumers && needsInventory && <p key="inventory-loading" role="status">Loading consumer inventory…</p>,
        showConsumers && inventory?.kind === 'error' && <p key="inventory-error" role="status">{inventory.message}</p>,
        showConsumers && !selectedId && consumerError && <p key="consumers-error" role="alert">{consumerError}</p>,
        showConsumers && !selectedId && inventoryData && !consumerUpdating && !consumerError && consumers.length === 0 && (
            <p key="consumers-empty">No consumers match the current filters. Change or reset the filters to see more.</p>
        ),
    ].filter(Boolean)

    const backTo = plantDetailsOpen && selected ? `Back to ${selected.name}` : 'Back to results'

    function panelContent() {
        const common = { viewKey: shownView.key, direction: panelDirection, headingRef: panelHeadingRef, backRef: closeDetailsRef }
        if (panelView === 'point' && point) {
            return (
                <PanelView {...common} title="Selected map point" regionLabel="Heat sources near selected map point"
                    busy={heatSources.kind === 'loading'}
                    back={{ label: 'Close map-point details', title: backTo, onClick: closeDetails }}>
                    <HeatSourcePanel point={point} {...heatPanelProps} />
                </PanelView>
            )
        }
        if (panelView === 'consumer' && selectedConsumer) {
            return (
                <PanelView {...common} title={selectedConsumer.name} regionLabel={`Heat sources near ${selectedConsumer.name}`}
                    busy={heatSources.kind === 'loading'}
                    back={{ label: 'Close consumer details', title: backTo, onClick: closeDetails }}>
                    <HeatSourcePanel consumer={selectedConsumer} {...heatPanelProps} />
                </PanelView>
            )
        }
        if (panelView === 'site' && selectedSite) {
            const id = selectedSite.properties.candidate_id
            return (
                <PanelView {...common} title={siteRowLabel(selectedSite)} subtitle={id} regionLabel={`Development site ${id}`}
                    back={{ label: 'Close development site details', title: backTo, onClick: closeDetails }}>
                    <DevelopmentSitePanel site={selectedSite} facilities={facilities} onSelectFacility={openFacilityDetails} />
                </PanelView>
            )
        }
        if (panelView === 'plant' && selected) {
            return (
                <PanelView {...common} title={selected.name} subtitle={selected.sector ?? undefined}
                    regionLabel={`Facility details for ${selected.name}`}
                    back={{ label: 'Back to results', title: 'Back to results', onClick: closePlantDetails }}>
                    <PlantDetails facility={selected} tab={plantTab} onTab={setPlantTab}
                        onOpenThermalEvidence={onOpenThermalEvidence} apiUrl={API_URL} />
                </PanelView>
            )
        }
        const homeSites = showSites && siteResult ? (selectedId ? sortSitesForFacility(sites, selectedId) : sites) : showSites ? [] : null
        const noneMatch = <p className="result-empty">None match the current filters.</p>
        return (
            <PanelView {...common} title={selected ? 'Nearby opportunities' : 'Explore the pilot region'} regionLabel="Results">
                <ExploreHome
                    plant={selected && (
                        <PlantCard facility={selected} detailsRef={plantDetailsButtonRef}
                            onDetails={() => openPlantDetails()} onReport={() => openPlantDetails(selectedId, 'report')} onClear={closeDetails} />
                    )}
                    query={query}
                    onQuery={setQuery}
                    findRef={findBoxRef}
                    sites={homeSites}
                    consumers={showConsumers ? visibleConsumers : null}
                    facilityId={selectedId}
                    selectedSiteId={selectedSite?.properties.candidate_id}
                    selectedConsumerId={selectedConsumer?.id}
                    consumerHeader={consumerGroupHeader(visibleConsumers.length, consumerResult?.total ?? null, filtersActive)}
                    consumerNotes={selected ? consumerInventoryNotes(selected) : ['Heat demand and potential connections require separate verification.']}
                    siteStatus={showSites && !areaError && !siteState ? <p className="result-empty">Loading…</p>
                        : siteResult && sites.length === 0 ? noneMatch : null}
                    consumerStatus={consumerUpdating ? <p className="result-empty">Updating…</p>
                        : consumerError ? <p className="result-empty">{consumerError}</p>
                            : inventoryData && visibleConsumers.length === 0 ? noneMatch : null}
                    onSelectSite={selectSiteFromList}
                    onSelectConsumer={selectConsumerFromList}
                    onHover={setHoveredId}
                />
            </PanelView>
        )
    }

    return (
        <div className={pickingPoint ? 'explore explore-map-picking' : 'explore'}>
            <div className="explore-toolbar">
                <div className="map-mode" role="group" aria-label="Opportunity layers">
                    {OPPORTUNITY_LAYERS.map(({ value, label }) => (
                        <button key={value} type="button" className={value === layer ? 'active' : undefined}
                            aria-pressed={layer === value} onClick={() => selectLayer(value)}>
                            {label}
                        </button>
                    ))}
                </div>

                <div className="matching-selector">
                    <label htmlFor="matching-facility-select">Industrial facility</label>
                    <select ref={facilitySelectRef} id="matching-facility-select" value={selectedId}
                        onChange={(event) => selectFacility(event.target.value)}>
                        <option value="">Select a facility</option>
                        {facilities.map((facility) => <option key={facility.id} value={facility.id}>{facility.name}</option>)}
                    </select>
                    {showConsumers && (
                        <>
                            <label htmlFor="consumer-select">Consumer</label>
                            <select ref={consumerSelectRef} id="consumer-select" value={selectedConsumer?.id ?? ''} onChange={(event) => {
                                mapRef.current?.closePopup()
                                selectConsumer(visibleConsumers.find((consumer) => consumer.id === event.target.value))
                            }}>
                                <option value="">Select a consumer</option>
                                {visibleConsumers.map((consumer) => <option key={consumer.id} value={consumer.id}>{consumer.name}</option>)}
                            </select>
                        </>
                    )}
                    <button ref={pointSearchRef} type="button" className="filter-toggle" aria-pressed={pickingPoint} onClick={() => {
                        setAllowInitialFit(false)
                        setPickingPoint(!pickingPoint)
                    }}>
                        {pickingPoint ? 'Cancel point selection' : 'Search from map point'}
                    </button>
                    {pickingPoint && (
                        <button type="button" className="filter-clear" onClick={() => {
                            const center = mapRef.current?.getCenter().wrap()
                            if (center) pickPoint([center.lat, center.lng])
                        }}>Use map center</button>
                    )}
                    {showSites && (
                        <FilterPopover label="Site filters" activeCount={siteFilterActiveCount(siteFilters, siteLimit, !!selectedId)}
                            onReset={() => { setAllowInitialFit(false); setSiteFilters(DEFAULT_SITE_FILTERS) }}>
                            <DevelopmentSiteFilters filters={siteFilters} counts={siteResult?.counts} scoped={!!selectedId}
                                onChange={(next) => { setAllowInitialFit(false); setSiteFilters(next) }}
                                radiusKm={siteRadius} maximumRadius={siteLimit} areaError={areaError} />
                        </FilterPopover>
                    )}
                    {showConsumers && inventoryData && (
                        <ConsumerFilterMenu
                            menuLabel="Consumer filters"
                            radiusLabel="Consumer search radius"
                            filters={filters}
                            onChange={setFilters}
                            categories={inventoryData.categories.map((option) => option.value)}
                            certainties={inventoryData.certainties.map((option) => option.value)}
                            counts={selectedId ? consumerResult : inventoryData}
                            showRadius
                            radiusHint={selectedId
                                ? 'Point-based Haversine distance. The ranking score always uses the full 10 km.'
                                : 'Point-based Haversine distance. Industrial facilities are searched within this distance of the selected consumer or map point.'}
                            resultText={consumerUpdating ? 'Updating…' : consumerError ?? consumerCount}
                        />
                    )}
                    {point && !showConsumers && (
                        <label title="Point-based Haversine distance">
                            Map-point search radius ({formatRadius(consumerRadius)})
                            <input type="range" min={0.5} max={DEFAULT_FILTERS.radiusKm} step={0.5}
                                value={consumerRadius} onChange={(event) => setFilters({ ...filters, radiusKm: Number(event.target.value) })} />
                        </label>
                    )}
                </div>
            </div>

            <div className="explore-workspace">
                <div className="explore-map">
                    {/* Messages float over the map's top edge, so showing one never pushes the map down. */}
                    {statusMessages.length > 0 && <div className="explore-status">{statusMessages}</div>}
                    <MapContainer ref={mapRef} attributionControl={false} center={DEFAULT_VIEW.center}
                        zoom={DEFAULT_VIEW.zoom} scrollWheelZoom className="facility-map">
                        <AttributionControl prefix={externalLeafletPrefix} />
                        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'
                            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                        <MapInteractions initialFit={allowInitialFit} ready={facilityState !== null && siteState !== null}
                            facilities={facilities} sites={sites} target={target} onPick={pickingPoint ? pickPoint : null} />
                        {siteFootprint && (
                            <Pane name="development-site-search-area" style={{ zIndex: 390, pointerEvents: 'none' }}>
                                <SVGOverlay key={selectedId} bounds={siteFootprint.bounds} className="site-search-area" interactive={false}
                                    attributes={{ viewBox: siteFootprint.viewBox, preserveAspectRatio: 'none', 'aria-hidden': 'true' }}
                                    attribution={selectedId === 'plo_005' ? 'Footprint digitized from Copernicus Sentinel-2 data (2026)' : undefined}>
                                    {/* Paint once at group opacity to avoid seams between round-buffered rings and polygon parts. */}
                                    <g fillRule="evenodd" strokeLinejoin="round" strokeWidth={2 * siteRadius * 1000 * siteFootprint.metresToMercator}>
                                        {siteFootprint.paths.map((path) => <path key={path} d={path} />)}
                                    </g>
                                </SVGOverlay>
                            </Pane>
                        )}
                        <DevelopmentSiteLayer sites={sites} selectedId={selectedSite?.properties.candidate_id} highlightedId={hoveredId ?? undefined}
                            onSelect={selectSite} />
                        {radiusCenter && (
                            <Circle center={radiusCenter} radius={consumerRadius * 1000} interactive={false}
                                pathOptions={{ color: '#337f78', fillOpacity: 0.12, dashArray: '6 5', className: 'search-radius' }} />
                        )}
                        {targetPosition && heatSources.kind === 'result' && heatSources.search.sources.map((source) => source.position && (
                            <Polyline key={source.id} positions={[targetPosition, source.position]} interactive={false}
                                pathOptions={{ color: '#ffa563', weight: 2, dashArray: '4 6', className: 'heat-source-line' }} />
                        ))}
                        {showConsumers && visibleConsumers.map((consumer) => {
                            if (!consumer.position) return null
                            const isSelected = consumer.id === selectedConsumer?.id
                            const isHovered = consumer.id === hoveredId
                            return (
                                <CircleMarker key={consumer.id} center={consumer.position} radius={isSelected ? 9 : 7}
                                    bubblingMouseEvents={false} eventHandlers={{ click: () => selectConsumer(consumer) }}
                                    pathOptions={{ color: isSelected || isHovered ? '#ffffff' : '#094d43', fillColor: isHovered ? '#8ff0cd' : '#52d0a6', fillOpacity: 1,
                                    weight: isHovered ? 4 : isSelected ? 3 : 2, className: 'consumer-map-marker' }}>
                                    <Popup autoPan={false}>
                                        <strong>{consumer.name}</strong>
                                        <p>{formatConsumerCategory(consumer.category)}</p>
                                        {selectedId && <p>{formatConsumerDistance(consumer.distanceKm)}</p>}
                                        <p>{formatConsumerCertainty(consumer.certainty)}</p>
                                    </Popup>
                                </CircleMarker>
                            )
                        })}
                        {facilities.map((facility) => {
                            if (!facility.position) return null
                            const isSelected = facility.id === selectedId
                            const associated = associatedIds.has(facility.id)
                            return (
                                <CircleMarker key={facility.id} center={facility.position} radius={isSelected || associated ? 11 : 9}
                                className="facility-map-marker"
                                    bubblingMouseEvents={false} eventHandlers={{ click: () => selectFacility(facility.id, true) }}
                                    pathOptions={{ color: associated ? '#2b70cd' : isSelected ? '#472d1b' : '#ffffff', fillColor: '#ff9b50', fillOpacity: 0.95,
                                        weight: associated ? 4 : isSelected ? 3 : 2 }}>
                                    <Popup autoPan={false}>
                                        <strong>{facility.name}</strong>
                                        <p>Sector: {facility.sector ?? 'Unknown'}</p>
                                        <p>ID: {facility.id}</p>
                                    </Popup>
                                </CircleMarker>
                            )
                        })}
                        {point && <CircleMarker center={point} radius={7} interactive={false}
                            pathOptions={{ color: '#172c43', fillColor: '#fff', fillOpacity: 1, weight: 3, className: 'search-point' }} />}
                    </MapContainer>
                    <MapLegend items={legendItems} />
                </div>
                <aside className="explore-panel" aria-label="Details panel">
                    {panelContent()}
                </aside>
            </div>
            <details className="opportunity-sources">
                <summary>Data sources &amp; methodology</summary>
                <p>Development sites use the saved minimum polygon-to-facility-footprint distance in UTM 35N. The map shades an approximate buffer around the RH-39 footprint using the local Web Mercator scale. A matching polygon can extend beyond the shaded area. Candidate coverage follows the published pilot extent.</p>
                <p>Consumer and map-point searches use point-based Haversine distance. Geographic proximity leaves pipeline routing and legal, engineering, flood and economic feasibility to separate assessment.</p>
                {sitePublication && (
                    <>
                        <ul>{sitePublication.notes.map((note) => <li key={note}>{note}</li>)}</ul>
                        <ul>{sitePublication.attribution.map((source) => (
                            <li key={source.url}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.name}</a></li>
                        ))}</ul>
                    </>
                )}
            </details>
        </div>
    )
}

export default FacilityMap
