// Shareable links: the address keeps the open page and the selected facility,
// for example ?page=analysis&facility=plo_001. The plain address is the Explore page.
export type Page = 'Explore' | 'Opportunity Analysis' | 'Compare & Audit'
export type UrlState = { page: Page, facilityId: string }

const PAGE_SLUGS: Record<Page, string> = { Explore: 'explore', 'Opportunity Analysis': 'analysis', 'Compare & Audit': 'compare' }
// Facility ids look like plo_001. Anything else in a link is ignored.
const FACILITY_ID = /^[A-Za-z0-9_-]{1,64}$/

export function readUrlState(search: string): UrlState {
    const params = new URLSearchParams(search)
    const slug = params.get('page')
    const page = (Object.keys(PAGE_SLUGS) as Page[]).find((name) => PAGE_SLUGS[name] === slug) ?? 'Explore'
    const facility = params.get('facility') ?? ''
    return { page, facilityId: FACILITY_ID.test(facility) ? facility : '' }
}

export function writeUrlState({ page, facilityId }: UrlState): string {
    const params = new URLSearchParams()
    if (page !== 'Explore') params.set('page', PAGE_SLUGS[page])
    if (facilityId) params.set('facility', facilityId)
    const query = params.toString()
    return query ? `?${query}` : ''
}
