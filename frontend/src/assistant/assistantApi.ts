// Calls to /assistant. The browser never holds a provider key; it only sends ids and the user's text.
import type { AssistantRequest } from './assistantContext'

// Covers two model calls (an answer and one corrected retry) at the backend's 40 s default each.
export const CLIENT_TIMEOUT_MS = 90_000

export type AssistantStatus = { enabled: boolean, reason: 'disabled' | 'not_configured' | null }
export type Citation = { id: string, title: string, url: string | null }
export type AssistantResponse = {
    request_id: string
    status: 'ok' | 'fallback' | 'refused'
    answer: string
    citations: Citation[]
    facts_used: string[]
    context_echo: string
}
export type AssistantError = 'unavailable' | 'rate_limited' | 'timeout' | 'invalid' | 'network'
export type SendResult = { kind: 'ok', response: AssistantResponse } | { kind: 'error', error: AssistantError } | { kind: 'aborted' }

export async function fetchAssistantStatus(apiUrl: string, signal?: AbortSignal): Promise<AssistantStatus | null> {
    try {
        const response = await fetch(`${apiUrl}/assistant/status`, { signal })
        if (!response.ok) return null
        const data = await response.json() as AssistantStatus
        return typeof data?.enabled === 'boolean' ? data : null
    } catch {
        return null
    }
}

export function errorFor(status: number): AssistantError {
    if (status === 429) return 'rate_limited'
    if (status === 504) return 'timeout'
    if (status === 422 || status === 413) return 'invalid'
    return 'unavailable'
}

export async function sendAssistantMessage(apiUrl: string, request: AssistantRequest, signal: AbortSignal,
    timeoutMs = CLIENT_TIMEOUT_MS): Promise<SendResult> {
    const timeout = new AbortController()
    const timer = setTimeout(() => timeout.abort(), timeoutMs)
    const abort = () => timeout.abort()
    signal.addEventListener('abort', abort)
    try {
        const response = await fetch(`${apiUrl}/assistant/messages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(request),
            signal: timeout.signal,
        })
        if (!response.ok) return { kind: 'error', error: errorFor(response.status) }
        const data = await response.json() as AssistantResponse
        if (typeof data?.answer !== 'string' || data.request_id !== request.request_id) {
            return { kind: 'error', error: 'unavailable' }
        }
        return { kind: 'ok', response: { ...data, citations: Array.isArray(data.citations) ? data.citations : [] } }
    } catch {
        if (signal.aborted) return { kind: 'aborted' }
        return { kind: 'error', error: timeout.signal.aborted ? 'timeout' : 'network' }
    } finally {
        clearTimeout(timer)
        signal.removeEventListener('abort', abort)
    }
}

export function newRequestId(): string {
    return globalThis.crypto?.randomUUID?.() ?? `req-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}
