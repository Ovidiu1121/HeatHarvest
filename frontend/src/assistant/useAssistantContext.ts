import { createContext, useContext, useEffect } from 'react'
import type { AssistantStatus, Citation, AssistantError } from './assistantApi'
import type { AssistantPage, Attachment, ContextSlice, MergedContext } from './assistantContext'

export type ChatMessage = {
    id: string
    role: 'user' | 'assistant'
    text: string
    // The context the question was asked with; later context changes never rewrite it.
    contextLabel: string
    status?: 'ok' | 'fallback' | 'refused'
    citations?: Citation[]
    error?: AssistantError
    // For a failed answer: the question to send again.
    retryOf?: string
}

export type AssistantApi = {
    status: AssistantStatus | null
    open: boolean
    setOpen: (open: boolean) => void
    messages: ChatMessage[]
    pending: boolean
    context: MergedContext
    attachment: Attachment | null
    setAttachment: (attachment: Attachment | null) => void
    // Open the panel with something attached, for the selection action and the "Ask about this" buttons.
    ask: (attachment: Attachment) => void
    send: (text: string) => void
    retry: (messageId: string) => void
    clear: () => void
    register: (key: string, entry: { scope?: AssistantPage, priority: number, slice: ContextSlice } | null) => void
}

export const AssistantContext = createContext<AssistantApi | null>(null)
export const PANEL_ID = 'heatharvest-assistant'

// Shown when the assistant is on, or switched on but not configured yet (the panel explains that).
// With the kill switch (ASSISTANT_ENABLED=false) or no backend support, nothing is rendered.
export function assistantVisible(assistant: AssistantApi | null): boolean {
    return assistant?.status?.enabled === true || assistant?.status?.reason === 'not_configured'
}

export function useAssistant(): AssistantApi | null {
    return useContext(AssistantContext)
}

// Publish a context slice while the component is mounted. Pass null to publish nothing.
// Works without a provider (unit-rendered components, or the assistant failed and was removed).
export function useAssistantContext(key: string, slice: ContextSlice | null,
    options: { scope?: AssistantPage, priority?: number } = {}): void {
    const assistant = useContext(AssistantContext)
    const register = assistant?.register
    const serialized = slice === null ? null : JSON.stringify(slice)
    const { scope, priority = 1 } = options
    useEffect(() => {
        if (!register) return
        register(key, serialized === null ? null : { scope, priority, slice: JSON.parse(serialized) as ContextSlice })
        return () => register(key, null)
    }, [register, key, serialized, scope, priority])
}
