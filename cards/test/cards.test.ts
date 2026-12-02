import { afterEach, describe, expect, it, vi } from "vitest";

import "../src/index";
import { resetStore } from "../src/store";
import type { CardData, Hass } from "../src/types";
import fixture from "./data.json";

function fakeHass(data: CardData) {
  const callWS = vi.fn(async () => ({ done: true }));
  const hass: Hass = {
    language: "pl",
    locale: { language: "pl" },
    states: {
      "sensor.room_a_temperature": { state: "21.4", attributes: {} },
      "sensor.room_a_humidity": { state: "38", attributes: {} },
    },
    connection: {
      subscribeMessage: async (callback: (message: never) => void) => {
        callback(structuredClone(data) as never);
        return async () => undefined;
      },
    },
    callWS: callWS as unknown as Hass["callWS"],
  };
  return { hass, callWS };
}

async function mount(tag: string, config: Record<string, unknown>, data: CardData = fixture as CardData) {
  const { hass, callWS } = fakeHass(data);
  const card = document.createElement(tag) as HTMLElement & {
    setConfig(c: unknown): void;
    hass: Hass;
    updateComplete: Promise<boolean>;
  };
  card.setConfig({ type: `custom:${tag}`, ...config });
  card.hass = hass;
  document.body.append(card);
  await card.updateComplete;
  await new Promise((r) => setTimeout(r, 0));
  await card.updateComplete;
  return { card, callWS, root: card.shadowRoot! };
}

function textOf(root: ShadowRoot): string {
  return (root.textContent ?? "").replace(/\s+/g, " ").trim();
}

afterEach(() => {
  document.body.innerHTML = "";
  resetStore();
});

describe("tasks card", () => {
  it("shows each task with its short reason, room and buttons named by their effect", async () => {
    const { root } = await mount("soil-mate-tasks-card", {});
    const content = textOf(root);
    expect(content).toContain("Do zrobienia");
    expect(content).toContain("2 zadania");
    expect(content).toContain("Podlej: Monstera");
    expect(content).toContain("Ziemia 18%, próg 24% · Pokój A");
    const buttons = [...root.querySelectorAll(".btn")].map((b) => b.textContent?.trim());
    expect(buttons).toEqual(["Podlane", "Sucha, podlana", "Wciąż wilgotna"]);
    // The long description only behind the visible Details button.
    expect(content).not.toContain("poniżej progu podlewania");
  });

  it("opens the details and presses a button", async () => {
    const { card, root, callWS } = await mount("soil-mate-tasks-card", {});
    (root.querySelector(".more") as HTMLButtonElement).click();
    await (card as unknown as { updateComplete: Promise<boolean> }).updateComplete;
    expect(textOf(root)).toContain("poniżej progu podlewania");

    (root.querySelector(".btn.primary") as HTMLButtonElement).click();
    await (card as unknown as { updateComplete: Promise<boolean> }).updateComplete;
    expect(callWS).toHaveBeenCalledWith({ type: "soil_mate/cards/action", key: "plant:p1:water:x", action: "done" });
    expect(textOf(root)).toContain("Zapisano: Podlane, Monstera");
  });

  it("filters by area and says when there is nothing to do", async () => {
    const { root } = await mount("soil-mate-tasks-card", { area: "room_c", title: "Biuro" });
    expect(textOf(root)).toContain("Biuro");
    expect(textOf(root)).toContain("Nic do zrobienia.");
  });

  it("hides the reason when asked", async () => {
    const { root } = await mount("soil-mate-tasks-card", { show_why: false });
    expect(textOf(root)).not.toContain("Ziemia 18%");
  });
});

describe("upcoming card", () => {
  it("groups the next days", async () => {
    const { root } = await mount("soil-mate-upcoming-card", {});
    const content = textOf(root);
    expect(content).toContain("Wkrótce");
    expect(content).toContain("Jutro");
    expect(content).toContain("Piątek, 4 grudnia");
    expect(content).toContain("Podaj nawóz: Monstera");
    expect(content).not.toContain("2026-12-20");
    expect(root.querySelectorAll(".row")).toHaveLength(2);
  });
});

describe("plants card", () => {
  it("shows tiles with photo or icon, status and next watering", async () => {
    const { root } = await mount("soil-mate-plants-card", {});
    const tiles = root.querySelectorAll(".tile");
    expect(tiles).toHaveLength(2);
    expect(textOf(root)).toContain("Podlej teraz");
    expect(textOf(root)).toContain("18% · Podlewanie dzisiaj");
    expect(textOf(root)).toContain("Brak czujnika · Sprawdzenie dzisiaj");
    expect(tiles[0].querySelector(".photo")?.getAttribute("style")).toContain("/soil_mate/photos/2868241.jpg");
    expect(tiles[1].querySelector("ha-icon")?.getAttribute("icon")).toBe("mdi:sprout");
    expect(textOf(root)).toContain("Zdjęcia: Wikimedia Commons");
  });

  it("opens the plant's details on click", async () => {
    const { card, root } = await mount("soil-mate-plants-card", {});
    const opened: string[] = [];
    card.addEventListener("hass-more-info", (e) => opened.push((e as CustomEvent).detail.entityId));
    (root.querySelector(".tile") as HTMLButtonElement).click();
    expect(opened).toEqual(["sensor.monstera_status"]);
  });
});

describe("plant card", () => {
  it("shows the plant with bars, facts and its own tasks", async () => {
    const { root } = await mount("soil-mate-plant-card", { plant: "dev1" });
    const content = textOf(root);
    expect(content).toContain("Monstera deliciosa");
    expect(content).toContain("Podlej poniżej 24% (nauczony próg tej doniczki)");
    expect(content).toContain("21,4 °C");
    expect(content).toContain("Dobrze: 16–29 °C");
    expect(content).toContain("Dobrze: od 50%");
    expect(content).toContain("Ostatnio podlana: 9 dni temu");
    expect(content).toContain("Nawóz: dzisiaj");
    expect(content).toContain("Przesadzanie: za 14 miesięcy");
    // Only this plant's task, without repeating the plant's name.
    expect(root.querySelectorAll(".task")).toHaveLength(1);
    expect(root.querySelector(".action")?.textContent).toBe("Podlej");
  });

  it("is compact on request and asks for a plant when none is chosen", async () => {
    const compact = await mount("soil-mate-plant-card", { plant: "dev1", display: "compact" });
    expect(textOf(compact.root)).not.toContain("Monstera deliciosa");
    expect(compact.root.querySelectorAll(".bar-row")).toHaveLength(1);
    const empty = await mount("soil-mate-plant-card", {});
    expect(textOf(empty.root)).toContain("Wybierz roślinę");
  });

  it("says when Soil Mate is not set up", async () => {
    const { root } = await mount("soil-mate-plant-card", { plant: "dev1" }, {
      error: "not_set_up",
      language: "pl",
      texts: fixture.texts,
    } as CardData);
    expect(textOf(root)).toContain("Soil Mate nie jest skonfigurowany.");
  });
});
