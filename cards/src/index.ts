// Soil Mate cards, loaded by the integration (custom_components/soil_mate/cards.py, D-078).

import { SoilMateCardEditor } from "./editor";
import { SoilMatePlantCard } from "./plant-card";
import { SoilMatePlantsCard } from "./plants-card";
import { SoilMateTasksCard } from "./tasks-card";
import { SoilMateUpcomingCard } from "./upcoming-card";

const CARDS: [string, CustomElementConstructor, string, string][] = [
  ["soil-mate-tasks-card", SoilMateTasksCard, "Soil Mate: tasks", "What to do for the plants, with buttons."],
  ["soil-mate-upcoming-card", SoilMateUpcomingCard, "Soil Mate: coming up", "Care coming up in the next days."],
  ["soil-mate-plants-card", SoilMatePlantsCard, "Soil Mate: plants", "Tiles with photo, status and moisture."],
  ["soil-mate-plant-card", SoilMatePlantCard, "Soil Mate: plant", "One plant: status, bars and its tasks."],
];

function define(name: string, element: CustomElementConstructor): void {
  if (!customElements.get(name)) customElements.define(name, element);
}

define("soil-mate-card-editor", SoilMateCardEditor);

interface CustomCard {
  type: string;
  name: string;
  description: string;
  preview: boolean;
  documentationURL: string;
}
const registry = window as unknown as { customCards?: CustomCard[] };
registry.customCards = registry.customCards ?? [];
for (const [name, element, title, description] of CARDS) {
  define(name, element);
  if (!registry.customCards.some((c) => c.type === name)) {
    registry.customCards.push({
      type: name,
      name: title,
      description,
      preview: true,
      documentationURL: "https://github.com/rumil/soil-mate#cards",
    });
  }
}
