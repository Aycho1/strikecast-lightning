import { useEffect, useRef, useState } from "react"

export type Lead = { from: number; to: number; cells: number[]; percent: number[]; likely: number }
export type Forecast = { issue: number; issued_at: number; leads: Lead[] }
export type Flashes = { start: number; points: number[] }
export type Summary = {
  forecasts: number
  replayed: number
  first: number
  last: number
  error_vs_simple: number | null
  caught: number | null
  correct_alarms: number | null
  reliability: ({ n: number; said: number; happened: number } | null)[]
}
export type Scores = { leads: (Summary | null)[]; threshold: number[] }
type Tested = { brier: number; caught: number; correct_alarms: number; csi: number }
export type Test = {
  days: number
  forecasts: number
  leads: {
    minutes: [number, number]
    model: Tested
    simple: Tested
    motion: Tested
    error_vs_simple: [number, number, number]
    error_vs_motion: [number, number, number]
  }[]
}
export type Check = {
  issue: number
  from: number
  to: number
  replayed: boolean
  hit: number[]
  missed: number[]
  false_alarm: number[]
}
export type Point = { probability: number[]; flashes_last_hour: number; flashes_nearby: number }
type Now = { phase: string; forecast: Forecast | null; scores: Scores; flashes: Flashes[]; test: Test }

const KEEP = 45 // 15 minutes of 20 second files

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal })
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `The server answered ${r.status}.`)
  return r.json()
}

/** Current state, then live updates. Reloads the full state whenever the stream reconnects. */
export function useLive() {
  const [now, setNow] = useState<Now | null>(null)
  const [online, setOnline] = useState(false)
  const arrival = useRef<{ start: number; at: number }>({ start: 0, at: 0 })

  useEffect(() => {
    let closed = false
    let retry: ReturnType<typeof setTimeout>
    const load = async () => {
      try {
        const state = await get<Now>("/api/now")
        if (closed) return
        setNow(state)
        if (!state.forecast) retry = setTimeout(load, 2000)
      } catch {
        if (!closed) retry = setTimeout(load, 4000)
      }
    }
    const stream = new EventSource("/api/stream")
    stream.onopen = () => {
      setOnline(true)
      clearTimeout(retry)
      load()
    }
    stream.onerror = () => setOnline(false)
    const on = <T,>(name: string, apply: (s: Now, data: T) => Now) =>
      stream.addEventListener(name, (e) => {
        const data = JSON.parse((e as MessageEvent).data) as T
        setNow((s) => (s ? apply(s, data) : s))
      })
    on<Flashes>("flashes", (s, f) => {
      if (s.flashes.some((g) => g.start === f.start)) return s
      arrival.current = { start: f.start, at: performance.now() }
      return { ...s, flashes: [...s.flashes, f].sort((a, b) => a.start - b.start).slice(-KEEP) }
    })
    on<Forecast>("forecast", (s, forecast) => ({ ...s, forecast }))
    on<Scores>("scores", (s, scores) => ({ ...s, scores }))
    return () => {
      closed = true
      clearTimeout(retry)
      stream.close()
    }
  }, [])

  return { now, online, arrival }
}
