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
import { ConsumerFilterMenu } from './ConsumerFilterBar'
import ConsumerMatchPanel from './ConsumerMatchPanel'
import DevelopmentSiteFilters from './DevelopmentSiteFilters'
import DevelopmentSiteLayer from './DevelopmentSiteLayer'
import DevelopmentSitePanel from './DevelopmentSitePanel'
import FacilityProfile from './FacilityProfile'
import HeatSourcePanel from './HeatSourcePanel'
import type { HeatSourceState } from './HeatSourcePanel'
import ReportDownload from './ReportDownload'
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
    const siteListRef = useRef<HTMLElement>(null)
    const closeDetailsRef = useRef<HTMLButtonElement>(null)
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
    const showFacilityPanel = selected && !selectedConsumer && !point && !selectedSite
    const showPanel = !!(showFacilityPanel || selectedConsumer || point || selectedSite)
    const closeLabel = selectedConsumer ? 'Close consumer details' : selectedSite ? 'Close development site details'
        : point ? 'Close map-point details' : 'Close facility details'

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

    function closeDetails() {
        mapRef.current?.closePopup()
        if (selectedConsumer) {
            setRememberedConsumer(undefined)
            consumerSelectRef.current?.focus({ preventScroll: true })
        } else if (selectedSite) {
            setRememberedSiteId('')
            siteListRef.current?.focus({ preventScroll: true })
        } else if (point) {
            pointSearchRef.current?.focus({ preventScroll: true })
        } else {
            onSelect('')
            facilitySelectRef.current?.focus({ preventScroll: true })
        }
        setFocus(null)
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
    const heatPanelProps = { state: heatSources, radiusKm: consumerRadius, onSelectFacility: selectFacility }
    const closeControl = (
        <button ref={closeDetailsRef} type="button" className="details-close" aria-label={closeLabel} onClick={closeDetails}>
            <span aria-hidden="true">×</span>
        </button>
    )

    return (
        <div className={pickingPoint ? 'explore-map-picking' : undefined}>
            {!facilityState && <p role="status">Loading industrial facilities…</p>}
            {facilityState?.kind === 'error' && <p role="alert">{facilityState.message}</p>}
            {facilityState?.kind === 'result' && facilities.length === 0 && <p role="status">No industrial facilities are available.</p>}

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
            </div>
            {pickingPoint && <p role="status">Click a point on the map or use the current map center.</p>}

            {showSites && (
                <DevelopmentSiteFilters filters={siteFilters} counts={siteResult?.counts} scoped={!!selectedId}
                    onChange={(next) => { setAllowInitialFit(false); setSiteFilters(next) }}
                    radiusKm={siteRadius} maximumRadius={siteLimit} areaError={areaError} />
            )}
            {(showConsumers || point) && <div className="matching-selector opportunity-selectors">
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
                        {inventoryData && (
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
                    </>
                )}
                {point && !showConsumers && (
                    <label title="Point-based Haversine distance">
                        Map-point search radius ({formatRadius(consumerRadius)})
                        <input type="range" min={0.5} max={DEFAULT_FILTERS.radiusKm} step={0.5}
                            value={consumerRadius} onChange={(event) => setFilters({ ...filters, radiusKm: Number(event.target.value) })} />
                    </label>
                )}
            </div>}

            <div className="opportunity-map-info">
                <ul className="opportunity-legend" aria-label="Map legend">
                    <li className="legend-facility">Industrial facilities</li>
                    {showConsumers && <li className="legend-consumer">Existing consumers</li>}
                    {showSites && siteFilters.screening !== 'review' && <li className="legend-priority">Preliminary priority sites</li>}
                    {showSites && siteFilters.screening !== 'priority' && <li className="legend-review">Sites requiring additional review</li>}
                    {siteFootprint && <li className="legend-site-radius">Development site search area (approx.)</li>}
                </ul>
                {showSites && selected && !siteFootprint && <p>Facility footprint unavailable for the search area overlay.</p>}
                {showConsumers && selected && !selected.position && <p>Facility coordinates unavailable for point-based matching.</p>}
                {showSites && !areaError && !siteState && <p role="status">Loading development sites…</p>}
                {siteState?.kind === 'error' && <p role="alert">{siteState.message}</p>}
                {siteResult?.data_status === 'partial' && <p role="status">Some development site or association data is unavailable. Results may be incomplete.</p>}
                {siteResult && sites.length === 0 && <p role="status">No published development sites match these filters.</p>}
                {showConsumers && needsInventory && <p role="status">Loading consumer inventory…</p>}
                {showConsumers && inventory?.kind === 'error' && <p role="status">{inventory.message}</p>}
                {showConsumers && !selectedId && consumerError && <p role="alert">{consumerError}</p>}
                {showConsumers && !selectedId && inventoryData && !consumerUpdating && !consumerError && consumers.length === 0 && (
                    <p>No consumers match the current filters. Change or reset the filters to see more.</p>
                )}
            </div>

            <div className={showPanel ? 'matching-layout-selected' : undefined}>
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
                    <DevelopmentSiteLayer sites={sites} selectedId={selectedSite?.properties.candidate_id} onSelect={selectSite} />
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
                        return (
                            <CircleMarker key={consumer.id} center={consumer.position} radius={isSelected ? 9 : 7}
                                bubblingMouseEvents={false} eventHandlers={{ click: () => selectConsumer(consumer) }}
                                pathOptions={{ color: isSelected ? '#ffffff' : '#094d43', fillColor: '#52d0a6', fillOpacity: 1, weight: isSelected ? 3 : 2, className: 'consumer-map-marker' }}>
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
                {showPanel && (
                    <div className="facility-side-panel">
                        {selectedConsumer && <HeatSourcePanel consumer={selectedConsumer} closeControl={closeControl} {...heatPanelProps} />}
                        {point && <HeatSourcePanel point={point} closeControl={closeControl} {...heatPanelProps} />}
                        {selectedSite && <DevelopmentSitePanel site={selectedSite} facilities={facilities}
                            onSelectFacility={selectFacility} closeControl={closeControl} />}
                        {showFacilityPanel && (
                            <>
                                <FacilityProfile facility={selected} onOpenThermalEvidence={onOpenThermalEvidence} closeControl={closeControl} />
                                <ConsumerMatchPanel facility={selected} showConsumers={showConsumers}
                                    filtered={filtersActive ? {
                                        consumers, total: consumerResult?.total ?? null, updating: consumerUpdating, error: consumerError,
                                    } : null} />
                                <ReportDownload key={selected.id} facilityId={selected.id} apiUrl={API_URL} />
                            </>
                        )}
                    </div>
                )}
            </div>
            {sites.length > 0 && (
                <details className="opportunity-sources">
                    <summary ref={siteListRef}>Choose a development site from a list</summary>
                    <ul className="site-choice-list">
                        {sites.map(({ properties }, index) => (
                            <li key={properties.candidate_id}>
                                <button type="button" aria-pressed={properties.candidate_id === selectedSite?.properties.candidate_id}
                                    onClick={() => {
                                        selectSite(properties.candidate_id)
                                        requestAnimationFrame(() => closeDetailsRef.current?.focus())
                                    }}>
                                    Site {index + 1} · {properties.status === 'priority' ? 'Preliminary priority' : 'Additional review'}
                                    {properties.area_ha !== null && ` · ${properties.area_ha.toLocaleString('en', { maximumFractionDigits: 2 })} ha`}
                                </button>
                            </li>
                        ))}
                    </ul>
                </details>
            )}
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
