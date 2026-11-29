import { formatConsumerDistance } from '../consumerMatching'
import type { Facility } from '../consumerMatching'
import { SITE_TIER_LABELS } from '../developmentSites'
import type { DevelopmentSite } from '../developmentSites'
import Collapsible from './Collapsible'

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
    const current = p.current_visual_review
    const historical = p.historical_review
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
        <div className="facility-profile development-site-panel">
            <p className="site-tier">
                <span className={`row-badge ${p.status === 'priority' ? 'priority' : 'review'}`}>{p.status === 'priority' ? 'Priority' : 'Review'}</span>
                {SITE_TIER_LABELS[p.final_preliminary_tier]}
            </p>
            <dl className="development-site-facts">
                <dt>Area</dt><dd>{measure(p.area_ha, ' ha') ?? 'Unavailable'}</dd>
                <dt>Land use</dt><dd>{status(p.land_use)}</dd>
            </dl>
            <h4>Associated industrial facilities</h4>
            <p>Minimum polygon-to-facility-footprint distance. Associations describe geographic proximity.</p>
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
                                ) : <strong>{pair.facility_id}</strong>}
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
            <Collapsible title="Visual verification">
                <p>{status(p.visual_review_status)}</p>
                <h5>Recent visual observations</h5>
                {current ? (
                    <ul>
                        <li>Review date: {current.review_date ?? 'Unavailable'}</li>
                        <li>Sentinel-2: {status(current.sentinel2_status)}</li>
                        <li>ANAR F100: {status(current.anar_f100_status)} · Layer confirmation: {status(current.anar_f100_layer_confirmation)}</li>
                        <li>Exact parcel overlay: {current.anar_exact_polygon_overlay ? 'Recorded' : 'Unverified'} · Model coverage: {current.anar_model_coverage_confirmed ? 'Confirmed' : 'Unverified'}</li>
                    </ul>
                ) : <p>No recent visual observations recorded.</p>}
                <h5>Historical reference</h5>
                {historical ? (
                    <ul>
                        <li>Review date: {historical.review_date ?? 'Unavailable'}</li>
                        <li>Sentinel-2: {status(historical.sentinel2_status)} · ANAR F100: {status(historical.anar_f100_status)}</li>
                        <li>Geometry overlap (IoU): {measure(historical.geometry_iou_pct, '%') ?? 'Unavailable'}</li>
                    </ul>
                ) : <p>No historical reference recorded.</p>}
            </Collapsible>
            {p.review_reasons.length > 0 && (
                <Collapsible title="Review reasons">
                    <ul>{p.review_reasons.map((reason) => <li key={reason}>{status(reason)}</li>)}</ul>
                </Collapsible>
            )}
            <p className="site-caveat">Preliminary geographic opportunity. Legal, engineering and flood clearance are unassessed. Heat supply, demand and pipeline routing require separate assessment.</p>
        </div>
    )
}
