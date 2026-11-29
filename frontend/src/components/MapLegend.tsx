type Props = {
    items: { className: string, label: string }[]
}

// RH-51: the legend floats in the map's bottom-left corner and never blocks dragging the map.
function MapLegend({ items }: Props) {
    return (
        <ul className="opportunity-legend map-legend-overlay" aria-label="Map legend">
            {items.map((item) => <li key={item.className} className={item.className}>{item.label}</li>)}
        </ul>
    )
}

export default MapLegend
