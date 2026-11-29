// Test helper, loaded through Vite together with the components under test,
// so components that use hooks and the renderer share one copy of React.
import { createElement } from 'react'
import type { ComponentType, ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

export function render<P extends object>(component: ComponentType<P>, props: P, ...children: ReactNode[]): string {
    return renderToStaticMarkup(createElement(component, props, ...children))
}
