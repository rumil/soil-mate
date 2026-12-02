import { describe, expect, it } from "vitest";

import {
  addDays,
  agoText,
  byDay,
  countText,
  dayHeading,
  fertilizerNote,
  findPlant,
  filterTasks,
  filterUpcoming,
  matches,
  nextText,
  percent,
  relative,
  taskIcon,
  text,
  thresholdText,
} from "../src/logic";
import type { CardData, FilterConfig } from "../src/types";
import fixture from "./data.json";

const data = fixture as CardData;

describe("texts", () => {
  it("fills placeholders and keeps unknown ones", () => {
    expect(text(data, "saved", { button: "Podlane", target: "Monstera" })).toBe("Zapisano: Podlane, Monstera");
    expect(text(data, "missing_key")).toBe("missing_key");
    expect(text(data, "range", { min: 16 })).toBe("Dobrze: 16–{max}");
  });

  it("counts tasks with Polish plural forms", () => {
    expect([1, 2, 5, 12, 22].map((n) => countText(data, n))).toEqual([
      "1 zadanie",
      "2 zadania",
      "5 zadań",
      "12 zadań",
      "22 zadania",
    ]);
  });

  it("says when, relative to today", () => {
    expect(relative("pl", 0)).toBe("dzisiaj");
    expect(relative("pl", 1)).toBe("jutro");
    expect(relative("pl", 4)).toBe("za 4 dni");
    expect(relative("pl", -9)).toBe("9 dni temu");
    expect(relative("pl", 426)).toBe("za 14 miesięcy");
    expect(relative("en", 1)).toBe("tomorrow");
    // An overdue watering is "today", never in the past.
    expect(nextText(data, data.plants![0])).toBe("Podlewanie dzisiaj");
    expect(nextText(data, data.plants![1])).toBe("Sprawdzenie dzisiaj");
    expect(agoText(data, "2026-11-23T08:00:00+00:00")).toBe("9 dni temu");
    expect(thresholdText(data, data.plants![0])).toBe("Podlej poniżej 24% (nauczony próg tej doniczki)");
  });

  it("names the days ahead", () => {
    expect(dayHeading(data, "2026-12-03")).toBe("Jutro");
    expect(dayHeading(data, "2026-12-04")).toBe("Piątek, 4 grudnia");
    expect(addDays("2026-12-30", 3)).toBe("2027-01-02");
  });
});

describe("filters", () => {
  it("filters by plant only (an area left in a card from 0.9 is ignored)", () => {
    expect(matches({}, [null])).toBe(true);
    expect(matches({ plants: ["dev1"] }, ["dev1"])).toBe(true);
    expect(matches({ plants: ["dev2"] }, ["dev1"])).toBe(false);
    expect(filterTasks(data, { plants: ["dev2"] }).map((t) => t.target)).toEqual(["Zamiokulkas"]);
    const old = { area: "room_b" } as unknown as FilterConfig;
    expect(filterTasks(data, old)).toHaveLength(2);
  });

  it("keeps the upcoming days asked for, grouped by day", () => {
    const week = filterUpcoming(data, {}, 7);
    expect(week.map((u) => u.date)).toEqual(["2026-12-03", "2026-12-04"]);
    expect(byDay(filterUpcoming(data, {}, 14)).map(([day, items]) => [day, items.length])).toEqual([
      ["2026-12-03", 1],
      ["2026-12-04", 1],
    ]);
    expect(filterUpcoming(data, {}, 30)).toHaveLength(3);
  });
});

describe("helpers", () => {
  it("picks icons and bar positions", () => {
    expect(taskIcon("water")).toBe("mdi:water");
    expect(taskIcon("check_soil", "wet_too_long")).toBe("mdi:water-alert");
    expect(taskIcon("unknown")).toBe("mdi:checkbox-marked-circle-outline");
    expect(percent(21, 6, 39)).toBeCloseTo(45.45, 1);
    expect(percent(-5, 0, 10)).toBe(0);
    expect(percent(50, 10, 10)).toBe(0);
  });
});

describe("fertilizer", () => {
  const base = { level: "low", label: "Kończy się", share: 0.3, days_left: 6, resting: false, kind: "liquid", ec: "no_response" } as const;

  it("says how long it lasts and whether EC agrees", () => {
    expect(fertilizerNote(data, base)).toBe("jeszcze ok. 6 dni");
    expect(fertilizerNote(data, { ...base, days_left: 1, ec: "used" })).toBe("jeszcze ok. 1 dzień · EC to potwierdza");
    expect(fertilizerNote(data, { ...base, days_left: 3 })).toBe("jeszcze ok. 3 dni");
  });

  it("explains resting, used up and unknown", () => {
    expect(fertilizerNote(data, { ...base, resting: true })).toBe("spoczynek, teraz nie nawozić");
    expect(fertilizerNote(data, { ...base, level: "empty", days_left: 0 })).toBeNull();
    expect(fertilizerNote(data, { ...base, level: "unknown", share: null, days_left: null })).toBe(
      "brak zapisu nawożenia w Soil Mate",
    );
  });
});

describe("plant of a card", () => {
  const hass = { entities: { "sensor.monstera_status": { device_id: "dev1" }, "sensor.other": { device_id: "x" } } };

  it("takes the device id or any entity of the plant", () => {
    expect(findPlant(data, "dev1")?.name).toBe("Monstera");
    expect(findPlant(data, "sensor.monstera_status", hass as never)?.name).toBe("Monstera");
    expect(findPlant(data, "sensor.other", hass as never)).toBeUndefined();
    expect(findPlant(data, "sensor.unknown", hass as never)).toBeUndefined();
    expect(findPlant(data, undefined)).toBeUndefined();
  });
});
