import { Fragment, useCallback, useMemo, useSyncExternalStore } from 'react'
import { divIcon, point } from 'leaflet'
import type { Map as LeafletMap, Point } from 'leaflet'
import { Marker, Polyline, Popup, useMap } from 'react-leaflet'
import type { Facility } from '../consumerMatching'

const icons = Object.fromEntries(['default', 'associated', 'selected', 'selected-associated'].map((state) => [
    state, divIcon({ className: `facility-map-marker facility-marker-${state}`, html: '<span></span>', iconSize: [26, 26], iconAnchor: [13, 13] }),
]))

// Keep nearby hit targets separate at regional zoom. A leader connects each displaced
// symbol to its true location. All geographic searches still use the source coordinates.
function placeMarkers(facilities: Facility[], map: LeafletMap, zoom: number) {
    const occupied: Point[] = []
    return facilities.flatMap((facility) => {
        if (!facility.position) return []
        const origin = map.project(facility.position, zoom)
        let pixel = origin
        for (let attempt = 0; occupied.some((other) => other.distanceTo(pixel) < 36); attempt++) {
            const angle = (attempt % 8) * Math.PI / 4
            const radius = 38 * (1 + Math.floor(attempt / 8))
            pixel = origin.add(point(Math.cos(angle), Math.sin(angle)).multiplyBy(radius))
        }
        occupied.push(pixel)
        return [{ facility, origin: facility.position, position: map.unproject(pixel, zoom), displaced: pixel !== origin }]
    })
}

type Props = {
    facilities: Facility[]
    selectedId: string
    associatedIds: Set<string>
    onSelect: (id: string) => void
}

export default function FacilityMarkers({ facilities, selectedId, associatedIds, onSelect }: Props) {
    const map = useMap()
    const subscribe = useCallback((changed: () => void) => {
        map.on('zoomend', changed)
        return () => { map.off('zoomend', changed) }
    }, [map])
    const zoom = useSyncExternalStore(subscribe, () => map.getZoom())
    const markers = useMemo(() => placeMarkers(facilities, map, zoom), [facilities, map, zoom])

    return markers.map(({ facility, position, origin, displaced }) => {
        const selected = facility.id === selectedId
        const associated = associatedIds.has(facility.id)
        const state = selected ? (associated ? 'selected-associated' : 'selected') : associated ? 'associated' : 'default'
        return <Fragment key={facility.id}>
            {displaced && <Polyline positions={[origin, position]} interactive={false}
                pathOptions={{ color: '#ffce9c', weight: 1.5, opacity: 0.9 }} />}
            <Marker position={position} title={facility.name} alt={facility.name} icon={icons[state]}
                bubblingMouseEvents={false} eventHandlers={{
                    add: ({ target }) => target.getElement()?.setAttribute('data-facility-id', facility.id),
                    click: () => onSelect(facility.id),
                    keydown: ({ originalEvent, target }) => {
                        if (originalEvent.key !== 'Enter' && originalEvent.key !== ' ') return
                        originalEvent.preventDefault()
                        onSelect(facility.id)
                        target.openPopup()
                    },
                }}>
                <Popup autoPan={false}><strong>{facility.name}</strong><p>{facility.sector}</p></Popup>
            </Marker>
        </Fragment>
    })
}
