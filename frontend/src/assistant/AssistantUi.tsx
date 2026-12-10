import AssistantButton from './AssistantButton'
import AssistantPanelLoader from './AssistantPanelLoader'
import SelectionAskButton from './SelectionAskButton'

// Everything the user sees of the assistant. Loaded only once /assistant/status says it is available.
export default function AssistantUi() {
    return (
        <>
            <SelectionAskButton />
            <AssistantButton />
            <AssistantPanelLoader />
        </>
    )
}
