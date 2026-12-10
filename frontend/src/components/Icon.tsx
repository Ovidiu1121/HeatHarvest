const paths = {
    brand: 'M2 15 9 11l3-7 5-2 M3 20l9-5 3-7 5-3 M9 22l7-4 3-7 3-2',
    map: 'm3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15',
    chart: 'M3 4v16h18 M6 15l4-5 4 3 6-8',
    table: 'M3 4h18v16H3z M3 9h18 M9 9v11 M3 14h18',
    pin: 'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z M14.5 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z',
    layers: 'm2 8 10-5 10 5-10 5z M3 12l9 4.5 9-4.5 M3 16l9 4.5 9-4.5',
    target: 'M3 12h4m10 0h4M12 3v4m0 10v4 M18.5 12a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0z',
    sliders: 'M3 7h6m4 0h8 M3 17h12m4 0h2 M9 4v6 M16 14v6',
    field: 'm3 9 10-5 8 5-10 6z M3 13l8 6 10-6',
    factory: 'M3 20V9l6 3V8l6 3V4h4l2 16z M7 16h2m3 0h2',
    close: 'm6 6 12 12 M18 6 6 18',
    arrow: 'm9 5 7 7-7 7',
    satellite: 'm9 9 6 6 3-3-6-6z M3 9l4-4 3 3-4 4z M12 18l4-4 3 3-4 4z M16 4c2 0 4 2 4 4',
    heat: 'M9 14V6a3 3 0 1 1 6 0v8a5 5 0 1 1-6 0z M12 8v9',
    clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M12 6v6l4 2',
    shield: 'm12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6z M8 12l3 3 5-6',
    assistant: 'M12 3l1.8 4.6L18.5 9l-4.7 1.6L12 15l-1.8-4.4L5.5 9l4.7-1.4z M18 15l.9 2.1 2.1.9-2.1.9L18 21l-.9-2.1-2.1-.9 2.1-.9z M5 16l.6 1.4L7 18l-1.4.6L5 20l-.6-1.4L3 18l1.4-.6z',
    send: 'M4 12 20 4l-4 16-4-7z M12 13l8-9',
    download: 'M12 4v11 M7 10l5 5 5-5 M5 20h14',
} as const

export default function Icon({ name }: { name: keyof typeof paths }) {
    return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={name === 'brand' ? 2.4 : 1.65}
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
}
