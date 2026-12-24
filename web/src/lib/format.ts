const time = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" })
export const clock = (unix: number) => time.format(unix * 1000)
export const whole = (n: number) => Math.round(n).toLocaleString()
export const pct = (p: number) => (p > 0 && p < 0.01 ? "under 1%" : `${Math.round(p * 100)}%`)
