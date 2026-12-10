import { useEffect, useRef, useState } from 'react'
import Icon from '../components/Icon'
import { FAB_OBSTACLES, liftToAvoid } from './selection'
import { assistantVisible, PANEL_ID, useAssistant } from './useAssistantContext'

export default function AssistantButton() {
    const assistant = useAssistant()
    const button = useRef<HTMLButtonElement>(null)
    const wasOpen = useRef(false)
    const [lift, setLift] = useState(0)
    const liftRef = useRef(0)
    const open = assistant?.open ?? false
    const visible = assistantVisible(assistant)

    // Focus returns here when the panel closes.
    useEffect(() => {
        if (wasOpen.current && !open) button.current?.focus()
        wasOpen.current = open
    }, [open])

    // Keep clear of the map attribution, zoom controls and legend while the page scrolls.
    useEffect(() => {
        if (!visible) return
        let frame = 0
        const measure = () => {
            cancelAnimationFrame(frame)
            frame = requestAnimationFrame(() => {
                const element = button.current
                if (!element || element.hidden) return
                const rect = element.getBoundingClientRect()
                const base = { left: rect.left, right: rect.right, top: rect.top + liftRef.current, bottom: rect.bottom + liftRef.current }
                const obstacles = Array.from(document.querySelectorAll(FAB_OBSTACLES), (node) => node.getBoundingClientRect())
                const next = liftToAvoid(base, obstacles)
                if (next !== liftRef.current) {
                    liftRef.current = next
                    setLift(next)
                }
            })
        }
        measure()
        window.addEventListener('scroll', measure, { capture: true, passive: true })
        window.addEventListener('resize', measure)
        document.addEventListener('click', measure)
        return () => {
            cancelAnimationFrame(frame)
            window.removeEventListener('scroll', measure, { capture: true })
            window.removeEventListener('resize', measure)
            document.removeEventListener('click', measure)
        }
    }, [visible, open])

    if (!assistant || !visible) return null
    return (
        <button
            ref={button}
            type="button"
            className="assistant-fab"
            aria-label="Open AI Assistant"
            aria-expanded={open}
            aria-controls={PANEL_ID}
            hidden={open}
            style={lift ? { transform: `translateY(-${lift}px)` } : undefined}
            onClick={() => assistant.setOpen(true)}
        >
            <Icon name="assistant" />
        </button>
    )
}
