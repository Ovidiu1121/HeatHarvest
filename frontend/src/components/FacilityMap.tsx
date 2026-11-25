
import { useEffect, useRef, useState } from 'react'
import { Control } from 'leaflet'
import type { Circle as LeafletCircle } from 'leaflet'
import {
    AttributionControl,
    MapContainer,
    TileLayer,
    Circle,
    CircleMarker,
    Popup,
    useMap,
    useMapEvents,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { adaptFacilitiesResponse, formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, SEARCH_RADIUS_KM } from '../consumerMatching'
import type { Facility } from '../consumerMatching'
import ConsumerMatchPanel from './ConsumerMatchPanel'
import FacilityProfile from './FacilityProfile'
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
    const selected = facilities.find((facility) => facility.id === selectedId)
    const hasConsumerMarkers = selected?.matching.consumers.some((consumer) => consumer.position)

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
                <div className="matching-selector">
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
                </div>
            )}
            {(selected?.position || hasConsumerMarkers) && (
                <p>
                    {selected?.position && `${SEARCH_RADIUS_KM} km geographic search radius`}
                    {hasConsumerMarkers && (
                        <>{selected?.position && ' · '}Green markers show potential consumers</>
                    )}
                </p>
            )}
            {selected && !selected.position && <p>Facility coordinates unavailable. The search radius cannot be shown.</p>}

            <div className={selected ? 'matching-layout-selected' : undefined}>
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

                    {selected?.matching.consumers.map((consumer) => consumer.position && (
                        <CircleMarker
                            key={`${selected.id}/${consumer.id}`}
                            center={consumer.position}
                            radius={7}
                            pathOptions={{ color: '#094d43', fillColor: '#52d0a6', fillOpacity: 1, weight: 2, className: 'consumer-map-marker' }}
                        >
                            <Popup>
                                <strong>{consumer.name}</strong>
                                <p>{formatConsumerCategory(consumer.category)}</p>
                                <p>{formatConsumerDistance(consumer.distanceKm)}</p>
                                <p>{formatConsumerCertainty(consumer.certainty)}</p>
                            </Popup>
                        </CircleMarker>
                    ))}

                    {facilities.map((facility) => {
                        if (!facility.position) return null
                        const isSelected = facility.id === selectedId

                        return (
                            <CircleMarker
                                key={facility.id}
                                center={facility.position}
                                radius={isSelected ? 11 : 9}
                                eventHandlers={{ click: () => setSelectedId(facility.id) }}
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
                {selected && (
                    <div className="facility-side-panel">
                        <FacilityProfile facility={selected} onOpenThermalEvidence={onOpenThermalEvidence} />
                        <ConsumerMatchPanel facility={selected} />
                        <ReportDownload key={selected.id} facilityId={selected.id} apiUrl={API_URL} />
                    </div>
                )}
            </div>
        </div>
    )
}

export default FacilityMap
