import { GeoJSON } from 'react-leaflet'
import type { DevelopmentSite } from '../developmentSites'

type Props = {
    sites: DevelopmentSite[]
    selectedId?: string
    // RH-51: a site hovered in the results list.
    highlightedId?: string
    onSelect: (id: string) => void
}

export default function DevelopmentSiteLayer({ sites, selectedId, highlightedId, onSelect }: Props) {
    return sites.map((site) => {
        const { candidate_id: id, status } = site.properties
        const selected = id === selectedId
        const highlighted = id === highlightedId
        const priority = status === 'priority'
        return (
            <GeoJSON
                key={id}
                data={site}
                bubblingMouseEvents={false}
                eventHandlers={{ click: () => onSelect(id) }}
                style={{
                    className: `development-site development-site-${status}`,
                    color: selected || highlighted ? '#ffffff' : priority ? '#143c73' : '#77410c',
                    fillColor: priority ? '#6aa7ff' : '#ffca70',
                    fillOpacity: selected || highlighted ? 0.75 : 0.5,
                    // Leaflet keeps a path's class once drawn, so the list highlight is a thicker outline.
                    weight: highlighted ? 4 : selected ? 3 : 2,
                    dashArray: priority ? undefined : '5 4',
                }}
            />
        )
    })
}
