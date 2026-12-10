import { lazy, Suspense, useState } from 'react'
import { useAssistant } from './useAssistantContext'

const AssistantPanel = lazy(() => import('./AssistantPanel'))

// The panel's code is fetched the first time someone opens it, so the main bundle does not grow.
export default function AssistantPanelLoader() {
    const open = useAssistant()?.open ?? false
    const [requested, setRequested] = useState(open)
    if (open && !requested) setRequested(true)
    if (!requested) return null
    return <Suspense fallback={null}><AssistantPanel /></Suspense>
}
