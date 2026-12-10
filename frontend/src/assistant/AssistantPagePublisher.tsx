import type { Page } from '../urlState'
import { assistantPage } from './assistantContext'
import { useAssistantContext } from './useAssistantContext'

// The App-level slice: the open page, and the shared facility on pages that show one facility.
export default function AssistantPagePublisher({ page, facilityId }: { page: Page, facilityId: string }) {
    const id = assistantPage(page)
    useAssistantContext('app', { page: id, facility_id: id === 'compare' ? null : facilityId || null }, { priority: 0 })
    return null
}
