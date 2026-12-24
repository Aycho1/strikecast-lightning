import { SearchIcon } from "lucide-react"
import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { cities, type Place } from "@/lib/cities"

export function PlacePicker({ onPick }: { onPick: (p: Place) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" className="w-full justify-start">
          <SearchIcon data-icon="inline-start" />
          Find a city
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-(--radix-popover-trigger-width) p-0" align="start">
        <Command>
          <CommandInput placeholder="City or country" />
          <CommandList>
            <CommandEmpty>No match. Tap the map to pick any place.</CommandEmpty>
            <CommandGroup>
              {cities.map((c) => (
                <CommandItem
                  key={c.name}
                  value={c.name}
                  keywords={[c.name.normalize("NFD").replace(/\p{M}/gu, "")]}
                  onSelect={() => {
                    onPick(c)
                    setOpen(false)
                  }}
                >
                  {c.name}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}
