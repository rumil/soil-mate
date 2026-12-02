import { html } from "lit";

import { cardStyles } from "./common";
import { PlantDetailsElement, detailStyles } from "./details";
import { findPlant } from "./logic";
import type { PlantData } from "./types";

export interface PlantConfig {
  type: string;
  plant?: string; // the plant's device, or any entity of the plant (D-096)
  name?: string;
  display?: "full" | "compact";
  show_bars?: boolean;
  show_facts?: boolean;
  show_tasks?: boolean;
  hide_photo?: boolean;
  hide_species?: boolean;
}

/** One plant: photo, status, bars and facts, its tasks with buttons. Layout after the flower card. */
export class SoilMatePlantCard extends PlantDetailsElement<PlantConfig> {
  static override styles = [cardStyles, detailStyles];

  static getConfigElement(): HTMLElement {
    return document.createElement("soil-mate-card-editor");
  }

  static getStubConfig(hass?: unknown): PlantConfig {
    void hass;
    return { type: "custom:soil-mate-plant-card" };
  }

  getCardSize(): number {
    return this._config?.display === "compact" ? 3 : 6;
  }

  private _plant(): PlantData | undefined {
    return this._data ? findPlant(this._data, this._config?.plant, this.hass) : undefined;
  }

  override render() {
    const data = this._data;
    const config = this._config;
    if (!data || !config) return html`<ha-card></ha-card>`;
    if (data.error) return this.message("not_set_up");
    if (!config.plant) return this.message("choose_plant");
    const plant = this._plant();
    if (!plant) return this.message("plant_missing");
    const compact = config.display === "compact";
    return html`<ha-card class="plant ${compact ? "compact" : ""}">
      ${this.renderDetails(plant, {
        name: config.name,
        compact,
        showBars: config.show_bars,
        showFacts: config.show_facts,
        showTasks: config.show_tasks,
        hidePhoto: config.hide_photo,
        hideSpecies: config.hide_species,
      })}
    </ha-card>`;
  }
}
