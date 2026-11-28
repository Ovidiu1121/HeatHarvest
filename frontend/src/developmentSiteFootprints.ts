import { CRS, latLng, latLngBounds } from 'leaflet'
import type { MultiPolygon, Polygon } from 'geojson'
import perimeters from '../../data/pilot/perimeters.geojson?raw'
import { MAX_SITE_RADIUS_KM, readPolygonGeometry } from './developmentSites'

function projectFootprint(polygons: readonly (Polygon | MultiPolygon)[]) {
    const coordinates = polygons.flatMap((geometry) =>
        geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates,
    )
    const positions = coordinates.map((polygon) => polygon.map((ring) => ring.map(([lon, lat]) => latLng(lat, lon))))
    const center = latLngBounds(positions.flat(2)).getCenter()
    const origin = CRS.EPSG3857.project(center)
    const metresToMercator = 1 / Math.cos(center.lat * Math.PI / 180)
    const projected = positions.map((polygon) => polygon.map((ring) => ring.map((position) =>
        CRS.EPSG3857.project(position).subtract(origin),
    )))
    const vertices = projected.flat(2)
    const padding = MAX_SITE_RADIUS_KM * 1000 * metresToMercator + 1
    const left = Math.min(...vertices.map(({ x }) => x)) - padding
    const right = Math.max(...vertices.map(({ x }) => x)) + padding
    const bottom = Math.min(...vertices.map(({ y }) => y)) - padding
    const top = Math.max(...vertices.map(({ y }) => y)) + padding
    const bounds = latLngBounds(
        CRS.EPSG3857.unproject(origin.add([left, bottom])),
        CRS.EPSG3857.unproject(origin.add([right, top])),
    )
    const paths = projected.map((polygon) => polygon.map((ring) =>
        `M${ring.map(({ x, y }) => `${x.toFixed(2)} ${(-y).toFixed(2)}`).join('L')}Z`,
    ).join(' '))
    return { bounds, viewBox: `${left} ${-top} ${right - left} ${top - bottom}`, paths, metresToMercator }
}

const geometries = new Map<string, (Polygon | MultiPolygon)[]>()
const collection: unknown = JSON.parse(perimeters)
if (collection && typeof collection === 'object' && 'features' in collection && Array.isArray(collection.features)) {
    for (const feature of collection.features as unknown[]) {
        if (!feature || typeof feature !== 'object' || !('properties' in feature) || !('geometry' in feature)) continue
        const properties = feature.properties
        const geometry = readPolygonGeometry(feature.geometry)
        if (!geometry || !properties || typeof properties !== 'object' || !('facility_id' in properties) ||
            typeof properties.facility_id !== 'string') continue
        const parts = geometries.get(properties.facility_id) ?? []
        parts.push(geometry)
        geometries.set(properties.facility_id, parts)
    }
}
const footprints = new Map(Array.from(geometries, ([id, polygons]) => [id, projectFootprint(polygons)]))

export type DevelopmentSiteFootprint = ReturnType<typeof projectFootprint>

export function developmentSiteFootprint(facilityId: string): DevelopmentSiteFootprint | undefined {
    return footprints.get(facilityId)
}
