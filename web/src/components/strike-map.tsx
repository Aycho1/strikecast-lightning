import { geoEquirectangular, geoGraticule10, geoPath } from "d3-geo"
import { select } from "d3-selection"
import { zoom, zoomIdentity, type ZoomBehavior } from "d3-zoom"
import { useEffect, useMemo, useRef } from "react"
import { feature, mesh } from "topojson-client"
import type { GeometryCollection, Topology } from "topojson-specification"
import world from "world-atlas/countries-50m.json"
import type { Check, Flashes, Lead } from "@/lib/api"
import type { Place } from "@/lib/cities"
import { fromMap, LAT_MAX, LON_MIN, SPAN, toMap } from "@/lib/grid"
import { checkLayer, forecastLayer, SKY, skyLayer } from "@/lib/paint"

const topo = world as unknown as Topology<{ countries: GeometryCollection; land: GeometryCollection }>
// Plain latitude and longitude, one map unit per degree, with the grid's north-west corner at 0,0.
const project = geoEquirectangular()
  .scale(180 / Math.PI)
  .translate([-LON_MIN, LAT_MAX])
  .precision(0)
const path = geoPath(project)
const LAND = new Path2D(path(feature(topo, topo.objects.land)) ?? "")
const BORDERS = new Path2D(path(mesh(topo, topo.objects.countries, (a, b) => a !== b)) ?? "")
const GRID_LINES = new Path2D(path(geoGraticule10()) ?? "")
const BLOOM = 900 // ms a new flash takes to settle

type Props = {
  flashes: Flashes[]
  arrival: React.RefObject<{ start: number; at: number }>
  lead: Lead | null
  check: Check | null
  place: Place | null
  onPick: (lat: number, lon: number) => void
}

