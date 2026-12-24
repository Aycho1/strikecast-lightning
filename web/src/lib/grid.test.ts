import { expect, test } from "vitest"
import { fromMap, sunHeight, toMap } from "./grid"

test("map coordinates round trip", () => {
  const [x, y] = toMap(49.25, -123.1)
  expect(fromMap(x, y).lat).toBeCloseTo(49.25)
  expect(fromMap(x, y).lon).toBeCloseTo(-123.1)
})

test("sun is overhead near the tropic at the solstice and below the horizon at midnight", () => {
  const noon = Date.UTC(2026, 11, 21, 12) / 1000
  expect(sunHeight(-23.4, 0, noon)).toBeGreaterThan(0.99)
  expect(sunHeight(-23.4, 180, noon)).toBeLessThan(0)
})
