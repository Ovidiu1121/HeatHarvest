import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import Icon from '../components/Icon'
import { parseAnswer } from './answerFormat'
import type { Inline } from './answerFormat'
import type { AssistantError } from './assistantApi'
import { describeAttachment, describeContext, MAX_MESSAGE } from './assistantContext'
import { assistantVisible, PANEL_ID, useAssistant } from './useAssistantContext'
import type { ChatMessage } from './useAssistantContext'

const ERRORS: Record<AssistantError, string> = {
    unavailable: 'The assistant is not available right now.',
    rate_limited: 'Too many requests. Wait a minute, then try again.',
    timeout: 'The assistant took too long to answer.',
    network: 'Could not reach the assistant.',
    invalid: 'This question could not be sent. Try a shorter question.',
}

const SUGGESTIONS = [
    'What does this page show?',
    'What does the mean temperature contrast mean?',
    'Why is ECOSTRESS missing?',
]

function InlineText({ parts }: { parts: Inline[] }) {
    return <>{parts.map((part, index) => part.bold ? <strong key={index}>{part.text}</strong> : <span key={index}>{part.text}</span>)}</>
}

function Answer({ text }: { text: string }) {
    return (
        <>
            {parseAnswer(text).map((block, index) => {
                if (block.kind === 'paragraph') return <p key={index}><InlineText parts={block.parts} /></p>
                const List = block.ordered ? 'ol' : 'ul'
                return <List key={index}>{block.items.map((item, at) => <li key={at}><InlineText parts={item} /></li>)}</List>
            })}
        </>
    )
}

function Message({ message, onRetry, busy }: { message: ChatMessage, onRetry: (id: string) => void, busy: boolean }) {
    if (message.role === 'user') {
        return (
            <li className="assistant-message user">
                <span className="assistant-message-context">{message.contextLabel}</span>
                <p>{message.text}</p>
            </li>
        )
    }
    if (message.error) {
        return (
            <li className="assistant-message assistant error" role="alert">
                <p>{ERRORS[message.error]}</p>
                {message.retryOf && <button type="button" className="assistant-text-button" disabled={busy} onClick={() => onRetry(message.id)}>Retry</button>}
            </li>
        )
    }
    return (
        <li className={`assistant-message assistant ${message.status ?? ''}`}>
            {message.status === 'fallback' && <span className="assistant-badge">Summary from published data</span>}
            <Answer text={message.text} />
            {message.citations && message.citations.length > 0 && (
                <div className="assistant-sources">
                    <span>Sources</span>
                    <ul>
                        {message.citations.map((citation) => (
                            <li key={citation.id}>
                                {citation.url?.startsWith('https://')
                                    ? <a href={citation.url} target="_blank" rel="noreferrer noopener">{citation.title}</a>
                                    : citation.title}
                            </li>
                        ))}
                    </ul>
                </div>
            )}
        </li>
    )
}

export default function AssistantPanel() {
    const assistant = useAssistant()
    const [draft, setDraft] = useState('')
    const input = useRef<HTMLTextAreaElement>(null)
    const list = useRef<HTMLOListElement>(null)
    const open = assistant?.open ?? false
    const messageCount = assistant?.messages.length ?? 0
    const pending = assistant?.pending ?? false

    useEffect(() => {
        if (open) input.current?.focus()
    }, [open, assistant?.attachment])

    useEffect(() => {
        list.current?.lastElementChild?.scrollIntoView?.({ block: 'nearest' })
    }, [messageCount, pending])

    if (!assistant || !assistantVisible(assistant) || !open) return null
    const configured = assistant.status?.enabled === true
    const { attachment } = assistant

    function submit() {
        if (!draft.trim() || pending) return
        assistant!.send(draft)
        setDraft('')
    }

    function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            submit()
        }
    }

    return (
        <aside
            id={PANEL_ID}
            className="assistant-panel"
            role="dialog"
            aria-modal="false"
            aria-labelledby="assistant-title"
            onKeyDown={(event) => {
                if (event.key === 'Escape') {
                    event.stopPropagation()
                    assistant.setOpen(false)
                }
            }}
        >
            <header className="assistant-header">
                <h2 id="assistant-title"><Icon name="assistant" />HeatHarvest Assistant</h2>
                {messageCount > 0 && <button type="button" className="assistant-text-button" onClick={assistant.clear}>Clear</button>}
                <button type="button" className="assistant-close" aria-label="Close AI Assistant" onClick={() => assistant.setOpen(false)}>
                    <Icon name="close" />
                </button>
            </header>

            {!configured ? (
                <div className="assistant-empty" role="status">
                    <p><strong>The assistant is not configured.</strong></p>
                    <p>An administrator needs to add the provider settings on the backend. The rest of HeatHarvest works as usual.</p>
                </div>
            ) : (
                <>
                    <div className="assistant-context" aria-label="Context for the next question">
                        <span className="assistant-chip" data-testid="assistant-context-chip">{describeContext(assistant.context, attachment)}</span>
                        {attachment && (
                            <span className="assistant-chip attached">
                                <span data-testid="assistant-attachment">{describeAttachment(attachment)}</span>
                                <button type="button" aria-label="Remove attached selection" onClick={() => assistant.setAttachment(null)}>
                                    <Icon name="close" />
                                </button>
                            </span>
                        )}
                    </div>

                    <ol ref={list} className="assistant-messages" aria-live="polite" aria-busy={pending} aria-label="Conversation">
                        {messageCount === 0 && (
                            <li className="assistant-welcome">
                                <p>Ask about the data on this page: what a value means, where it comes from, or what is missing.</p>
                                <div className="assistant-suggestions">
                                    {SUGGESTIONS.map((suggestion) => (
                                        <button key={suggestion} type="button" onClick={() => assistant.send(suggestion)}>{suggestion}</button>
                                    ))}
                                </div>
                            </li>
                        )}
                        {assistant.messages.map((message) => (
                            <Message key={message.id} message={message} onRetry={assistant.retry} busy={pending} />
                        ))}
                        {pending && <li className="assistant-message assistant thinking" role="status">Thinking…</li>}
                    </ol>

                    <form className="assistant-compose" onSubmit={(event) => { event.preventDefault(); submit() }}>
                        <label htmlFor="assistant-input" className="visually-hidden">Ask the HeatHarvest Assistant</label>
                        <textarea
                            id="assistant-input"
                            ref={input}
                            rows={2}
                            maxLength={MAX_MESSAGE}
                            value={draft}
                            placeholder="Ask about this page…"
                            onChange={(event) => setDraft(event.target.value)}
                            onKeyDown={onKeyDown}
                        />
                        <button type="submit" className="assistant-send" aria-label="Send" disabled={!draft.trim() || pending}>
                            <Icon name="send" />
                        </button>
                    </form>
                </>
            )}
            <p className="assistant-footnote">Explains HeatHarvest data. Not engineering or investment advice.</p>
        </aside>
    )
}
