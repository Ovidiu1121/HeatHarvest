import { useEffect, useState } from 'react'

type AuditFirm = { name: string, service: string, url: string }
type AuditFirmList = { checked: string, firms: AuditFirm[] }

// The report's next step (PDF section 6), with the same example firms: GET /energy-audit-firms.
function AuditFirms({ apiUrl }: { apiUrl: string }) {
    const [list, setList] = useState<AuditFirmList | null>(null)

    useEffect(() => {
        const controller = new AbortController()
        fetch(`${apiUrl}/energy-audit-firms`, { signal: controller.signal })
            .then((response) => response.ok ? response.json() as Promise<AuditFirmList> : null)
            .then((data) => { if (data && Array.isArray(data.firms)) setList(data) })
            // Optional context next to the report: without it the tab still works.
            .catch(() => {})
        return () => controller.abort()
    }, [apiUrl])

    return (
        <section className="audit-next-step" aria-labelledby="audit-next-step-heading">
            <h3 id="audit-next-step-heading">Next step: on-site energy audit</h3>
            <p>
                This screening uses public and satellite data. Whether heat can be recovered is established on site:
                an industrial energy audit measures the heat streams and checks the demand of nearby consumers.
            </p>
            {list && list.firms.length > 0 && (
                <>
                    <p className="audit-next-step-label">Examples of firms offering industrial energy audits in Romania</p>
                    <ul>
                        {list.firms.map((firm) => (
                            <li key={firm.url}>
                                <a href={firm.url} target="_blank" rel="noopener noreferrer">{firm.name}</a>
                                <span>{firm.service}</span>
                            </li>
                        ))}
                    </ul>
                    <p className="audit-next-step-note">
                        For information only, as listed on each firm’s website on {list.checked}. These firms are not
                        HeatHarvest partners. Other authorised auditors exist.
                    </p>
                </>
            )}
        </section>
    )
}

export default AuditFirms
