// Shared by the Report tab and the quick "Download PDF report" buttons.
export async function downloadOpportunityReport(apiUrl: string, facilityId: string, body: object,
    signal: AbortSignal): Promise<void> {
    const response = await fetch(`${apiUrl}/facilities/${encodeURIComponent(facilityId)}/opportunity-report`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal,
    })
    if (response.status === 422) throw new Error('Check the scenario assumptions and try again.')
    if (response.status === 404) throw new Error('This facility is unavailable for report export.')
    if (!response.ok || !response.headers.get('Content-Type')?.startsWith('application/pdf')) {
        throw new Error('Could not generate the opportunity report.')
    }

    const pdf = await response.blob()
    if (signal.aborted) return
    const disposition = response.headers.get('Content-Disposition') ?? ''
    const filename = /filename="([A-Za-z0-9_-]+\.pdf)"/i.exec(disposition)?.[1]
        ?? 'heatharvest-opportunity-report.pdf'
    const objectUrl = URL.createObjectURL(pdf)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}
