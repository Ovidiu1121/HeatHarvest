import { useEffect, useRef, useState } from 'react'
import Icon from '../components/Icon'
import type { Attachment } from './assistantContext'
import { actionPosition, attachmentFor, cleanSelectionText, selectionAllowed } from './selection'
import { useAssistant } from './useAssistantContext'

type Offer = { attachment: Attachment, top: number, left: number }

function elementOf(node: Node | null): Element | null {
    return node instanceof Element ? node : node?.parentElement ?? null
}

// A small "Ask AI Assistant" action next to text selected in the page. It never cancels selection or copy.
export default function SelectionAskButton() {
    const assistant = useAssistant()
    const [offer, setOffer] = useState<Offer | null>(null)
    const lastPointer = useRef<string>('mouse')
    const enabled = assistant?.status?.enabled === true
    const ask = assistant?.ask

    useEffect(() => {
        if (!enabled) return
        let timer: ReturnType<typeof setTimeout> | undefined
        const coarse = window.matchMedia?.('(pointer: coarse)').matches ?? false

        function evaluate() {
            const selection = window.getSelection()
            if (!selection || selection.isCollapsed || selection.rangeCount === 0) {
                setOffer(null)
                return
            }
            const text = cleanSelectionText(selection.toString())
            const range = selection.getRangeAt(0)
            const main = document.getElementById('main')
            const start = elementOf(range.startContainer)
            const end = elementOf(range.endContainer)
            if (!text || !selectionAllowed(start, end, main)) {
                setOffer(null)
                return
            }
            const rect = range.getBoundingClientRect()
            const position = actionPosition(rect, { width: window.innerWidth, height: window.innerHeight },
                coarse || lastPointer.current === 'touch')
            setOffer({ attachment: attachmentFor(text, elementOf(range.commonAncestorContainer)), ...position })
        }
        const later = () => {
            clearTimeout(timer)
            timer = setTimeout(evaluate, 0)
        }
        const onPointerUp = (event: PointerEvent) => {
            lastPointer.current = event.pointerType
            later()
        }
        const onKeyUp = (event: KeyboardEvent) => {
            if (event.key === 'Escape') setOffer(null)
            else if (event.shiftKey || event.key === 'Shift') later()
        }
        const onSelectionChange = () => {
            if (window.getSelection()?.isCollapsed) setOffer(null)
            else if (coarse) {
                clearTimeout(timer)
                timer = setTimeout(evaluate, 350)  // touch handles: wait for the selection to settle
            }
        }
        const hide = () => setOffer(null)
        document.addEventListener('pointerup', onPointerUp)
        document.addEventListener('keyup', onKeyUp)
        document.addEventListener('selectionchange', onSelectionChange)
        window.addEventListener('scroll', hide, true)
        window.addEventListener('resize', hide)
        return () => {
            clearTimeout(timer)
            document.removeEventListener('pointerup', onPointerUp)
            document.removeEventListener('keyup', onKeyUp)
            document.removeEventListener('selectionchange', onSelectionChange)
            window.removeEventListener('scroll', hide, true)
            window.removeEventListener('resize', hide)
        }
    }, [enabled])

    if (!enabled || !offer || !ask) return null
    return (
        <button
            type="button"
            className="assistant-selection-action"
            style={{ top: offer.top, left: offer.left }}
            // Keep the page selection while the button is pressed.
            onPointerDown={(event) => event.preventDefault()}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => {
                ask(offer.attachment)
                setOffer(null)
            }}
        >
            <Icon name="assistant" />Ask AI Assistant
        </button>
    )
}
