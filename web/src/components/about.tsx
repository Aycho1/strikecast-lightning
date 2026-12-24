import { ChevronDownIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import type { Test } from "@/lib/api"
import { pct, whole } from "@/lib/format"

export function About({ test }: { test: Test }) {
  const [a, b] = test.leads
  return (
    <Collapsible>
      <CollapsibleTrigger asChild>
        <Button variant="ghost" className="group -mx-3 w-[calc(100%+1.5rem)] justify-between">
          How it works
          <ChevronDownIcon data-icon="inline-end" className="transition-transform duration-200 ease-out group-data-[state=open]:rotate-180" />
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col gap-3 pt-2 text-sm leading-relaxed">
        <p>
          NOAA's GOES-19 satellite watches for lightning and publishes a file every 20 seconds. The server reads each
          file as it lands. Every 5 minutes a small neural network takes the last hour of flashes and gives each 28 km
          square a chance of lightning.
        </p>
        <p>
          Before going live it was tested on {whole(test.forecasts)} forecasts from {test.days} days it had never seen,
          all later than its training data. Its error was {pct(a.error_vs_simple[0])} lower than assuming storms stay put
          for the first half hour, and {pct(b.error_vs_simple[0])} lower for the second.
        </p>
        <p className="text-muted-foreground">
          This is a portfolio project. For safety decisions, use your national weather service.
        </p>
      </CollapsibleContent>
    </Collapsible>
  )
}
