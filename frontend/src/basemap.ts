// Explore map background. With an ArcGIS Location Platform API key (VITE_ARCGIS_API_KEY, privilege
// "Location services > Basemaps > Static basemap tiles") the map shows Esri World Imagery, so factory roofs,
// roads, fields and neighbourhoods are recognisable. Without a key, for example in local development,
// it falls back to the OpenStreetMap street tiles.
export type Basemap = { kind: 'imagery' | 'streets', url: string, attribution: string, className: string }

export const IMAGERY_TILE_URL = 'https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
export const STREETS_TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'

const external = 'target="_blank" rel="noopener noreferrer"'
// Esri requires "Powered by Esri" plus the service's data sources (its copyrightText) on the map.
// Check the World Imagery item's Acknowledgments now and then: the provider list can change.
export const IMAGERY_ATTRIBUTION = `Powered by <a href="https://www.esri.com" ${external}>Esri</a>`
    + ' | Sources: Esri, Vantor, Earthstar Geographics, and the GIS User Community'
export const STREETS_ATTRIBUTION = `&copy; <a href="https://www.openstreetmap.org/copyright" ${external}>OpenStreetMap</a> contributors`

export function resolveBasemap(apiKey: string | undefined): Basemap {
    const key = apiKey?.trim()
    if (!key) return { kind: 'streets', url: STREETS_TILE_URL, attribution: STREETS_ATTRIBUTION, className: 'basemap-streets' }
    return {
        kind: 'imagery',
        url: `${IMAGERY_TILE_URL}?token=${encodeURIComponent(key)}`,
        attribution: IMAGERY_ATTRIBUTION,
        className: 'basemap-imagery',
    }
}

// `?.` keeps this module loadable outside Vite (the Node unit tests), where import.meta.env does not exist.
export const BASEMAP = resolveBasemap(import.meta.env?.VITE_ARCGIS_API_KEY)
