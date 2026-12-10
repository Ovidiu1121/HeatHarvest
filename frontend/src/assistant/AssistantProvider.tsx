import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { fetchAssistantStatus, newRequestId, sendAssistantMessage } from './assistantApi'
import type { AssistantStatus } from './assistantApi'
import { buildRequest, describeAttachment, describeContext, isCurrentResponse, mergeSlices } from './assistantContext'
import type { Attachment, HistoryTurn, MergedContext, RegisteredSlice } from './assistantContext'
import { AssistantContext } from './useAssistantContext'
import type { AssistantApi, ChatMessage } from './useAssistantContext'

type Snapshot = { context: MergedContext, attachment: Attachment | null, label: string }

export default function AssistantProvider({ apiUrl, children }: { apiUrl: string, children: ReactNode }) {
    const [status, setStatus] = useState<AssistantStatus | null>(null)
    const [open, setOpen] = useState(false)
    const [messages, setMessages] = useState<ChatMessage[]>([])
    const [pending, setPending] = useState(false)
    const [attachment, setAttachment] = useState<Attachment | null>(null)
    const [slices, setSlices] = useState<Record<string, RegisteredSlice>>({})
    const latestRequest = useRef<string | null>(null)
    const inFlight = useRef<AbortController | null>(null)
    // Questions by message id, so Retry sends exactly what was asked, with the context it was asked in.
    const asked = useRef(new Map<string, { text: string, snapshot: Snapshot }>())

    useEffect(() => {
        const controller = new AbortController()
        fetchAssistantStatus(apiUrl, controller.signal).then((result) => {
            if (!controller.signal.aborted) setStatus(result)
        })
        return () => controller.abort()
    }, [apiUrl])

    useEffect(() => () => inFlight.current?.abort(), [])

    const register = useCallback<AssistantApi['register']>((key, entry) => {
        setSlices((current) => {
            if (entry === null) {
                if (!(key in current)) return current
                const next = { ...current }
                delete next[key]
                return next
            }
            return { ...current, [key]: { key, ...entry } }
        })
    }, [])

    const context = useMemo(() => mergeSlices(Object.values(slices)), [slices])
    const messagesRef = useRef(messages)
    useEffect(() => { messagesRef.current = messages }, [messages])

    const request = useCallback(async (questionId: string, text: string, snapshot: Snapshot, history: HistoryTurn[]) => {
        inFlight.current?.abort()
        const controller = new AbortController()
        inFlight.current = controller
        const requestId = newRequestId()
        latestRequest.current = requestId
        setPending(true)
        const payload = buildRequest({ requestId, message: text, history, context: snapshot.context, attachment: snapshot.attachment })
        const result = await sendAssistantMessage(apiUrl, payload, controller.signal)
        if (result.kind === 'aborted' || !isCurrentResponse(requestId, latestRequest.current)) return
        latestRequest.current = null
        inFlight.current = null
        setPending(false)
        const id = newRequestId()
        if (result.kind === 'ok') {
            const { response } = result
            setMessages((current) => [...current, {
                id, role: 'assistant', text: response.answer, contextLabel: response.context_echo || snapshot.label,
                status: response.status, citations: response.citations,
            }])
        } else {
            setMessages((current) => [...current, {
                id, role: 'assistant', text: '', contextLabel: snapshot.label, error: result.error, retryOf: questionId,
            }])
        }
    }, [apiUrl])

    const historyFrom = (list: ChatMessage[]): HistoryTurn[] =>
        list.filter((message) => !message.error && message.text).map((message) => ({ role: message.role, content: message.text }))

    const send = useCallback((raw: string) => {
        const text = raw.trim()
        if (!text || pending || status?.enabled !== true) return
        const snapshot: Snapshot = {
            context,
            attachment,
            label: describeContext(context, attachment) + (attachment ? ` · ${describeAttachment(attachment)}` : ''),
        }
        const id = newRequestId()
        asked.current.set(id, { text, snapshot })
        const history = historyFrom(messagesRef.current)
        setMessages((current) => [...current, { id, role: 'user', text, contextLabel: snapshot.label }])
        setAttachment(null)
        void request(id, text, snapshot, history)
    }, [attachment, context, pending, request, status])

    const retry = useCallback((messageId: string) => {
        const questionId = messagesRef.current.find((message) => message.id === messageId)?.retryOf
        const question = questionId ? asked.current.get(questionId) : undefined
        if (!questionId || !question || pending) return
        const remaining = messagesRef.current.filter((message) => message.id !== messageId)
        setMessages(remaining)
        const index = remaining.findIndex((message) => message.id === questionId)
        void request(questionId, question.text, question.snapshot, historyFrom(remaining.slice(0, index)))
    }, [pending, request])

    const clear = useCallback(() => {
        inFlight.current?.abort()
        inFlight.current = null
        latestRequest.current = null
        asked.current.clear()
        setPending(false)
        setMessages([])
        setAttachment(null)
    }, [])

    const ask = useCallback((next: Attachment) => {
        setAttachment(next)
        setOpen(true)
    }, [])

    const api = useMemo<AssistantApi>(() => ({
        status, open, setOpen, messages, pending, context, attachment, setAttachment, ask, send, retry, clear, register,
    }), [status, open, messages, pending, context, attachment, ask, send, retry, clear, register])

    return <AssistantContext.Provider value={api}>{children}</AssistantContext.Provider>
}
