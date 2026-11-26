
import { useEffect, useMemo, useRef, useState } from 'react'
import { Control } from 'leaflet'
import type { Circle as LeafletCircle } from 'leaflet'
import {
    AttributionControl,
    MapContainer,
    TileLayer,
    Circle,
    CircleMarker,
    Polyline,
    Popup,
    useMap,
    useMapEvents,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { adaptFacilitiesResponse, formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance } from '../consumerMatching'
import type { Facility } from '../consumerMatching'
import { allConsumers, fetchHeatSources, HeatSourceApiError } from '../heatSources'
import { ConsumerSearchApiError, DEFAULT_FILTERS, fetchConsumerSearch, formatRadius, isDefaultFilters } from '../consumerFilters'
import type { ConsumerFilters, ConsumerSearch } from '../consumerFilters'
import { ConsumerFilterMenu } from './ConsumerFilterBar'
import ConsumerMatchPanel from './ConsumerMatchPanel'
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

export type MapView = { center: [latitude: number, longitude: number], zoom: number }

const DEFAULT_VIEW: MapView = { center: [44.92, 26.03], zoom: 11 }

function SearchRadius({ center, radiusKm, fit }: { center: Facility['position'], radiusKm: number, fit: boolean }) {
    const map = useMap()
    const circle = useRef<LeafletCircle>(null)

    useEffect(() => {
        map.invalidateSize({ pan: false })
        if (fit && circle.current) {
            map.fitBounds(circle.current.getBounds(), { padding: [24, 24], animate: false })
        }
    }, [center, fit, map])

    return center && (
        <Circle
            ref={circle}
            center={center}
            radius={radiusKm * 1000}
            interactive={false}
            pathOptions={{ color: '#337f78', fillOpacity: 0.12, dashArray: '6 5', className: 'search-radius' }}
        />
    )
}

// Reports the map position so it survives switching pages (and a future thermal map can reuse it).
function ViewTracker({ onViewChange }: { onViewChange: (view: MapView) => void }) {
    const map = useMapEvents({
        moveend: () => {
            const center = map.getCenter()
            onViewChange({ center: [center.lat, center.lng], zoom: map.getZoom() })
        },
    })
    return null
}

// RH-43: "By plant" is the facility-to-consumer view; "By consumer" finds facilities near a consumer.
type MapMode = 'plant' | 'consumer'

const MAP_MODES: { value: MapMode, label: string }[] = [
    { value: 'plant', label: 'By plant' },
    { value: 'consumer', label: 'By consumer' },
]

type FilteredSearch = {
    facilityId: string
    filterKey: string
    state: { kind: 'result', search: ConsumerSearch } | { kind: 'error', message: string }
}

type Props = {
    selectedId: string
    onSelect: (facilityId: string) => void
    onOpenThermalEvidence: (facilityId: string) => void
    view: MapView | null
    onViewChange: (view: MapView) => void
}

// The selected facility and the map position live in App, so they are kept across pages.
function FacilityMap({ selectedId, onSelect, onOpenThermalEvidence, view, onViewChange }: Props) {
    const [facilities, setFacilities] = useState<Facility[]>([])
    // When coming back with a saved position, keep it instead of zooming to the selection again.
    const [initialView] = useState(view)
    const [restoring, setRestoring] = useState(view !== null)
    const setSelectedId = (facilityId: string) => {
        setRestoring(false)
        onSelect(facilityId)
    }
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [mode, setMode] = useState<MapMode>('plant')
    const [consumerId, setConsumerId] = useState('')
    // Each search result remembers its consumer, so switching consumers never shows the previous lines.
    const [heatSourceSearch, setHeatSourceSearch] = useState<{ consumerId: string, radiusKm: number, state: HeatSourceState } | null>(null)
    const showAllConsumers = mode === 'consumer'
    const showPlant = mode === 'plant'
    const selected = showPlant ? facilities.find((facility) => facility.id === selectedId) : undefined
    const hasConsumerMarkers = selected?.matching.consumers.some((consumer) => consumer.position)
    // RH-45: consumer filters, shared by both views. The inventory search (no filters) lists every consumer,
    // category and verification value.
    const [filters, setFilters] = useState<ConsumerFilters>(DEFAULT_FILTERS)
    const [inventorySearch, setInventorySearch] = useState<ConsumerSearch | null>(null)
    // Without the inventory search, the consumers matched to any facility are the same list.
    const matchedConsumers = useMemo(() => allConsumers(facilities), [facilities])
    const consumers = inventorySearch?.consumers ?? matchedConsumers
    const selectedConsumer = showAllConsumers ? consumers.find((consumer) => consumer.id === consumerId) : undefined
    const currentHeatSourceSearch = heatSourceSearch?.consumerId === selectedConsumer?.id ? heatSourceSearch : null
    const heatSources: HeatSourceState = currentHeatSourceSearch?.state ?? { kind: 'loading' }
    // The consumer view filters by category and verification only; its radius limits the facilities found.
    const consumerFilterKey = JSON.stringify([filters.hiddenCategories, filters.hiddenCertainties])
    const consumerFiltersActive = filters.hiddenCategories.length > 0 || filters.hiddenCertainties.length > 0
    const [consumerViewSearch, setConsumerViewSearch] = useState<{ filterKey: string, state: FilteredSearch['state'] } | null>(null)
    const consumerViewResult = consumerViewSearch?.state.kind === 'result' ? consumerViewSearch.state.search : null
    const consumerViewUpdating = showAllConsumers && consumerFiltersActive && consumerViewSearch?.filterKey !== consumerFilterKey
    const filteredConsumers = !consumerFiltersActive || !inventorySearch
        ? consumers
        : consumerViewResult?.consumers ?? []
    // A selected consumer stays visible and selected even when the filters would hide it.
    const visibleConsumers = selectedConsumer && !filteredConsumers.some((consumer) => consumer.id === selectedConsumer.id)
        ? [...filteredConsumers, selectedConsumer]
        : filteredConsumers
    // Each filtered result remembers its facility and filters, so a result is never shown for another facility.
    const [filteredSearch, setFilteredSearch] = useState<FilteredSearch | null>(null)
    const filterKey = JSON.stringify(filters)
    const filtersActive = !isDefaultFilters(filters)
    const facilitySearch = filteredSearch && filteredSearch.facilityId === selected?.id ? filteredSearch : null
    const facilityResult = facilitySearch?.state.kind === 'result' ? facilitySearch.state.search : null
    const filterUpdating = !!selected && (facilitySearch?.filterKey !== filterKey)
    // Until the first filtered result arrives, the unfiltered matching is exactly what the default filters show.
    const plantConsumers = facilityResult?.consumers ?? (filtersActive ? [] : selected?.matching.consumers ?? [])

    // Selecting a consumer only adds lines and a panel; the map keeps its position and zoom.
    const consumerMarkers = showAllConsumers ? visibleConsumers : plantConsumers

    // Opening a listed facility from the consumer view goes back to the facility view.
    const openFacility = (facilityId: string) => {
        setMode('plant')
        setSelectedId(facilityId)
    }

    useEffect(() => {
        const controller = new AbortController()
        fetchConsumerSearch(API_URL, { filters: DEFAULT_FILTERS, knownCategories: [], knownCertainties: [] }, controller.signal)
            .then((search) => setInventorySearch(search))
            // Without the inventory list the filters cannot be shown; the unfiltered matching stays available.
            .catch(() => undefined)
        return () => controller.abort()
    }, [])

    const selectedFacilityId = selected?.id
    useEffect(() => {
        if (!selectedFacilityId || !inventorySearch) return
        const facilityId = selectedFacilityId
        const requestFilters = JSON.parse(filterKey) as ConsumerFilters
        const controller = new AbortController()
        // A short pause lets the radius slider settle before asking the backend.
        const timer = window.setTimeout(async () => {
            try {
                const search = await fetchConsumerSearch(API_URL, {
                    facilityId,
                    filters: requestFilters,
                    knownCategories: inventorySearch.categories.map((option) => option.value),
                    knownCertainties: inventorySearch.certainties.map((option) => option.value),
                }, controller.signal)
                if (!controller.signal.aborted) setFilteredSearch({ facilityId, filterKey, state: { kind: 'result', search } })
            } catch (cause) {
                if (!controller.signal.aborted) {
                    setFilteredSearch({
                        facilityId,
                        filterKey,
                        state: {
                            kind: 'error',
                            message: cause instanceof ConsumerSearchApiError ? cause.message : 'Could not load the filtered consumers.',
                        },
                    })
                }
            }
        }, 200)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [selectedFacilityId, filterKey, inventorySearch])

    useEffect(() => {
        if (!showAllConsumers || !inventorySearch || !consumerFiltersActive) return
        const [hiddenCategories, hiddenCertainties] = JSON.parse(consumerFilterKey) as [string[], ConsumerFilters['hiddenCertainties']]
        const controller = new AbortController()
        const timer = window.setTimeout(async () => {
            try {
                const search = await fetchConsumerSearch(API_URL, {
                    filters: { ...DEFAULT_FILTERS, hiddenCategories, hiddenCertainties },
                    knownCategories: inventorySearch.categories.map((option) => option.value),
                    knownCertainties: inventorySearch.certainties.map((option) => option.value),
                }, controller.signal)
                if (!controller.signal.aborted) setConsumerViewSearch({ filterKey: consumerFilterKey, state: { kind: 'result', search } })
            } catch (cause) {
                if (!controller.signal.aborted) {
                    setConsumerViewSearch({
                        filterKey: consumerFilterKey,
                        state: {
                            kind: 'error',
                            message: cause instanceof ConsumerSearchApiError ? cause.message : 'Could not load the filtered consumers.',
                        },
                    })
                }
            }
        }, 200)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [showAllConsumers, inventorySearch, consumerFiltersActive, consumerFilterKey])

    const heatSourceRadius = filters.radiusKm
    useEffect(() => {
        if (!selectedConsumer?.position) return
        const { id, position } = selectedConsumer
        const radiusKm = heatSourceRadius
        const controller = new AbortController()

        async function loadHeatSources() {
            try {
                const search = await fetchHeatSources(API_URL, position, controller.signal, radiusKm)
                if (!controller.signal.aborted) setHeatSourceSearch({ consumerId: id, radiusKm, state: { kind: 'result', search } })
            } catch (cause) {
                if (!controller.signal.aborted) {
                    setHeatSourceSearch({
                        consumerId: id,
                        radiusKm,
                        state: {
                            kind: 'error',
                            message: cause instanceof HeatSourceApiError ? cause.message : 'Could not load nearby industrial facilities.',
                        },
                    })
                }
            }
        }

        // A short pause lets the radius slider settle before asking the backend.
        const timer = window.setTimeout(() => void loadHeatSources(), 200)
        return () => {
            window.clearTimeout(timer)
            controller.abort()
        }
    }, [selectedConsumer, heatSourceRadius])

    useEffect(() => {
        const controller = new AbortController()

        async function loadFacilities() {
            try {
                const response = await fetch(
                    `${API_URL}/facilities`,
                    { signal: controller.signal }
                )

                if (!response.ok) {
                    throw new Error(`HTTP error: ${response.status}`)
                }

                const facilities = adaptFacilitiesResponse(await response.json())
                if (!controller.signal.aborted) setFacilities(facilities)
            } catch {
                if (!controller.signal.aborted) {
                    setError('Could not load facilities from the API.')
                }
            } finally {
                if (!controller.signal.aborted) {
                    setLoading(false)
                }
            }
        }

        void loadFacilities()

        return () => controller.abort()
    }, [])

    return (
        <div>
            {loading && <p role="status">Loading industrial facilities...</p>}

            {error && <p role="alert">{error}</p>}

            {!loading && !error && (
                <p>{facilities.length} industrial facilities loaded</p>
            )}

            {facilities.length > 0 && (
                <div className="map-mode" role="group" aria-label="Map view">
                    {MAP_MODES.map(({ value, label }) => (
                        <button
                            key={value}
                            type="button"
                            className={mode === value ? 'active' : undefined}
                            aria-pressed={mode === value}
                            onClick={() => setMode(value)}
                        >
                            {label}
                        </button>
                    ))}
                </div>
            )}

            {facilities.length > 0 && (
                <div className="matching-selector">
                    {showPlant ? (
                        <>
                            <label htmlFor="matching-facility-select">Industrial facility</label>
                            <select
                                id="matching-facility-select"
                                value={selectedId}
                                onChange={(event) => setSelectedId(event.target.value)}
                            >
                                <option value="">Select a facility</option>
                                {facilities.map((facility) => (
                                    <option key={facility.id} value={facility.id}>{facility.name}</option>
                                ))}
                            </select>
                            {selected && inventorySearch && (
                                <ConsumerFilterMenu
                                    filters={filters}
                                    onChange={setFilters}
                                    categories={inventorySearch.categories.map((option) => option.value)}
                                    certainties={inventorySearch.certainties.map((option) => option.value)}
                                    counts={facilityResult}
                                    showRadius={!!selected.position}
                                    resultText={facilityResult && `${facilityResult.consumers.length} of ${facilityResult.total} consumers in the search area match`}
                                />
                            )}
                        </>
                    ) : (
                        <>
                            <label htmlFor="consumer-select">Consumer</label>
                            <select
                                id="consumer-select"
                                value={selectedConsumer ? consumerId : ''}
                                onChange={(event) => setConsumerId(event.target.value)}
                            >
                                <option value="">Select a consumer</option>
                                {visibleConsumers.map((consumer) => (
                                    <option key={consumer.id} value={consumer.id}>{consumer.name}</option>
                                ))}
                            </select>
                            {inventorySearch && (
                                <ConsumerFilterMenu
                                    filters={filters}
                                    onChange={setFilters}
                                    categories={inventorySearch.categories.map((option) => option.value)}
                                    certainties={inventorySearch.certainties.map((option) => option.value)}
                                    counts={inventorySearch}
                                    showRadius
                                    radiusHint="Industrial facilities are searched within this distance of the selected consumer."
                                    resultText={consumerViewUpdating ? 'Updating...'
                                        : consumerViewSearch?.state.kind === 'error' && consumerFiltersActive ? consumerViewSearch.state.message
                                        : `${filteredConsumers.length} of ${inventorySearch.total} consumers match`}
                                />
                            )}
                        </>
                    )}
                </div>
            )}
            {(selected?.position || hasConsumerMarkers) && (
                <p>
                    {selected?.position && `${formatRadius(filters.radiusKm)} geographic search radius`}
                    {hasConsumerMarkers && (
                        <>{selected?.position && ' · '}Green markers show potential consumers</>
                    )}
                </p>
            )}
            {showAllConsumers && consumers.length > 0 && (
                <p>
                    Green markers show {filteredConsumers.length} consumers. Select one to see industrial facilities
                    within {formatRadius(filters.radiusKm)}. Lines show straight-line distance, not pipeline routes.
                </p>
            )}
            {showAllConsumers && consumerFiltersActive && !consumerViewUpdating && filteredConsumers.length === 0 && (
                <p>No consumers match the current filters. Change or reset the filters to see more.</p>
            )}
            {selected && !selected.position && <p>Facility coordinates unavailable. The search radius cannot be shown.</p>}

            <div className={selected || selectedConsumer ? 'matching-layout-selected' : undefined}>
                <MapContainer
                    attributionControl={false}
                    center={(initialView ?? DEFAULT_VIEW).center}
                    zoom={(initialView ?? DEFAULT_VIEW).zoom}
                    scrollWheelZoom={true}
                    className="facility-map"
                >
                    <AttributionControl prefix={externalLeafletPrefix} />
                    <TileLayer
                        attribution='&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'
                        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                    />
                    <ViewTracker onViewChange={onViewChange} />
                    <SearchRadius key={selectedId} center={selected?.position ?? null} radiusKm={filters.radiusKm} fit={!restoring} />

                    {selectedConsumer?.position && heatSources.kind === 'result' && (
                        <>
                            {heatSources.search.sources.map((source) => source.position && (
                                <Polyline
                                    key={`${selectedConsumer.id}/${source.id}`}
                                    positions={[selectedConsumer.position!, source.position]}
                                    interactive={false}
                                    pathOptions={{ color: '#ffa563', weight: 2, dashArray: '4 6', className: 'heat-source-line' }}
                                />
                            ))}
                        </>
                    )}

                    {consumerMarkers.map((consumer) => {
                        if (!consumer.position) return null
                        const isSelectedConsumer = consumer.id === selectedConsumer?.id

                        return (
                            <CircleMarker
                                key={`${showAllConsumers ? 'all' : selected?.id}/${consumer.id}`}
                                center={consumer.position}
                                radius={isSelectedConsumer ? 9 : 7}
                                eventHandlers={showAllConsumers ? { click: () => setConsumerId(consumer.id) } : {}}
                                pathOptions={{
                                    color: isSelectedConsumer ? '#ffffff' : '#094d43',
                                    fillColor: '#52d0a6',
                                    fillOpacity: 1,
                                    weight: isSelectedConsumer ? 3 : 2,
                                    className: 'consumer-map-marker',
                                }}
                            >
                                <Popup>
                                    <strong>{consumer.name}</strong>
                                    <p>{formatConsumerCategory(consumer.category)}</p>
                                    {showPlant && <p>{formatConsumerDistance(consumer.distanceKm)}</p>}
                                    <p>{formatConsumerCertainty(consumer.certainty)}</p>
                                </Popup>
                            </CircleMarker>
                        )
                    })}

                    {facilities.map((facility) => {
                        if (!facility.position) return null
                        const isSelected = showPlant && facility.id === selectedId

                        return (
                            <CircleMarker
                                key={facility.id}
                                center={facility.position}
                                radius={isSelected ? 11 : 9}
                                eventHandlers={showPlant ? { click: () => setSelectedId(facility.id) } : {}}
                                pathOptions={{
                                    color: isSelected ? '#472d1b' : '#ffffff',
                                    fillColor: '#ff9b50',
                                    fillOpacity: 0.9,
                                    weight: isSelected ? 3 : 2,
                                    className: 'facility-map-marker',
                                }}
                            >
                                <Popup>
                                    <strong>{facility.name}</strong>
                                    <p>Sector: {facility.sector ?? 'Unknown'}</p>
                                    <p>ID: {facility.id}</p>
                                </Popup>
                            </CircleMarker>
                        )
                    })}
                </MapContainer>
                {(selected || selectedConsumer) && (
                    <div className="facility-side-panel">
                        {selectedConsumer && (
                            <HeatSourcePanel
                                consumer={selectedConsumer}
                                state={heatSources}
                                radiusKm={currentHeatSourceSearch?.radiusKm ?? filters.radiusKm}
                                onSelectFacility={openFacility}
                            />
                        )}
                        {selected && (
                            <>
                                <FacilityProfile facility={selected} onOpenThermalEvidence={onOpenThermalEvidence} />
                                <ConsumerMatchPanel
                                    facility={selected}
                                    filtered={filtersActive ? {
                                        consumers: plantConsumers,
                                        total: facilityResult?.total ?? null,
                                        updating: filterUpdating,
                                        error: facilitySearch?.state.kind === 'error' ? facilitySearch.state.message : null,
                                    } : null}
                                />
                                <ReportDownload key={selected.id} facilityId={selected.id} apiUrl={API_URL} />
                            </>
                        )}
                    </div>
                )}
            </div>
        </div>
    )
}

export default FacilityMap
