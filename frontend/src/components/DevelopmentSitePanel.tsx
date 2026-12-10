import { formatConsumerDistance } from '../consumerMatching'
import type { Facility } from '../consumerMatching'
import type { DevelopmentSite } from '../developmentSites'
import Collapsible from './Collapsible'
import { assistantAttributes } from '../assistant/selection'

type Props = {
    site: DevelopmentSite
    facilities: Facility[]
    onSelectFacility: (facilityId: string) => void
}

function status(code: string | null): string {
    return code?.replaceAll('_', ' ') ?? 'Unavailable'
}

function measure(value: number | null, unit: string): string | null {
    return value === null ? null : `${value.toLocaleString('en', { maximumFractionDigits: 3 })}${unit}`
}

function detail(...parts: (string | null)[]): string {
    return parts.filter(Boolean).join(' · ') || 'Unavailable'
}

// RH-51: rendered inside the Explore panel view, which supplies the title and the back button.
export default function DevelopmentSitePanel({ site, facilities, onSelectFacility }: Props) {
    const p = site.properties
    const s = p.screening
    const landCover = [
        s.worldcover_crop_pct === null ? null : `${measure(s.worldcover_crop_pct, '%')} crops`,
        s.worldcover_grass_pct === null ? null : `${measure(s.worldcover_grass_pct, '%')} grass`,
        s.worldcover_bare_pct === null ? null : `${measure(s.worldcover_bare_pct, '%')} bare`,
    ]
    const screenings = [
        ['Land cover', detail(`WorldCover: ${status(s.worldcover_status)}`, ...landCover, `Dynamic World: ${status(s.dynamic_world_status)}`)],
        ['Road accessibility', detail(status(s.road_status), measure(s.road_distance_m, ' m to eligible mapped road'), `Access: ${status(s.road_access_status)}`)],
        ['Terrain slope', detail(status(s.terrain_status), measure(s.mean_slope_deg, '° mean'), measure(s.area_at_or_below_5_deg_pct, '% at or below 5°'))],
        ['Protected area screening', detail(s.protected_areas_passed === null ? null : s.protected_areas_passed ? 'Passed preliminary overlap check' : 'Review required', measure(s.protected_area_overlap_ha, ' ha overlap'))],
        ['Flood screening', detail(measure(s.flood_return_period_years, '-year modelled event'), status(s.flood_status), s.flood_hazard_status ? status(s.flood_hazard_status) : null, measure(s.flood_nodata_pct, '% NoData'))],
        ['Mapped infrastructure', status(s.infrastructure_status)],
        ['Hydrography screening', status(s.hydrography_status)],
    ]

    return (
        <div className="facility-profile development-site-panel" {...assistantAttributes({ site: p.candidate_id, component: 'site' })}>
            <p className="site-tier">
                <span className={`row-badge ${p.status === 'priority' ? 'priority' : 'review'}`}>{p.status === 'priority' ? 'Priority' : 'Review'}</span>
                Preliminary screening
            </p>
            <dl className="development-site-facts">
                <dt>Area</dt><dd>{measure(p.area_ha, ' ha') ?? 'Unavailable'}</dd>
                <dt>Land use</dt><dd>{status(p.land_use)}</dd>
            </dl>
            <h3>Associated industrial facilities</h3>

            {p.associations === null && <p>Facility associations are unavailable.</p>}
            {p.associations?.length === 0 && <p>No facility associations were recorded within the published pilot radius.</p>}
            {!!p.associations?.length && (
                <ul className="heat-source-list">
                    {p.associations.map((pair) => {
                        const facility = facilities.find((item) => item.id === pair.facility_id)
                        return (
                            <li key={pair.facility_id}>
                                {facility ? (
                                    <button type="button" className="heat-source-select" onClick={() => onSelectFacility(facility.id)}>
                                        {facility.name}
                                    </button>
                                ) : <strong>Facility name unavailable</strong>}
                                <span>{formatConsumerDistance(pair.distance_km)}</span>
                            </li>
                        )
                    })}
                </ul>
            )}
            <Collapsible title="Automated screening">
                <dl className="development-site-facts">
                    {screenings.map(([label, value]) => (
                        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
                    ))}
                </dl>
                <p>Electrical infrastructure screening is not automated.</p>
            </Collapsible>
            {p.review_reasons.length > 0 && (
                <Collapsible title="Review reasons">
                    <ul>{p.review_reasons.map((reason) => <li key={reason}>{status(reason)}</li>)}</ul>
                </Collapsible>
            )}
            <p className="site-caveat">Availability, flood risk and buildability need local verification.</p>
        </div>
    )
}
