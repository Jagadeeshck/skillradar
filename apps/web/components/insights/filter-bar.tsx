import { COUNTRY_OPTIONS, REGION_OPTIONS } from "@/lib/insights";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const selectClass = "mt-1 block min-h-10 rounded-lg border bg-card px-3 py-2 text-sm text-card-foreground";

// A plain GET form: the region and country live in the URL so the server page can cache per filter.
export function FilterBar({ region, country }: { region: string; country: string }) {
  return (
    <Card variant="glass" className="p-4">
      <form method="get" action="/" className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="block font-medium">Region</span>
          <select name="region" defaultValue={region} className={selectClass}>
            {REGION_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="block font-medium">Country</span>
          <select name="country" defaultValue={country} className={selectClass}>
            {COUNTRY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <Button type="submit">Apply</Button>
      </form>
    </Card>
  );
}
