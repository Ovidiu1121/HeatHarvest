import { Component } from 'react'
import type { ReactNode } from 'react'

// If the assistant UI ever throws, it disappears; the rest of HeatHarvest keeps working.
export default class AssistantBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
    state = { failed: false }

    static getDerivedStateFromError() {
        return { failed: true }
    }

    componentDidCatch(error: unknown) {
        console.warn('HeatHarvest Assistant was hidden after an error.', error)
    }

    render() {
        return this.state.failed ? null : this.props.children
    }
}
