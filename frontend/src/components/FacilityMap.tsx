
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
import { adaptFacilitiesResponse, formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Facility } from '../consumerMatching'
import { allConsumers, fetchHeatSources, HeatSourceApiError } from '../heatSources'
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

function SearchRadius({ center, fit }: { center: Facility['position'], fit: boolean }) {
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
            radius={SEARCH_RADIUS_KM * 1000}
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

// Zooms to a selected consumer and its nearby facilities once per search result.
function FitPoints({ points }: { points: [number, number][] }) {
    const map = useMap()

    useEffect(() => {
        if (points.length > 1) map.fitBounds(points, { padding: [32, 32], maxZoom: 14, animate: false })
    }, [points, map])

    return null
}

// RH-43: "By plant" is the facility-to-consumer view; "By consumer" finds facilities near a consumer.
type MapMode = 'plant' | 'consumer' | 'both'

const MAP_MODES: { value: MapMode, label: string }[] = [
    { value: 'plant', label: 'By plant' },
    { value: 'consumer', label: 'By consumer' },
    { value: 'both', label: 'Both' },
]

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
    const [heatSourceSearch, setHeatSourceSearch] = useState<{ consumerId: string, state: HeatSourceState } | null>(null)
    const showAllConsumers = mode !== 'plant'
    const showPlant = mode !== 'consumer'
    const selected = showPlant ? facilities.find((facility) => facility.id === selectedId) : undefined
    const hasConsumerMarkers = selected?.matching.consumers.some((consumer) => consumer.position)
    const consumers = useMemo(() => allConsumers(facilities), [facilities])
    const selectedConsumer = showAllConsumers ? consumers.find((consumer) => consumer.id === consumerId) : undefined
    const heatSources: HeatSourceState = heatSourceSearch && heatSourceSearch.consumerId === selectedConsumer?.id
        ? heatSourceSearch.state
        : { kind: 'loading' }
    // In "Both", each consumer's popup still shows its distance to the selected facility.
    const selectedDistances = new Map(selected?.matching.consumers.map((consumer) => [consumer.id, consumer.distanceKm]))
    const consumerMarkers = showAllConsumers
        ? consumers.map((consumer) => ({ ...consumer, distanceKm: selectedDistances.get(consumer.id) ?? null }))
        : selected?.matching.consumers ?? []
    const linePoints = useMemo(() => {
        const state = heatSourceSearch?.state
        if (!selectedConsumer?.position || heatSourceSearch?.consumerId !== selectedConsumer.id || state?.kind !== 'result') return []
        return [selectedConsumer.position, ...state.search.sources.flatMap((source) => source.position ? [source.position] : [])]
    }, [selectedConsumer, heatSourceSearch])

    // Selecting a facility from the consumer view goes back to the facility view.
    const selectFacility = (facilityId: string) => {
        if (mode === 'consumer') setMode('plant')
        setSelectedId(facilityId)
    }

    useEffect(() => {
        if (!selectedConsumer?.position) return
        const { id, position } = selectedConsumer
        const controller = new AbortController()

        async function loadHeatSources() {
            try {
                const search = await fetchHeatSources(API_URL, position, controller.signal)
                if (!controller.signal.aborted) setHeatSourceSearch({ consumerId: id, state: { kind: 'result', search } })
            } catch (cause) {
                if (!controller.signal.aborted) {
                    setHeatSourceSearch({
                        consumerId: id,
                        state: {
                            kind: 'error',
                            message: cause instanceof HeatSourceApiError ? cause.message : 'Could not load nearby industrial facilities.',
                        },
                    })
                }
            }
        }

        void loadHeatSources()
        return () => controller.abort()
    }, [selectedConsumer])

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
                <fieldset className="map-mode">
                    <legend>Map view</legend>
                    {MAP_MODES.map(({ value, label }) => (
                        <label key={value}>
                            <input
                                type="radio"
                                name="map-mode"
                                value={value}
                                checked={mode === value}
                                onChange={() => setMode(value)}
                            />
                            {label}
                        </label>
                    ))}
                </fieldset>
            )}

            {facilities.length > 0 && (
                <div className="matching-selector">
                    <label htmlFor="matching-facility-select">Industrial facility</label>
                    <select
                        id="matching-facility-select"
                        value={showPlant ? selectedId : ''}
                        onChange={(event) => selectFacility(event.target.value)}
                    >
                        <option value="">Select a facility</option>
                        {facilities.map((facility) => (
                            <option key={facility.id} value={facility.id}>{facility.name}</option>
                        ))}
                    </select>
                    {showAllConsumers && (
                        <>
                            <label htmlFor="consumer-select">Consumer</label>
                            <select
                                id="consumer-select"
                                value={selectedConsumer ? consumerId : ''}
                                onChange={(event) => setConsumerId(event.target.value)}
                            >
                                <option value="">Select a consumer</option>
                                {consumers.map((consumer) => (
                                    <option key={consumer.id} value={consumer.id}>{consumer.name}</option>
                                ))}
                            </select>
                        </>
                    )}
                </div>
            )}
            {(selected?.position || hasConsumerMarkers) && (
                <p>
                    {selected?.position && `${SEARCH_RADIUS_KM} km geographic search radius`}
                    {hasConsumerMarkers && !showAllConsumers && (
                        <>{selected?.position && ' · '}Green markers show potential consumers</>
                    )}
                </p>
            )}
            {showAllConsumers && consumers.length > 0 && (
                <p>
                    Green markers show {consumers.length} consumers. Select one to see industrial facilities
                    within {SEARCH_RADIUS_KM} km. Lines show straight-line distance, not pipeline routes.
                </p>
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
                    <SearchRadius key={selectedId} center={selected?.position ?? null} fit={!restoring} />

                    {selectedConsumer?.position && heatSources.kind === 'result' && (
                        <>
                            <FitPoints points={linePoints} />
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
                                    {(!showAllConsumers || consumer.distanceKm !== null) && (
                                        <p>{formatConsumerDistance(consumer.distanceKm)}</p>
                                    )}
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
                                eventHandlers={{ click: () => selectFacility(facility.id) }}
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
                            <HeatSourcePanel consumer={selectedConsumer} state={heatSources} onSelectFacility={selectFacility} />
                        )}
                        {selected && (
                            <>
                                <FacilityProfile facility={selected} onOpenThermalEvidence={onOpenThermalEvidence} />
                                <ConsumerMatchPanel facility={selected} />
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
