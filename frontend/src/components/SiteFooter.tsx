import type { Attribution } from '../developmentSites'
import './SiteFooter.css'

type Props = {
    // Published with the development-site screening; empty until the sites layer has loaded.
    siteSources: Attribution[]
}

const external = { target: '_blank', rel: 'noopener noreferrer' } as const

// Credits and screening limits that the data licences require, kept out of the way at the bottom of the page.
function SiteFooter({ siteSources }: Props) {
    return (
        <footer className="site-footer">
            <details className="site-footer-details">
                <summary>Data sources &amp; credits</summary>
                <div className="site-footer-body">
                    <section aria-labelledby="footer-screening">
                        <h2 id="footer-screening">Map and site screening</h2>
                        <p>Parcel distances use the nearest facility footprint. Consumer and map-point searches use straight-line distances. Pipeline routes, heat supply and demand require separate studies.</p>
                        <p>Screening does not establish land availability, road access, flood clearance or buildability. The shaded search area is approximate.</p>
                        {siteSources.length > 0 && (
                            <ul>{siteSources.map((source) => (
                                <li key={source.url}><a href={source.url} {...external}>{source.name}</a></li>
                            ))}</ul>
                        )}
                    </section>
                    <section aria-labelledby="footer-imagery">
                        <h2 id="footer-imagery">Illustrative 3D model</h2>
                        <p>Contains modified Copernicus Sentinel data 2024. The pilot and foothills imagery use a <a href="https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_35TMK_20240812_0_L2A" {...external}>Sentinel-2B scene from 12 August 2024</a>. City blocks and local relief are illustrative.</p>
                        <p>National relief uses <a href="https://registry.opendata.aws/terrain-tiles/" {...external}>Mapzen/Tilezen Terrain Tiles</a> at zoom 6. Land elevation is from <a href="https://www.usgs.gov/coastal-changes-and-impacts/gmted2010" {...external}>GMTED2010, courtesy of the U.S. Geological Survey and National Geospatial-Intelligence Agency</a>. Ocean elevations in the source tiles are from <a href="https://www.ncei.noaa.gov/products/etopo-global-relief-model" {...external}>ETOPO1, NOAA National Geophysical Data Center (now NCEI)</a>.</p>
                        <p>Boundaries are generalized from <a href="https://www.naturalearthdata.com/" {...external}>Natural Earth</a> 1:50m Admin 0 Countries. The globe uses recolored <a href="https://svs.gsfc.nasa.gov/2915/" {...external}>Blue Marble imagery</a> from NASA/Goddard Space Flight Center Scientific Visualization Studio, with Blue Marble data courtesy of Reto Stöckli (NASA/GSFC) and NASA’s Earth Observatory.</p>
                    </section>
                </div>
            </details>
        </footer>
    )
}

export default SiteFooter
