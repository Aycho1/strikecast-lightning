import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { Summary } from "@/lib/api"
import { clock, pct, whole } from "@/lib/format"

const BANDS = ["Under 10%", "10 to 30%", "30 to 50%", "50 to 70%", "Over 70%"]

export function TrackRecord({ summary }: { summary: Summary | null }) {
  if (!summary)
    return (
      <p className="text-muted-foreground text-sm">
        A forecast is scored once its half hour has passed. The first scores appear a few minutes after start-up.
      </p>
    )
  const gain = summary.error_vs_simple
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm leading-relaxed">
        {summary.forecasts} forecasts issued from {clock(summary.first)} to {clock(summary.last)} have been scored.
        {summary.caught !== null && summary.correct_alarms !== null && (
          <>
            {" "}
            They caught <strong>{pct(summary.caught)}</strong> of the squares where lightning struck, and{" "}
            <strong>{pct(summary.correct_alarms)}</strong> of their warnings came true.
          </>
        )}
        {gain !== null && (
          <>
            {" "}
            Their error was <strong>{Math.abs(gain * 100).toFixed(0)}% {gain >= 0 ? "lower" : "higher"}</strong> than
            assuming storms stay put.
          </>
        )}
      </p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-0">Forecast chance</TableHead>
            <TableHead className="text-right">Squares</TableHead>
            <TableHead className="pr-0 text-right">Lightning came</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {BANDS.map((band, i) => {
            const r = summary.reliability[i]
            return (
              <TableRow key={band}>
                <TableCell className="pl-0">{band}</TableCell>
                <TableCell className="text-right">{r ? whole(r.n) : "0"}</TableCell>
                <TableCell className="pr-0 text-right">{r ? pct(r.happened) : "none yet"}</TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
      {summary.replayed > 0 && (
        <p className="text-muted-foreground text-sm">
          {summary.replayed} of these were re-run from the archive when the server started, using only data from before
          each forecast time.
        </p>
      )}
    </div>
  )
}
