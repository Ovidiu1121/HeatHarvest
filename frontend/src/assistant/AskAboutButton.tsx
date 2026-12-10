import Icon from '../components/Icon'
import type { Attachment } from './assistantContext'
import { assistantVisible, useAssistant } from './useAssistantContext'

// "Ask about this" on a metric card or a comparison row. Renders nothing while the assistant is off.
export default function AskAboutButton({ label, attachment }: { label: string, attachment: Attachment }) {
    const assistant = useAssistant()
    if (!assistant || !assistantVisible(assistant)) return null
    return (
        <button
            type="button"
            className="assistant-ask"
            aria-label={`Ask AI Assistant about ${label}`}
            title="Ask about this"
            onClick={(event) => {
                event.stopPropagation()  // a comparison row opens the map when clicked
                assistant.ask({ ...attachment, label: attachment.label ?? label })
            }}
        >
            <Icon name="assistant" />
        </button>
    )
}