export function StrikeMap({ flashes, arrival, lead, check, place, onPick }: Props) {
  const ref = useRef<HTMLCanvasElement>(null)
  const view = useRef(zoomIdentity)
  const zoomer = useRef<ZoomBehavior<HTMLCanvasElement, unknown>>(null)
  const redraw = useRef(() => {})
  const pick = useRef(onPick)
  pick.current = onPick

  const layer = useMemo(
    () => (check ? checkLayer(check) : lead ? forecastLayer(lead.cells, lead.percent) : null),
    [lead, check],
  )
  const minute = Math.floor((flashes.at(-1)?.start ?? Date.now() / 1000) / 60)
  const sky = useMemo(() => skyLayer(minute * 60), [minute])

  const props = useRef({ flashes, layer, sky, place, check })
  props.current = { flashes, layer, sky, place, check }

  useEffect(() => {
    const canvas = ref.current!
    const ctx = canvas.getContext("2d")!
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches
    let frame = 0

    const draw = () => {
      frame = 0
      const { flashes, layer, sky, place, check } = props.current
      const ratio = devicePixelRatio || 1
      const { x, y, k } = view.current
      ctx.setTransform(1, 0, 0, 1, 0, 0)
      ctx.fillStyle = "#1b2649"
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.setTransform(k * ratio, 0, 0, k * ratio, x * ratio, y * ratio)

      ctx.imageSmoothingEnabled = true
      const side = SKY.size * SKY.step
      ctx.drawImage(sky, SKY.lon - LON_MIN - 1, LAT_MAX - SKY.lat - 1, side, side)
      ctx.lineWidth = 0.5 / k
      ctx.strokeStyle = "rgba(214,226,250,0.10)"
      ctx.stroke(GRID_LINES)
      ctx.fillStyle = "rgba(196,212,240,0.17)"
      ctx.fill(LAND)

      if (layer) {
        ctx.imageSmoothingEnabled = false
        ctx.drawImage(layer, 0, 0, SPAN, SPAN)
      }
      ctx.lineWidth = 0.7 / k
      ctx.strokeStyle = "rgba(226,235,252,0.38)"
      ctx.stroke(LAND)
      ctx.lineWidth = 0.6 / k
      ctx.strokeStyle = "rgba(226,235,252,0.24)"
      ctx.stroke(BORDERS)
      ctx.setLineDash([4 / k, 4 / k])
      ctx.strokeStyle = "rgba(226,235,252,0.3)"
      ctx.strokeRect(0, 0, SPAN, SPAN)
      ctx.setLineDash([])

      let moving = false
      if (!check) {
        const newest = flashes.at(-1)?.start ?? 0
        const dot = Math.max(1.3, Math.min(3, k / 9)) / k
        for (const { start, points } of flashes) {
          const age = newest - start
          const isNew = start === arrival.current?.start && !calm
          const since = isNew ? performance.now() - arrival.current!.at : Infinity
          ctx.fillStyle = `rgba(255,255,255,${age < 20 ? 0.95 : Math.max(0.08, 0.5 - age / 1700)})`
          for (let i = 0; i < points.length; i += 2) {
            const [px, py] = toMap(points[i], points[i + 1])
            const t = (since - (i % 60) * 12) / BLOOM
            if (t < 0) {
              moving = true
              continue
            }
            if (t < 1) {
              moving = true
              const spread = 1 - (1 - t) ** 4
              ctx.globalAlpha = (1 - t) * 0.3
              ctx.beginPath()
              ctx.arc(px, py, (2 + 6 * spread) / k, 0, 7)
              ctx.fill()
              ctx.globalAlpha = 1
            }
            const size = age < 20 ? dot * 1.5 : dot
            ctx.fillRect(px - size / 2, py - size / 2, size, size)
          }
        }
      }
      if (place) {
        const [px, py] = toMap(place.lat, place.lon)
        ctx.lineWidth = 5 / k
        ctx.strokeStyle = "#18223f"
        ctx.beginPath()
        ctx.arc(px, py, 9 / k, 0, 7)
        ctx.stroke()
        ctx.lineWidth = 2 / k
        ctx.strokeStyle = "#ffffff"
        ctx.stroke()
      }
      if (moving) redraw.current()
    }
    redraw.current = () => {
      frame ||= requestAnimationFrame(draw)
    }

    const z = zoom<HTMLCanvasElement, unknown>()
      .on("zoom", (e) => {
        view.current = e.transform
        redraw.current()
      })
      .clickDistance(6)
    zoomer.current = z
    const sel = select(canvas)
    sel.call(z)
    sel.on("click", (e: MouseEvent) => {
      const box = canvas.getBoundingClientRect()
      const [mx, my] = view.current.invert([e.clientX - box.left, e.clientY - box.top])
      const { lat, lon } = fromMap(mx, my)
      if (mx >= 0 && my >= 0 && mx < SPAN && my < SPAN) pick.current(lat, lon)
    })
    let last = 0
    const fit = () => {
      const { width, height } = canvas.getBoundingClientRect()
      if (!width || !height) return
      const ratio = devicePixelRatio || 1
      canvas.width = width * ratio
      canvas.height = height * ratio
      const k = Math.max(height / SPAN, Math.min(width / SPAN, (height / SPAN) * 1.25))
      z.scaleExtent([k * 0.8, k * 14]).translateExtent([[-40, -14], [SPAN + 40, SPAN + 14]])
      z.extent([[0, 0], [width, height]])
      if (Math.abs(width - last) > 1)
        sel.call(z.transform, zoomIdentity.translate((width - SPAN * k) / 2, (height - SPAN * k) / 2).scale(k))
      last = width
      redraw.current()
    }
    const watch = new ResizeObserver(fit)
    watch.observe(canvas)
    return () => {
      watch.disconnect()
      cancelAnimationFrame(frame)
    }
  }, [arrival])

  useEffect(() => redraw.current(), [flashes, layer, sky, place])

  const nudge = (e: React.KeyboardEvent<HTMLCanvasElement>) => {
    const z = zoomer.current
    if (!z) return
    const sel = select(ref.current!)
    const step = 60 / view.current.k
    const move: Record<string, [number, number]> = {
      ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step],
    }
    if (move[e.key]) sel.call(z.translateBy, ...move[e.key])
    else if (e.key === "+" || e.key === "=") sel.call(z.scaleBy, 1.4)
    else if (e.key === "-") sel.call(z.scaleBy, 1 / 1.4)
    else return
    e.preventDefault()
  }

  return (
    <canvas
      ref={ref}
      tabIndex={0}
      role="application"
      aria-label="Lightning map of the Americas. Arrow keys move the map, plus and minus zoom. Use the place search to read a forecast."
      onKeyDown={nudge}
      className="absolute inset-0 size-full cursor-crosshair touch-none outline-none focus-visible:ring-3 focus-visible:ring-inset focus-visible:ring-white/70"
    />
  )
}
