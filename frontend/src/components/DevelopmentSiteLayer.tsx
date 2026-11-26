import { GeoJSON } from 'react-leaflet'
import type { DevelopmentSite } from '../developmentSites'

type Props = {
    sites: DevelopmentSite[]
    selectedId?: string
    onSelect: (id: string) => void
}

export default function DevelopmentSiteLayer({ sites, selectedId, onSelect }: Props) {
    return sites.map((site) => {
        const { candidate_id: id, status } = site.properties
        const selected = id === selectedId
        const priority = status === 'priority'
        return (
            <GeoJSON
                key={id}
                data={site}
                bubblingMouseEvents={false}
                eventHandlers={{ click: () => onSelect(id) }}
                style={{
                    className: `development-site development-site-${status}`,
                    color: selected ? '#ffffff' : priority ? '#143c73' : '#77410c',
                    fillColor: priority ? '#6aa7ff' : '#ffca70',
                    fillOpacity: selected ? 0.75 : 0.5,
                    weight: selected ? 3 : 2,
                    dashArray: priority ? undefined : '5 4',
                }}
            />
        )
    })
}
