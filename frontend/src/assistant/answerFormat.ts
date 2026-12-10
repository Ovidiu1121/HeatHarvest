// Model answers are shown as plain text with a tiny safe subset: paragraphs, bullet or numbered lists and
// **bold**. Nothing is ever inserted as HTML.
export type Inline = { text: string, bold: boolean }
export type Block =
    | { kind: 'paragraph', parts: Inline[] }
    | { kind: 'list', ordered: boolean, items: Inline[][] }

export function parseInline(text: string): Inline[] {
    const parts: Inline[] = []
    const pattern = /\*\*([^*]+)\*\*/g
    let last = 0
    for (const match of text.matchAll(pattern)) {
        if (match.index > last) parts.push({ text: text.slice(last, match.index), bold: false })
        parts.push({ text: match[1], bold: true })
        last = match.index + match[0].length
    }
    if (last < text.length) parts.push({ text: text.slice(last), bold: false })
    return parts
}

export function parseAnswer(answer: string): Block[] {
    const blocks: Block[] = []
    let paragraph: string[] = []
    const flush = () => {
        if (paragraph.length) blocks.push({ kind: 'paragraph', parts: parseInline(paragraph.join(' ')) })
        paragraph = []
    }
    for (const raw of answer.replace(/\r\n/g, '\n').split('\n')) {
        const line = raw.trim()
        const bullet = /^[-*•]\s+(.*)$/.exec(line)
        const numbered = /^\d{1,2}[.)]\s+(.*)$/.exec(line)
        const item = bullet ?? numbered
        if (item) {
            flush()
            const ordered = numbered !== null
            const previous = blocks.at(-1)
            if (previous?.kind === 'list' && previous.ordered === ordered) previous.items.push(parseInline(item[1]))
            else blocks.push({ kind: 'list', ordered, items: [parseInline(item[1])] })
        } else if (line === '') {
            flush()
        } else {
            paragraph.push(line)
        }
    }
    flush()
    return blocks
}
