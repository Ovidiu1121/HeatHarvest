import { lazy, Suspense } from 'react'
import { assistantVisible, useAssistant } from './useAssistantContext'

const AssistantUi = lazy(() => import('./AssistantUi'))

// With the kill switch on (or no backend support) none of the assistant's UI code is downloaded.
export default function AssistantUiLoader() {
    if (!assistantVisible(useAssistant())) return null
    return <Suspense fallback={null}><AssistantUi /></Suspense>
}
