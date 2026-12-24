// Must match strikecast/grid.py.
export const CELL = 0.25
export const LAT_MAX = 56
export const LON_MIN = -132
export const SIZE = 448
export const SPAN = CELL * SIZE

/** Map position in degrees east and south of the grid's north-west corner. */
export const toMap = (lat: number, lon: number): [number, number] => [lon - LON_MIN, LAT_MAX - lat]
export const fromMap = (x: number, y: number) => ({ lat: LAT_MAX - y, lon: LON_MIN + x })

/** Sine of the sun's height above the horizon: positive in daylight. */
export function sunHeight(lat: number, lon: number, unix: number): number {
  const rad = Math.PI / 180
  const day = (unix / 86400) % 365.25
  const decl = -23.44 * Math.cos((2 * Math.PI * (day + 10)) / 365.25) * rad
  const hour = (((unix % 86400) / 3600 - 12) * 15 + lon) * rad
  return Math.sin(lat * rad) * Math.sin(decl) + Math.cos(lat * rad) * Math.cos(decl) * Math.cos(hour)
}
