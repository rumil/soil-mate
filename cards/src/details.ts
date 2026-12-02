// A plant's details: photo, species, status, soil and air bars, last care and its tasks with buttons.
// Shown by the plant card and by an opened tile of the plants card (D-090).

import { css, html, nothing, type TemplateResult } from "lit";

import { SoilMateElement } from "./common";
import { agoText, decimal, fertilizerNote, nextText, numeric, percent, text, thresholdText, whenText } from "./logic";
import type { BarData, PlantData } from "./types";

export interface DetailsOptions {
  name?: string;
  compact?: boolean;
  showBars?: boolean;
  showFacts?: boolean;
  showTasks?: boolean;
  hidePhoto?: boolean;
  hideSpecies?: boolean;
}

/** Styles of the details; every rule is inside an element of class ``plant``. */
export const detailStyles = css`
  .plant .head {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 14px;
    padding: 16px 16px 8px;
    align-items: center;
    cursor: pointer;
  }
  .plant .photo {
    width: 88px;
    height: 88px;
    border-radius: 12px;
    --mdc-icon-size: 40px;
  }
  .plant.compact .photo {
    width: 56px;
    height: 56px;
    --mdc-icon-size: 28px;
  }
  .plant .name {
    font-size: 18px;
  }
  .plant .species {
    color: var(--sm-muted);
    font-style: italic;
    font-size: 13px;
  }
  .plant .head .chip {
    margin-top: 6px;
  }
  .plant .bars {
    display: grid;
    gap: 10px;
    padding: 6px 16px 8px;
  }
  .plant .bar-row {
    display: grid;
    grid-template-columns: 22px minmax(0, 1fr) 64px;
    gap: 4px 10px;
    align-items: center;
    cursor: pointer;
    --mdc-icon-size: 20px;
  }
  .plant .bar-row ha-icon {
    color: var(--sm-muted);
  }
  .plant .bar {
    height: 8px;
    border-radius: 4px;
    background: var(--sm-soft);
    position: relative;
  }
  .plant .fill,
  .plant .range {
    position: absolute;
    top: 0;
    bottom: 0;
    border-radius: 4px;
  }
  .plant .range {
    background: color-mix(in srgb, var(--sm-ok) 22%, transparent);
  }
  .plant .mark {
    position: absolute;
    top: -4px;
    bottom: -4px;
    width: 2px;
    background: var(--primary-text-color);
    opacity: 0.55;
  }
  .plant .dot {
    position: absolute;
    top: -3px;
    width: 14px;
    height: 14px;
    margin-left: -7px;
    border-radius: 50%;
    border: 2px solid var(--card-background-color, #fff);
    box-sizing: border-box;
  }
  .plant .value {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .plant .note {
    grid-column: 2 / 4;
    color: var(--sm-muted);
    font-size: 12px;
  }
  .plant .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    padding: 4px 16px 12px;
    color: var(--sm-muted);
    font-size: 13px;
  }
  .plant .facts b {
    color: var(--primary-text-color);
    font-weight: 500;
  }
  .plant .tasks {
    border-top: 1px solid var(--sm-line);
  }
`;

/** A card that can show a plant's details (the plant card and the plants card). */
export abstract class PlantDetailsElement<C extends object> extends SoilMateElement<C> {
  /** The details' content; the caller wraps it in an element of class ``plant``. */
  protected renderDetails(plant: PlantData, options: DetailsOptions = {}): TemplateResult {
    const data = this._data!;
    const compact = options.compact ?? false;
    const tasks = options.showTasks === false ? [] : (data.tasks ?? []).filter((t) => t.plant_ids.includes(plant.id));
    const shown = this.withSaved(tasks);
    return html`<div class="head" @click=${() => this.moreInfo(plant.status_entity)}>
        ${options.hidePhoto
          ? html`<span></span>`
          : plant.photo
            ? html`<div class="photo" style="background-image: url('${plant.photo.url}')"></div>`
            : html`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`}
        <div>
          <div class="name">${options.name || plant.name}</div>
          ${compact || options.hideSpecies || !plant.species ? nothing : html`<div class="species">${plant.species}</div>`}
          <span class="chip ${plant.level}">${plant.status_label}</span>
        </div>
      </div>
      ${options.showBars === false ? nothing : this._bars(plant, compact)}
      ${compact || options.showFacts === false ? nothing : this._facts(plant)}
      ${shown.length ? html`<div class="tasks">${shown.map((t) => this.renderTask(t, false))}</div>` : nothing}`;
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
    if (!compact && plant.fertilizer) rows.push(this._fertilizerBar(plant));
    if (!rows.length && !plant.has_sensor) {
      const next = nextText(data, plant);
      return html`<div class="facts">${text(data, "no_sensor")}${next ? html` · <b>${next}</b>` : nothing}</div>`;
    }
    return html`<div class="bars">${rows}</div>`;
  }

  /** Estimated fertilizer in the soil (D-093): a bar and a word, no percentages. */
  private _fertilizerBar(plant: PlantData): TemplateResult {
    const data = this._data!;
    const fertilizer = plant.fertilizer!;
    const resting = fertilizer.resting && fertilizer.level !== "ok";
    const color = resting
      ? "--sm-muted"
      : fertilizer.level === "ok"
        ? "--sm-ok"
        : fertilizer.level === "low"
          ? "--sm-warning"
          : "--sm-critical";
    const share = Math.round((fertilizer.share ?? 0) * 100);
    const note = fertilizerNote(data, fertilizer);
    return this._row(
      fertilizer.kind === "long_acting" ? "mdi:pin-outline" : "mdi:bottle-tonic-outline",
      text(data, "fertilizer"),
      "",
      html`${fertilizer.share !== null
        ? html`<span class="fill" style="width: ${share}%; background: var(${color})"></span>`
        : nothing}`,
      `${text(data, "fertilizer")}: ${fertilizer.label}${note ? ` · ${note}` : ""}`,
      fertilizer.entity_id ?? null,
    );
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
