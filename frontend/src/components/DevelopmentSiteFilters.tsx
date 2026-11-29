import { formatDevelopmentSiteRadius, SITE_RADIUS_STEP_KM } from '../developmentSites'
import type { DevelopmentSites, SiteFilters } from '../developmentSites'

type Props = {
    filters: SiteFilters
    onChange: (filters: SiteFilters) => void
    scoped: boolean
    radiusKm: number
    maximumRadius: number
    counts: DevelopmentSites['counts'] | undefined
    areaError: string | null
}

export default function DevelopmentSiteFilters({ filters, onChange, scoped, radiusKm, maximumRadius, counts, areaError }: Props) {
    const radiusText = formatDevelopmentSiteRadius(radiusKm)
    return (
        <fieldset className="site-filters">
            <legend>Development site filters</legend>
            <div className="site-filter-inputs">
                <label>
                    Development site screening
                    <select value={filters.screening} onChange={(event) => {
                        const screening = event.target.value
                        if (screening === 'priority' || screening === 'review' || screening === 'both') {
                            onChange({ ...filters, screening })
                        }
                    }}>
                        <option value="priority">Preliminary priority{counts ? ` (${counts.priority})` : ''}</option>
                        <option value="review">Additional review{counts ? ` (${counts.review})` : ''}</option>
                        <option value="both">Priority and additional review</option>
                    </select>
                </label>
                <label>
                    Minimum area (ha)
                    <input type="number" min="0" step="any" value={filters.minArea}
                        aria-invalid={!!areaError} aria-describedby={areaError ? 'site-area-error' : undefined} onChange={(event) => onChange({ ...filters, minArea: event.target.value })} />
                </label>
                <label>
                    Maximum area (ha)
                    <input type="number" min="0" step="any" value={filters.maxArea}
                        aria-invalid={!!areaError} aria-describedby={areaError ? 'site-area-error' : undefined} onChange={(event) => onChange({ ...filters, maxArea: event.target.value })} />
                </label>
                {scoped && (
                    <label className="site-radius-control" title="Minimum polygon-to-facility-footprint distance">
                        <span>Development site radius</span>
                        <span className="site-radius-value" aria-hidden="true">{radiusText}</span>
                        <input type="range" min={Math.min(0.5, maximumRadius)} max={maximumRadius} step={SITE_RADIUS_STEP_KM}
                            value={radiusKm} aria-valuetext={radiusText}
                            onChange={(event) => onChange({ ...filters, radiusKm: event.currentTarget.valueAsNumber })} />
                    </label>
                )}
            </div>
            {areaError && <p id="site-area-error" role="alert">{areaError}</p>}
        </fieldset>
    )
}
