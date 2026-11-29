// Present published notes in the interface while keeping the source records intact.
export function screeningNote(note: string): string {
    if (/No approved ECOSTRESS publication from RH-\d+/i.test(note)) {
        return 'ECOSTRESS observations are not yet available for this facility.'
    }
    return note
        .replace(/\s*\(RH-\d+\)/gi, '')
        .replace(/\b(?:from )?RH-\d+\s*/gi, '')
        .replace(/\bp99\b/gi, '99th percentile')
        .replace(/\s*;? observations after the shutdown are withheld here but kept in [\w.]+/i, '. Later observations are excluded')
        .replace(/Pilot facilities excluded from reference: \[([^\]]*)\]\.?/g,
            (_, ids: string) => ids.trim() ? 'Nearby pilot facilities were excluded from the reference area.' : '')
        .trim()
}
