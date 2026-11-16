
import { useEffect, useState } from 'react'
import {
    MapContainer,
    TileLayer,
    CircleMarker,
    Popup,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'

type Facility = {
    facility_id: string
    name: string
    industrial_sector: string | null
    coordinates: {
        latitude: number | null
        longitude: number | null
    }
}

type FacilitiesResponse = {
    facilities: Facility[]
}

function FacilityMap() {
    const [facilities, setFacilities] = useState<Facility[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        const controller = new AbortController()

        async function loadFacilities() {
            try {
                const response = await fetch(
                    'http://127.0.0.1:8000/facilities',
                    { signal: controller.signal }
                )

                if (!response.ok) {
                    throw new Error(`HTTP error: ${response.status}`)
                }

                const data: FacilitiesResponse = await response.json()
                setFacilities(data.facilities)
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
            {loading && <p>Loading industrial facilities...</p>}

            {error && <p role="alert">{error}</p>}

            {!loading && !error && (
                <p>{facilities.length} industrial facilities loaded</p>
            )}

            <MapContainer
                center={[44.92, 26.03]}
                zoom={11}
                scrollWheelZoom={true}
                style={{
                    height: '470px',
                    width: '100%',
                    borderRadius: '12px',
                }}
            >
                <TileLayer
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

                {facilities.map((facility) => {
                    const latitude = facility.coordinates?.latitude
                    const longitude = facility.coordinates?.longitude

                    if (
                        typeof latitude !== 'number' ||
                        typeof longitude !== 'number'
                    ) {
                        return null
                    }

                    return (
                        <CircleMarker
                            key={facility.facility_id}
                            center={[latitude, longitude]}
                            radius={9}
                            pathOptions={{
                                color: '#ffffff',
                                fillColor: '#ff9b50',
                                fillOpacity: 0.9,
                                weight: 2,
                            }}
                        >
                            <Popup>
                                <strong>{facility.name}</strong>
                                <p>
                                    Sector: {facility.industrial_sector ?? 'Unknown'}
                                </p>
                                <p>ID: {facility.facility_id}</p>
                            </Popup>
                        </CircleMarker>
                    )
                })}
            </MapContainer>
        </div>
    )
}

export default FacilityMap
