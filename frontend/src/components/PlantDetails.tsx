import type { Facility } from '../consumerMatching'
import type { PlantTab } from '../exploreList'
import AuditFirms from './AuditFirms'
import RankingSummary from './ConsumerMatchPanel'
import { FacilityEvidenceSection, FacilityOverviewFields } from './FacilityProfile'
import QuickReportButton from './QuickReportButton'
import ReportDownload from './ReportDownload'
import Tabs from './Tabs'

type Props = {
    facility: Facility
    tab: PlantTab
    onTab: (tab: PlantTab) => void
    onOpenThermalEvidence: (facilityId: string) => void
    apiUrl: string
}

// RH-51: the plant's full profile, split into short tabs so the panel never gets long.
function PlantDetails({ facility, tab, onTab, onOpenThermalEvidence, apiUrl }: Props) {
    return (
        <Tabs
            label="Facility details sections"
            selected={tab}
            onSelect={(id) => onTab(id as PlantTab)}
            tabs={[
                {
                    id: 'overview',
                    label: 'Overview',
                    content: (
                        <>
                            <FacilityOverviewFields facility={facility} />
                            <RankingSummary facility={facility} />
                            <div className="facility-profile-actions">
                                <button type="button" className="facility-profile-action" onClick={() => onOpenThermalEvidence(facility.id)}>
                                    See Thermal Evidence
                                </button>
                                <QuickReportButton key={facility.id} facilityId={facility.id} apiUrl={apiUrl}
                                    hint="To include your own scenario, use the Report tab." />
                            </div>
                        </>
                    ),
                },
                { id: 'evidence', label: 'Evidence', content: <FacilityEvidenceSection facility={facility} /> },
                {
                    id: 'report', label: 'Report', content: (
                        <>
                            <ReportDownload key={facility.id} facilityId={facility.id} apiUrl={apiUrl} />
                            <AuditFirms apiUrl={apiUrl} />
                        </>
                    ),
                },
            ]}
        />
    )
}

export default PlantDetails
