import { CELL, LAT_MAX, LON_MIN, SIZE, sunHeight } from "./grid"

type Rgb = [number, number, number]
const NIGHT: Rgb = [27, 38, 73]
const DAY: Rgb = [74, 104, 154]
const RAMP: [number, Rgb][] = [
  [0, [206, 122, 96]],
  [30, [240, 138, 88]],
  [60, [255, 180, 84]],
  [100, [255, 236, 170]],
]
export const CHECK: Record<"hit" | "missed" | "false_alarm", Rgb> = {
  hit: [255, 180, 84],
  missed: [127, 224, 234],
  false_alarm: [164, 147, 201],
}

const mix = (a: Rgb, b: Rgb, t: number): Rgb => [0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * t) as Rgb

export function rampColour(percent: number): Rgb {
  const i = Math.max(1, RAMP.findIndex(([p]) => p >= percent))
  const [p0, c0] = RAMP[i - 1]
  const [p1, c1] = RAMP[i]
  return mix(c0, c1, (percent - p0) / (p1 - p0))
}

export const rampAlpha = (percent: number) => Math.min(0.95, 0.22 + percent / 55)

function canvas(size: number) {
  const c = document.createElement("canvas")
  c.width = c.height = size
  return c
}

function cells(paint: (set: (cell: number, c: Rgb, alpha: number) => void) => void) {
  const c = canvas(SIZE)
  const ctx = c.getContext("2d")!
  const img = ctx.createImageData(SIZE, SIZE)
  paint((cell, [r, g, b], a) => img.data.set([r, g, b, a * 255], cell * 4))
  ctx.putImageData(img, 0, 0)
  return c
}

export const forecastLayer = (idx: number[], percent: number[]) =>
  cells((set) => idx.forEach((cell, i) => set(cell, rampColour(percent[i]), rampAlpha(percent[i]))))

export const checkLayer = (c: Record<keyof typeof CHECK, number[]>) =>
  cells((set) => {
    for (const k of ["false_alarm", "missed", "hit"] as const) for (const cell of c[k]) set(cell, CHECK[k], 0.92)
  })

/** Real day and night for this moment, at one pixel per two degrees. Covers a margin around the grid. */
export const SKY = { size: 160, step: 2, lon: LON_MIN - 104, lat: LAT_MAX + 104 }
export function skyLayer(unix: number) {
  const c = canvas(SKY.size)
  const ctx = c.getContext("2d")!
  const img = ctx.createImageData(SKY.size, SKY.size)
  for (let y = 0; y < SKY.size; y++)
    for (let x = 0; x < SKY.size; x++) {
      const lat = Math.max(-90, Math.min(90, SKY.lat - y * SKY.step))
      const h = sunHeight(lat, SKY.lon + x * SKY.step, unix)
      const t = Math.max(0, Math.min(1, (h + 0.2) / 0.45))
      img.data.set([...mix(NIGHT, DAY, t * t * (3 - 2 * t)), 255], (y * SKY.size + x) * 4)
    }
  ctx.putImageData(img, 0, 0)
  return c
}

export { CELL }
