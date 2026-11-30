
import { useEffect, useState } from 'react'
import {
    CartesianGrid,
    ReferenceLine,
    ResponsiveContainer,
    Scatter,
    ScatterChart,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts'
import { API_URL } from '../apiUrl'

type Observation = {
    date: string
    sensor: string
    scene_id: string
    anomaly_p99_c: number | null
    usable: boolean
}

type ObservationsResponse = {
    count: number
    observations: Observation[]
}

type ChartPoint = {
    timestamp: number
    date: string
    sensor: string
    sceneId: string
    anomaly: number
}

type Props = {
    facilityId: string
}

function ThermalAnomalyChart({ facilityId }: Props) {
    const [points, setPoints] = useState<ChartPoint[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        const controller = new AbortController()

        async function loadObservations() {
            setLoading(true)
            setError(null)
            setPoints([])

            try {
                const response = await fetch(
                    `${API_URL}/facilities/${facilityId}/thermal/observations`,
                    { signal: controller.signal }
                )

                if (!response.ok) {
                    throw new Error('Could not load observations')
                }

                const data: ObservationsResponse = await response.json()

                const chartPoints = data.observations.flatMap((observation) => {
                    const timestamp = Date.parse(
                        `${observation.date}T00:00:00Z`
                    )

                    if (
                        !observation.usable ||
                        typeof observation.anomaly_p99_c !== 'number' ||
                        !Number.isFinite(observation.anomaly_p99_c) ||
                        !Number.isFinite(timestamp)
                    ) {
                        return []
                    }

                    return [{
                        timestamp,
                        date: observation.date,
                        sensor: observation.sensor,
                        sceneId: observation.scene_id,
                        anomaly: observation.anomaly_p99_c,
                    }]
                })

                chartPoints.sort((a, b) => a.timestamp - b.timestamp)

                if (!controller.signal.aborted) {
                    setPoints(chartPoints)
                }
            } catch {
                if (!controller.signal.aborted) {
                    setError('Could not load thermal observations.')
                }
            } finally {
                if (!controller.signal.aborted) {
                    setLoading(false)
                }
            }
        }

        void loadObservations()
        return () => controller.abort()
    }, [facilityId])

    return (
        <section className="thermal-chart">
            <h2 className="section-title">Temperature contrast over time</h2>
            <p>Each point compares the facility’s high-end surface temperature with nearby built-up land on the same date.</p>

            {loading && <p role="status">Loading observations...</p>}

            {error && <p role="alert">{error}</p>}

            {!loading && !error && points.length === 0 && (
                <p>No usable observations available.</p>
            )}

            {!loading && !error && points.length > 0 && (
                <>
                    <p className="chart-key">{points.length} Landsat observations</p>

                    <div className="thermal-chart-area">
                        <ResponsiveContainer width="100%" height="100%">
                            <ScatterChart margin={{
                                top: 15,
                                right: 12,
                                bottom: 15,
                                left: 0,
                            }}>
                                <CartesianGrid vertical={false} stroke="#354155" strokeDasharray="3 3" />

                                <XAxis
                                    type="number"
                                    dataKey="timestamp"
                                    domain={['dataMin', 'dataMax']}
                                    tickFormatter={(value: number) =>
                                        new Date(value).toLocaleDateString('en-GB', {
                                            month: 'short',
                                            year: '2-digit', timeZone: 'UTC',
                                        })
                                    }
                                    tick={{ fill: '#afbec6', fontSize: 12 }}
                                />

                                <YAxis
                                    type="number"
                                    dataKey="anomaly"
                                    width={44}
                                    unit="°C"
                                    tick={{ fill: '#afbec6', fontSize: 12 }}
                                />

                                <ReferenceLine y={0} stroke="#7d8898" />

                                <Tooltip
                                    cursor={{ strokeDasharray: '3 3' }}
                                    content={({ active, payload }) => {
                                        if (!active || !payload?.length) return null

                                        const point = payload[0].payload as ChartPoint

                                        return (
                                            <div className="thermal-tooltip">
                                                <strong>{point.date}</strong>
                                                <div>{point.sensor}</div>
                                                <div>
                                                    Anomaly: {point.anomaly.toFixed(2)}°C
                                                </div>
                                            </div>
                                        )
                                    }}
                                />

                                <Scatter
                                    name="Thermal anomaly"
                                    data={points}
                                    isAnimationActive={false}
                                    fill="#f2ac6d"
                                />
                            </ScatterChart>
                        </ResponsiveContainer>
                    </div>
                </>
            )}
        </section>
    )
}

export default ThermalAnomalyChart
