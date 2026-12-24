import { useEffect, useMemo, useState } from "react"
import { About } from "@/components/about"
import { PlacePicker } from "@/components/place-picker"
import { StrikeMap } from "@/components/strike-map"
import { TrackRecord } from "@/components/track-record"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Skeleton } from "@/components/ui/skeleton"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { get, useLive, type Check, type Point } from "@/lib/api"
import type { Place } from "@/lib/cities"
import { clock, pct, whole } from "@/lib/format"
import { rampAlpha, rampColour } from "@/lib/paint"

type View = "first" | "second" | "check"

function useCheck(active: boolean, version: number | undefined) {
  const [check, setCheck] = useState<Check | null>(null)
  useEffect(() => {
    if (!active) return
    const c = new AbortController()
    get<Check | null>("/api/check", c.signal).then(setCheck, () => {})
    return () => c.abort()
  }, [active, version])
  return check
}

function usePoint(place: Place | null, issue: number | undefined) {
  const [state, setState] = useState<{ point?: Point; error?: string }>({})
  useEffect(() => {
    if (!place || !issue) return
    const c = new AbortController()
    get<Point>(`/api/point?lat=${place.lat}&lon=${place.lon}`, c.signal).then(
      (point) => setState({ point }),
      (e) => c.signal.aborted || setState({ error: e.message }),
    )
    return () => c.abort()
  }, [place, issue])
  return state
}

function Swatch({ colour, children }: { colour: string; children: React.ReactNode }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="size-3 rounded-[2px]" style={{ background: colour }} />
      {children}
    </span>
  )
}

function Legend({ view }: { view: View }) {
  if (view === "check")
    return (
      <>
        <Swatch colour="var(--hit)">Forecast, and it struck</Swatch>
        <Swatch colour="var(--missed)">Struck without a warning</Swatch>
        <Swatch colour="var(--false-alarm)">Warned, nothing came</Swatch>
      </>
    )
  return (
    <>
      <span className="flex items-center gap-2">
        Chance of lightning
        <span className="flex overflow-hidden rounded-[2px]">
          {[10, 30, 50, 70, 90].map((p) => (
            <span key={p} className="flex h-5 w-9 items-center justify-center bg-[#2b3b68] text-xs">
              <span
                className="flex size-full items-center justify-center font-medium"
                style={{ background: `rgba(${rampColour(p).join()},${rampAlpha(p)})`, color: p < 30 ? "#fff" : "#18223f" }}
              >
                {p}%
              </span>
            </span>
          ))}
        </span>
      </span>
      <Swatch colour="#fff">Flash, last 15 minutes</Swatch>
    </>
  )
}

