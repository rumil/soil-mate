import { css, html, nothing, type TemplateResult } from "lit";

import { SoilMateElement, cardStyles } from "./common";
import { agoText, decimal, nextText, numeric, percent, text, thresholdText, whenText } from "./logic";
import type { BarData, PlantData } from "./types";

export interface PlantConfig {
  type: string;
  plant?: string; // the plant's device
  name?: string;
  display?: "full" | "compact";
  show_bars?: boolean;
  show_facts?: boolean;
  show_tasks?: boolean;
  hide_photo?: boolean;
  hide_species?: boolean;
}

/** One plant: photo, status, bars and facts, its tasks with buttons. Layout after the flower card. */
export class SoilMatePlantCard extends SoilMateElement<PlantConfig> {
  static override styles = [
    cardStyles,
    css`
      .head {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr);
        gap: 14px;
        padding: 16px 16px 8px;
        align-items: center;
        cursor: pointer;
      }
      .photo {
        width: 88px;
        height: 88px;
        border-radius: 12px;
        --mdc-icon-size: 40px;
      }
      .compact .photo {
        width: 56px;
        height: 56px;
        --mdc-icon-size: 28px;
      }
      .name {
        font-size: 18px;
      }
      .species {
        color: var(--sm-muted);
        font-style: italic;
        font-size: 13px;
      }
      .head .chip {
        margin-top: 6px;
      }
      .bars {
        display: grid;
        gap: 10px;
        padding: 6px 16px 8px;
      }
      .bar-row {
        display: grid;
        grid-template-columns: 22px minmax(0, 1fr) 64px;
        gap: 4px 10px;
        align-items: center;
        cursor: pointer;
        --mdc-icon-size: 20px;
      }
      .bar-row ha-icon {
        color: var(--sm-muted);
      }
      .bar {
        height: 8px;
        border-radius: 4px;
        background: var(--sm-soft);
        position: relative;
      }
      .fill,
      .range {
        position: absolute;
        top: 0;
        bottom: 0;
        border-radius: 4px;
      }
      .range {
        background: color-mix(in srgb, var(--sm-ok) 22%, transparent);
      }
      .mark {
        position: absolute;
        top: -4px;
        bottom: -4px;
        width: 2px;
        background: var(--primary-text-color);
        opacity: 0.55;
      }
      .dot {
        position: absolute;
        top: -3px;
        width: 14px;
        height: 14px;
        margin-left: -7px;
        border-radius: 50%;
        border: 2px solid var(--card-background-color, #fff);
        box-sizing: border-box;
      }
      .value {
        text-align: right;
        font-variant-numeric: tabular-nums;
      }
      .note {
        grid-column: 2 / 4;
        color: var(--sm-muted);
        font-size: 12px;
      }
      .facts {
        display: flex;
        flex-wrap: wrap;
        gap: 4px 14px;
        padding: 4px 16px 12px;
        color: var(--sm-muted);
        font-size: 13px;
      }
      .facts b {
        color: var(--primary-text-color);
        font-weight: 500;
      }
      .tasks {
        border-top: 1px solid var(--sm-line);
      }
    `,
  ];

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
    const id = this._config?.plant;
    return this._data?.plants?.find((p) => p.device_id === id || p.id === id);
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
    const tasks = config.show_tasks === false ? [] : (data.tasks ?? []).filter((t) => t.plant_ids.includes(plant.id));
    const shown = this.withSaved(tasks);
    return html`<ha-card class=${compact ? "compact" : ""}>
      <div class="head" @click=${() => this.moreInfo(plant.status_entity)}>
        ${config.hide_photo
          ? html`<span></span>`
          : plant.photo
            ? html`<div class="photo" style="background-image: url('${plant.photo.url}')"></div>`
            : html`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`}
        <div>
          <div class="name">${config.name || plant.name}</div>
          ${compact || config.hide_species || !plant.species ? nothing : html`<div class="species">${plant.species}</div>`}
          <span class="chip ${plant.level}">${plant.status_label}</span>
        </div>
      </div>
      ${config.show_bars === false ? nothing : this._bars(plant, compact)}
      ${compact || config.show_facts === false ? nothing : this._facts(plant)}
      ${shown.length ? html`<div class="tasks">${shown.map((t) => this.renderTask(t, false))}</div>` : nothing}
    </ha-card>`;
  }

  private _bars(plant: PlantData, compact: boolean): TemplateResult {
    const data = this._data!;
    const rows: TemplateResult[] = [];
    if (plant.moisture !== null) {
      const color = plant.level === "critical" ? "--sm-critical" : plant.level === "warning" ? "--sm-warning" : "--sm-info";
      rows.push(
        this._row(
          "mdi:water",
          text(data, "soil_moisture"),
          `${plant.moisture}%`,
          html`<span class="fill" style="width: ${plant.moisture}%; background: var(${color})"></span>
            ${plant.threshold !== null ? html`<span class="mark" style="left: ${plant.threshold}%"></span>` : nothing}`,
          compact ? null : thresholdText(data, plant),
          plant.status_entity,
        ),
      );
    }
    if (!compact) for (const bar of plant.bars) rows.push(this._airBar(bar));
    if (!rows.length && !plant.has_sensor) {
      const next = nextText(data, plant);
      return html`<div class="facts">${text(data, "no_sensor")}${next ? html` · <b>${next}</b>` : nothing}</div>`;
    }
    return html`<div class="bars">${rows}</div>`;
  }

  private _airBar(bar: BarData): TemplateResult {
    const data = this._data!;
    const value = numeric(this.hass?.states[bar.entity_id]?.state);
    const min = bar.min ?? null;
    const max = bar.max ?? null;
    if (bar.kind === "air_temperature") {
      const low = (min ?? 15) - 10;
      const high = (max ?? 30) + 10;
      const good = value !== null && (min === null || value >= min) && (max === null || value <= max);
      return this._row(
        "mdi:thermometer",
        text(data, "air_temperature"),
        value === null ? "–" : `${decimal(data.language, value)} °C`,
        html`${min !== null && max !== null
          ? html`<span class="range" style="left: ${percent(min, low, high)}%; width: ${percent(max, low, high) - percent(min, low, high)}%"></span>`
          : nothing}
        ${value !== null
          ? html`<span class="dot" style="left: ${percent(value, low, high)}%; background: var(${good ? "--sm-ok" : "--sm-warning"})"></span>`
          : nothing}`,
        min !== null && max !== null ? text(data, "range", { min, max: `${max} °C` }) : null,
        bar.entity_id,
      );
    }
    const good = value !== null && (min === null || value >= min);
    return this._row(
      "mdi:water-percent",
      text(data, "air_humidity"),
      value === null ? "–" : `${Math.round(value)}%`,
      html`${min !== null ? html`<span class="range" style="left: ${min}%; width: ${100 - min}%"></span>` : nothing}
      ${value !== null
        ? html`<span class="fill" style="width: ${Math.min(100, value)}%; background: var(${good ? "--sm-ok" : "--sm-warning"})"></span>`
        : nothing}`,
      min !== null ? text(data, "range_from", { min: `${min}%` }) : null,
      bar.entity_id,
    );
  }

  private _row(
    icon: string,
    label: string,
    value: string,
    bar: TemplateResult,
    note: string | null,
    entityId: string | null,
  ): TemplateResult {
    return html`<div class="bar-row" title=${label} @click=${() => this.moreInfo(entityId)}>
      <ha-icon .icon=${icon}></ha-icon>
      <div class="bar">${bar}</div>
      <span class="value">${value}</span>
      ${note ? html`<span class="note">${note}</span>` : nothing}
    </div>`;
  }

  private _facts(plant: PlantData): TemplateResult | typeof nothing {
    const data = this._data!;
    const facts: [string, string][] = [];
    if (plant.last_watered) facts.push([text(data, "last_watered"), agoText(data, plant.last_watered)]);
    if (plant.next_fertilizing) facts.push([text(data, "fertilizer"), whenText(data, plant.next_fertilizing)]);
    if (plant.next_repotting) facts.push([text(data, "repotting"), whenText(data, plant.next_repotting)]);
    const next = plant.has_sensor ? nextText(data, plant) : null; // without a sensor: by the bars
    if (!facts.length && !next) return nothing;
    return html`<div class="facts">
      ${next ? html`<span><b>${next}</b></span>` : nothing}
      ${facts.map(([label, value]) => html`<span>${label}: <b>${value}</b></span>`)}
    </div>`;
  }
}

