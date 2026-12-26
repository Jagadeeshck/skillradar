import { COUNTRY_OPTIONS, REGION_OPTIONS } from "@/lib/insights";
import { Card } from "@/components/ui/card";

// A plain GET form: the region and country live in the URL so the server page can cache per filter.
export function FilterBar({ region, country }: { region: string; country: string }) {
  return (
    <Card className="p-4">
      <form method="get" action="/" className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="block font-medium">Region</span>
          <select name="region" defaultValue={region} className="mt-1 rounded-lg border bg-white px-3 py-2 text-sm">
            {REGION_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="block font-medium">Country</span>
          <select name="country" defaultValue={country} className="mt-1 rounded-lg border bg-white px-3 py-2 text-sm">
            {COUNTRY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <button type="submit" className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Apply</button>
      </form>
    </Card>
  );
}