export default function App() {
  const { now, online, arrival } = useLive()
  const [view, setView] = useState<View>("first")
  const [place, setPlace] = useState<Place | null>(null)
  const forecast = now?.forecast ?? null
  const summary = now?.scores.leads[view === "second" ? 1 : 0] ?? null
  const check = useCheck(view === "check", summary?.last)
  const { point, error } = usePoint(place, forecast?.issue)

  const lead = forecast?.leads[view === "second" ? 1 : 0] ?? null
  const flashes = now?.flashes ?? []
  const newest = flashes.at(-1)?.start
  const lastFive = useMemo(
    () => flashes.filter((f) => f.start > (newest ?? 0) - 300).reduce((n, f) => n + f.points.length / 2, 0),
    [flashes, newest],
  )

  return (
    <div className="flex min-h-dvh flex-col md:h-dvh md:flex-row">
      <main className="relative h-[62dvh] shrink-0 overflow-hidden bg-[#1b2649] text-white md:h-auto md:flex-1">
        <StrikeMap
          flashes={flashes}
          arrival={arrival}
          lead={view === "check" ? null : lead}
          check={view === "check" ? check : null}
          place={place}
          onPick={(lat, lon) => setPlace({ name: `${Math.abs(lat).toFixed(1)}°${lat < 0 ? "S" : "N"}, ${Math.abs(lon).toFixed(1)}°W`, lat, lon })}
        />
        <div className="pointer-events-none absolute inset-x-0 top-0 flex p-3 md:p-4">
          <ToggleGroup
            type="single"
            value={view}
            onValueChange={(v) => v && setView(v as View)}
            aria-label="What the map shows"
            className="bg-popover text-popover-foreground pointer-events-auto shadow-md"
          >
            <ToggleGroupItem value="first">Next 30 min</ToggleGroupItem>
            <ToggleGroupItem value="second">30 to 60 min</ToggleGroupItem>
            <ToggleGroupItem value="check">Was it right?</ToggleGroupItem>
          </ToggleGroup>
        </div>
        <div className="absolute inset-x-0 bottom-0 flex flex-wrap items-center gap-x-5 gap-y-1.5 bg-[#18223f]/85 px-3 py-2 text-[0.8125rem] md:px-4">
          <Legend view={view} />
        </div>
      </main>

      <aside className="flex flex-col gap-7 px-5 py-5 md:w-[23.5rem] md:shrink-0 md:overflow-y-auto md:px-6 md:py-6">
        <header className="flex items-baseline justify-between gap-4">
          <h1 className="text-xl font-bold tracking-tight">Strikecast</h1>
          <p className="text-muted-foreground text-sm" role="status">
            {!now || !newest ? "Connecting" : online ? `Live, satellite data to ${clock(newest + 20)}` : "Reconnecting"}
          </p>
        </header>

        <section className="flex flex-col gap-2">
          {view === "check" ? (
            check ? (
              <>
                <h2 className="text-2xl leading-tight font-semibold tracking-tight">
                  {whole(check.hit.length)} of {whole(check.hit.length + check.missed.length)} struck squares had a warning
                </h2>
                <p className="text-muted-foreground text-sm leading-relaxed">
                  This compares the {clock(check.issue)} forecast with every flash the satellite saw from{" "}
                  {clock(check.from)} to {clock(check.to)}.
                </p>
              </>
            ) : (
              <p className="text-muted-foreground text-sm">Waiting for a forecast whose half hour has passed.</p>
            )
          ) : lead && forecast ? (
            <>
              <h2 className="text-2xl leading-tight font-semibold tracking-tight">
                {whole(lastFive)} lightning flashes in the last 5 minutes
              </h2>
              <p className="text-muted-foreground text-sm leading-relaxed">
                Between {clock(lead.from)} and {clock(lead.to)}, lightning is more likely than not in{" "}
                {whole(lead.likely)} squares of about 28 km. Forecast made at {clock(forecast.issue)}, next one 5 minutes
                later.
              </p>
            </>
          ) : (
            <>
              <Skeleton className="h-14 w-full" />
              <p className="text-muted-foreground text-sm">Loading the last hour of satellite data for the first forecast.</p>
            </>
          )}
        </section>

        <section className="flex flex-col gap-3">
          <h2 className="font-semibold">Check a place</h2>
          <PlacePicker onPick={setPlace} />
          {!place && <p className="text-muted-foreground text-sm">Or tap anywhere inside the dashed box on the map.</p>}
          {place && error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          {place && point && !error && (
            <div className="flex flex-col gap-2" aria-live="polite">
              <p className="font-medium">{place.name}</p>
              <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-sm">
                <dt>Lightning in the next 30 minutes</dt>
                <dd className="text-right font-semibold">{pct(point.probability[0])}</dd>
                <dt>Lightning 30 to 60 minutes from now</dt>
                <dd className="text-right font-semibold">{pct(point.probability[1])}</dd>
                <dt>Flashes within about 70 km, last hour</dt>
                <dd className="text-right font-semibold">{whole(point.flashes_nearby)}</dd>
              </dl>
            </div>
          )}
        </section>

        <section className="flex flex-col gap-3">
          <h2 className="font-semibold">Track record, {view === "second" ? "30 to 60 minutes ahead" : "next 30 minutes"}</h2>
          <TrackRecord summary={summary} />
        </section>

        {now?.test?.leads && <About test={now.test} />}
      </aside>
    </div>
  )
}
