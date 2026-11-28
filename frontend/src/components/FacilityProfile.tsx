import type { ReactNode } from 'react'
import { formatCoordinates, formatReportedEnergy, openStreetMapUrl, sourceLabel } from '../consumerMatching'
import type { Facility } from '../consumerMatching'

const LANDSAT_SOURCE = 'https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products'

function ExternalLink({ href, children }: { href: string, children: string }) {
    return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
}

type Props = {
    facility: Facility
    onOpenThermalEvidence: (facilityId: string) => void
    closeControl: ReactNode
}

// RH-47: profile of the selected pilot facility in the Explore side panel.
function FacilityProfile({ facility, onOpenThermalEvidence, closeControl }: Props) {
    const { operator, facilitySourceUrl, reported, satellite } = facility.profile
    const hasReportedFigures = reported.electricityMwhYear !== null || reported.heatMwhYear !== null
    const published = satellite.validObservations > 0
    const mapUrl = openStreetMapUrl(facility.position)
    const isLandsat = published && satellite.sensor?.toLowerCase().includes('landsat')

    return (
        <section className="facility-profile" aria-label={`Facility profile for ${facility.name}`}>
            {closeControl}
            <h3>{facility.name}</h3>
            <dl className="facility-profile-fields">
                <div>
                    <dt>Operator</dt>
                    <dd>{operator ?? 'Unavailable'}</dd>
                </div>
                <div>
                    <dt>Location</dt>
                    <dd>{formatCoordinates(facility.position)}</dd>
                </div>
                <div>
                    <dt>Sector and activity</dt>
                    <dd>{facility.sector ?? 'Unavailable'}</dd>
                </div>
            </dl>

            <h4>Reported energy information</h4>
            {hasReportedFigures ? (
                <>
                    <dl className="facility-profile-fields">
                        <div>
                            <dt>Reported electricity output</dt>
                            <dd>{formatReportedEnergy(reported.electricityMwhYear)}</dd>
                        </div>
                        <div>
                            <dt>Reported heat output</dt>
                            <dd>{formatReportedEnergy(reported.heatMwhYear)}</dd>
                        </div>
                        <div>
                            <dt>Reporting year</dt>
                            <dd>{reported.reportYear ?? 'Unavailable'}</dd>
                        </div>
                        <div>
                            <dt>Source</dt>
                            <dd>{reported.sourceUrl
                                ? <ExternalLink href={reported.sourceUrl}>{sourceLabel(reported.sourceUrl)}</ExternalLink>
                                : 'Source unavailable'}</dd>
                        </div>
                    </dl>
                    <p className="facility-profile-note">
                        Reported figures describe the facility's output. They are not verified recoverable waste heat.
                    </p>
                </>
            ) : (
                <p>No reported energy figures are available in the public data used by the pilot.</p>
            )}

            <h4>Satellite evidence</h4>
            <dl className="facility-profile-fields">
                <div>
                    <dt>Observation status</dt>
                    <dd>{published
                        ? `${satellite.validObservations.toLocaleString('en')} usable observations published`
                        : 'No published observations'}</dd>
                </div>
                {published && (
                    <>
                        <div>
                            <dt>Sensor</dt>
                            <dd>{satellite.sensor ?? 'Unavailable'}</dd>
                        </div>
                        <div>
                            <dt>Period</dt>
                            <dd>{satellite.startDate ?? 'Unknown'} — {satellite.endDate ?? 'Unknown'}</dd>
                        </div>
                        <div>
                            <dt>Data confidence</dt>
                            <dd>{satellite.dataConfidence ?? 'Unavailable'}</dd>
                        </div>
                    </>
                )}
            </dl>
            <button type="button" className="facility-profile-action" onClick={() => onOpenThermalEvidence(facility.id)}>
                See Thermal Evidence
            </button>

            <h4>Data limitations</h4>
            <ul className="facility-profile-limitations">
                <li>Satellite data shows land surface temperature anomalies, not recoverable heat or energy output.</li>
                <li>Missing values are shown as unavailable. They are not estimated.</li>
                {satellite.dataConfidence === 'low' && <li>Satellite data confidence for this facility is low.</li>}
                {!operator && <li>The operator is not available in the current data.</li>}
            </ul>
            {satellite.qualityNotes.length > 0 && (
                <details>
                    <summary>Analysis notes ({satellite.qualityNotes.length})</summary>
                    <ul>{satellite.qualityNotes.map((note, index) => <li key={index}>{note}</li>)}</ul>
                </details>
            )}

            <h4>Public sources</h4>
            <ul className="facility-profile-sources">
                {facilitySourceUrl && (
                    <li><ExternalLink href={facilitySourceUrl}>{`Facility identification (${sourceLabel(facilitySourceUrl)})`}</ExternalLink></li>
                )}
                {mapUrl && <li><ExternalLink href={mapUrl}>Location on OpenStreetMap</ExternalLink></li>}
                {reported.sourceUrl && (
                    <li><ExternalLink href={reported.sourceUrl}>{`Reported figures (${sourceLabel(reported.sourceUrl)})`}</ExternalLink></li>
                )}
                {isLandsat && (
                    <li><ExternalLink href={LANDSAT_SOURCE}>USGS Landsat Collection 2 Level 2</ExternalLink></li>
                )}
            </ul>
        </section>
    )
}

export default FacilityProfile
