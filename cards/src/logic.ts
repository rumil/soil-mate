// Pure helpers of the cards: filters, texts, dates. No DOM, unit tested.

import type { CardData, FertilizerData, FilterConfig, Hass, PlantData, TaskData, UpcomingData } from "./types";

export function list(value: string | string[] | undefined | null): string[] {
  if (!value) return [];
  return Array.isArray(value) ? value.filter(Boolean) : [value];
}

/** Whether an item of these plants (devices) passes the card's plant filter (all when empty). */
export function matches(config: FilterConfig, deviceIds: (string | null)[]): boolean {
  const plants = list(config.plants);
  return !plants.length || deviceIds.some((d) => d !== null && plants.includes(d));
}

export function filterPlants(data: CardData, config: FilterConfig): PlantData[] {
  return (data.plants ?? []).filter((p) => matches(config, [p.device_id]));
}

export function filterTasks(data: CardData, config: FilterConfig): TaskData[] {
  return (data.tasks ?? []).filter((t) => matches(config, t.device_ids));
}

export function filterUpcoming(data: CardData, config: FilterConfig, days: number): UpcomingData[] {
  const last = addDays(data.today ?? todayIso(), days);
  return (data.upcoming ?? []).filter((u) => u.date <= last && matches(config, u.device_ids));
}

/** A translated card text with ``{placeholders}`` filled in; the key itself when missing. */
export function text(data: CardData | undefined, key: string, values: Record<string, string | number> = {}): string {
  const template = data?.texts[key] ?? key;
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => (name in values ? String(values[name]) : whole));
}

/** "4 zadania", "1 task": the plural form of the card's language. */
export function countText(data: CardData, count: number): string {
  const form = new Intl.PluralRules(data.language).select(count);
  const key = form === "one" ? "tasks_one" : form === "few" ? "tasks_few" : "tasks_many";
  return text(data, key, { count });
}

/** The plant a card shows: ``plant`` is the plant's device id, or any entity of the plant
 * (e.g. ``this.entity_id`` from auto-entities), D-096. */
export function findPlant(data: CardData, plant: string | undefined, hass?: Hass): PlantData | undefined {
  if (!plant) return undefined;
  const device = plant.includes(".") ? (hass?.entities?.[plant]?.device_id ?? undefined) : plant;
  return data.plants?.find((p) => (device !== undefined && p.device_id === device) || p.id === plant);
}

/** The fertilizer bar's note: how long it lasts, or why there is nothing to show (D-093). */
export function fertilizerNote(data: CardData, fertilizer: FertilizerData): string | null {
  if (fertilizer.level === "unknown") return text(data, "fertilizer_unknown");
  if (fertilizer.resting && fertilizer.level !== "ok") return text(data, "fertilizer_resting");
  const parts: string[] = [];
  if (fertilizer.level !== "empty" && fertilizer.days_left !== null) {
    const form = new Intl.PluralRules(data.language).select(fertilizer.days_left);
    const key = form === "one" ? "fertilizer_left_one" : form === "few" ? "fertilizer_left_few" : "fertilizer_left_many";
    parts.push(text(data, key, { count: fertilizer.days_left }));
  }
  if (fertilizer.ec === "used") parts.push(text(data, "fertilizer_with_ec"));
  return parts.length ? parts.join(" · ") : null;
}

export function todayIso(): string {
  return isoDate(new Date());
}

export function isoDate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return isoDate(new Date(y, m - 1, d + days));
}

/** Whole days from ``from`` to ``to`` (local dates, ISO strings). */
export function daysBetween(from: string, to: string): number {
  const [y1, m1, d1] = from.split("-").map(Number);
  const [y2, m2, d2] = to.split("-").map(Number);
  return Math.round((Date.UTC(y2, m2 - 1, d2) - Date.UTC(y1, m1 - 1, d1)) / 86_400_000);
}

/** "dzisiaj", "jutro", "za 4 dni", "9 dni temu", "za 14 miesięcy" in the card's language. */
export function relative(language: string, days: number): string {
  const format = new Intl.RelativeTimeFormat(language, { numeric: "auto" });
  if (Math.abs(days) >= 60) return format.format(Math.round(days / 30.44), "month");
  return format.format(days, "day");
}

/** A date relative to today, never in the past ("today" for an overdue date). */
export function whenText(data: CardData, iso: string): string {
  return relative(data.language, Math.max(0, daysBetween(data.today ?? todayIso(), iso)));
}

/** How long ago an ISO timestamp was, in days. */
export function agoText(data: CardData, timestamp: string): string {
  const day = isoDate(new Date(timestamp));
  return relative(data.language, -Math.max(0, daysBetween(day, data.today ?? todayIso())));
}

/** Day heading of the upcoming card: "Jutro", "Piątek, 4 grudnia". */
export function dayHeading(data: CardData, iso: string): string {
  const days = daysBetween(data.today ?? todayIso(), iso);
  const [y, m, d] = iso.split("-").map(Number);
  const value =
    days === 1
      ? new Intl.RelativeTimeFormat(data.language, { numeric: "auto" }).format(1, "day")
      : new Intl.DateTimeFormat(data.language, { weekday: "long", day: "numeric", month: "long" }).format(
          new Date(y, m - 1, d),
        );
  return value.charAt(0).toLocaleUpperCase(data.language) + value.slice(1);
}

/** The plant's next watering or check, e.g. "Podlewanie jutro". */
export function nextText(data: CardData, plant: PlantData): string | null {
  if (!plant.next) return null;
  return text(data, plant.next.kind === "check" ? "check_next" : "water_next", { when: whenText(data, plant.next.date) });
}

/** Note under the soil moisture bar: what the threshold is and where it comes from. */
export function thresholdText(data: CardData, plant: PlantData): string | null {
  if (plant.threshold === null || !plant.threshold_kind) return null;
  return text(data, `threshold_${plant.threshold_kind}`, { threshold: plant.threshold });
}

/** Group upcoming items by date, in order. */
export function byDay(items: UpcomingData[]): [string, UpcomingData[]][] {
  const groups = new Map<string, UpcomingData[]>();
  for (const item of items) {
    const group = groups.get(item.date) ?? [];
    group.push(item);
    groups.set(item.date, group);
  }
  return [...groups.entries()];
}

/** Material Design icon of a task or upcoming item. */
export function taskIcon(type: string, reason: string | null = null): string {
  if (reason === "wet_too_long") return "mdi:water-alert";
  return ICONS[type] ?? "mdi:checkbox-marked-circle-outline";
}

const ICONS: Record<string, string> = {
  water: "mdi:water",
  check_soil: "mdi:gesture-tap",
  fertilize: "mdi:bottle-tonic-outline",
  mist: "mdi:spray",
  clean: "mdi:leaf",
  repot: "mdi:pot-mix",
  prune: "mdi:content-cut",
  rotate: "mdi:rotate-right",
  custom: "mdi:checkbox-marked-circle-outline",
  air: "mdi:water-percent-alert",
  temperature: "mdi:thermometer-alert",
  check_pests: "mdi:bug-outline",
};

/** Position of ``value`` on a bar from ``low`` to ``high``, in percent (0-100). */
export function percent(value: number, low: number, high: number): number {
  if (high <= low) return 0;
  return Math.min(100, Math.max(0, ((value - low) / (high - low)) * 100));
}

export function numeric(state: string | undefined): number | null {
  if (state === undefined) return null;
  const value = Number.parseFloat(state);
  return Number.isFinite(value) ? value : null;
}

/** A number with at most one decimal, written the way the language writes it ("21,4" in Polish). */
export function decimal(language: string, value: number): string {
  return new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value);
}
