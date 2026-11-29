import FilterPopover from './FilterPopover'
import { SEARCH_RADIUS_KM } from '../consumerMatching'
import {
    activeFilterCount,
    DEFAULT_FILTERS,
    formatCategoryChip,
    formatCertaintyChip,
    formatRadius,
    isDefaultFilters,
    MIN_RADIUS_KM,
    RADIUS_STEP_KM,
    toggleValue,
} from '../consumerFilters'
import type { CertaintyValue, ConsumerFilters, FilterOption } from '../consumerFilters'

type Props = {
    filters: ConsumerFilters
    onChange: (filters: ConsumerFilters) => void
    // Every value in the inventory; counts are for the current search area (missing = 0).
    categories: string[]
    certainties: string[]
    counts: { categories: FilterOption[], certainties: FilterOption[] } | null
    // The radius only applies around a selected facility.
    showRadius: boolean
    radiusLabel?: string
    radiusHint?: string
    resultText: string | null
}

function countOf(options: FilterOption[] | undefined, value: string): number | null {
    if (!options) return null
    return options.find((option) => option.value === value)?.count ?? 0
}

function Chip({ label, count, pressed, onToggle }: { label: string, count: number | null, pressed: boolean, onToggle: () => void }) {
    return (
        <button
            type="button"
            className={`filter-chip${count === 0 ? ' empty' : ''}`}
            aria-pressed={pressed}
            onClick={onToggle}
        >
            {label}
            {count !== null && <span className="filter-chip-count">{count}</span>}
        </button>
    )
}

function ConsumerFilterBar({ filters, onChange, categories, certainties, counts, showRadius, radiusLabel = 'Search radius', radiusHint, resultText }: Props) {
    return (
        <section className="consumer-filters" aria-label="Consumer filters">
            <fieldset>
                <legend>Category</legend>
                <div className="filter-chips">
                    {categories.map((category) => (
                        <Chip
                            key={category}
                            label={formatCategoryChip(category)}
                            count={countOf(counts?.categories, category)}
                            pressed={!filters.hiddenCategories.includes(category)}
                            onToggle={() => onChange({ ...filters, hiddenCategories: toggleValue(filters.hiddenCategories, category) })}
                        />
                    ))}
                </div>
            </fieldset>

            <fieldset>
                <legend>Verification</legend>
                <div className="filter-chips">
                    {certainties.map((certainty) => (
                        <Chip
                            key={certainty}
                            label={formatCertaintyChip(certainty)}
                            count={countOf(counts?.certainties, certainty)}
                            pressed={!filters.hiddenCertainties.includes(certainty as CertaintyValue)}
                            onToggle={() => onChange({
                                ...filters,
                                hiddenCertainties: toggleValue(filters.hiddenCertainties, certainty as CertaintyValue),
                            })}
                        />
                    ))}
                </div>
                <p className="filter-hint">
                    Verified means a public source confirms the site location. It does not confirm heat demand.
                </p>
            </fieldset>

            {showRadius && (
                <div className="filter-radius">
                    <label htmlFor="consumer-radius">{radiusLabel}: <strong>{formatRadius(filters.radiusKm)}</strong></label>
                    <input
                        id="consumer-radius"
                        type="range"
                        min={MIN_RADIUS_KM}
                        max={SEARCH_RADIUS_KM}
                        step={RADIUS_STEP_KM}
                        value={filters.radiusKm}
                        onChange={(event) => onChange({ ...filters, radiusKm: Number(event.target.value) })}
                    />
                    <p className="filter-hint">{radiusHint ?? `The ranking score always uses the full ${SEARCH_RADIUS_KM} km.`}</p>
                </div>
            )}

            <div className="filter-footer">
                {resultText && <p role="status">{resultText}</p>}
                <button
                    type="button"
                    className="filter-reset"
                    disabled={isDefaultFilters(filters)}
                    onClick={() => onChange(DEFAULT_FILTERS)}
                >
                    Reset filters
                </button>
            </div>
        </section>
    )
}

// The consumer filters behind a compact button (shared popover, RH-51).
export function ConsumerFilterMenu({ menuLabel = 'Filters', ...props }: Props & { menuLabel?: string }) {
    return (
        <FilterPopover label={menuLabel} activeCount={activeFilterCount(props.filters)}
            onReset={() => props.onChange(DEFAULT_FILTERS)}>
            <ConsumerFilterBar {...props} />
        </FilterPopover>
    )
}

export default ConsumerFilterBar
