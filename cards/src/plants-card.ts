import { css, html, nothing } from "lit";

import { SoilMateElement, cardStyles } from "./common";
import { filterPlants, nextText, text } from "./logic";
import type { FilterConfig, PlantData } from "./types";

export interface PlantsConfig extends FilterConfig {
  type: string;
  title?: string;
  columns?: number;
  hide_photo?: boolean;
}

/** Tiles of the plants: photo, status, moisture and when to water. A click opens the details. */
export class SoilMatePlantsCard extends SoilMateElement<PlantsConfig> {
  static override styles = [
    cardStyles,
    css`
      .tiles {
        display: grid;
        grid-template-columns: repeat(var(--sm-columns, auto-fill), minmax(118px, 1fr));
        gap: 10px;
        padding: 4px 16px 12px;
      }
      .tile {
        border: 1px solid var(--sm-line);
        border-radius: 10px;
        overflow: hidden;
        background: none;
        color: inherit;
        font: inherit;
        text-align: left;
        padding: 0;
        cursor: pointer;
      }
      .tile:hover {
        border-color: var(--sm-muted);
      }
      .photo {
        aspect-ratio: 4 / 3;
        --mdc-icon-size: 32px;
      }
      .body {
        padding: 8px 10px 10px;
      }
      .name {
        font-weight: 500;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .chip {
        margin: 4px 0 2px;
        max-width: 100%;
        box-sizing: border-box;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .bar {
        height: 5px;
        border-radius: 3px;
        background: var(--sm-soft);
        position: relative;
        margin: 5px 0 3px;
      }
      .bar span {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 3px;
        background: var(--sm-info);
      }
      .bar i {
        position: absolute;
        top: -3px;
        bottom: -3px;
        width: 2px;
        background: var(--primary-text-color);
        opacity: 0.45;
      }
      .line {
        color: var(--sm-muted);
        font-size: 12px;
      }
      .footer {
        color: var(--sm-muted);
        font-size: 11px;
        padding: 0 16px 12px;
      }
    `,
  ];

  static getConfigElement(): HTMLElement {
    return document.createElement("soil-mate-card-editor");
  }

  static getStubConfig(): PlantsConfig {
    return { type: "custom:soil-mate-plants-card" };
  }

  getCardSize(): number {
    return 1 + Math.ceil((this._data?.plants?.length ?? 2) / 3) * 3;
  }

  override render() {
    const data = this._data;
    const config = this._config;
    if (!data || !config) return html`<ha-card></ha-card>`;
    if (data.error) return this.message("not_set_up");
    const plants = filterPlants(data, config);
    const showPhotos = !config.hide_photo;
    const columns = config.columns ? `--sm-columns: ${config.columns}` : "";
    return html`<ha-card>
      <div class="header"><h2>${config.title || text(data, "plants_title")}</h2></div>
      <div class="tiles" style=${columns}>${plants.map((p) => this._tile(p, showPhotos))}</div>
      ${showPhotos && plants.some((p) => p.photo) ? html`<div class="footer">${text(data, "photos")}</div>` : nothing}
    </ha-card>`;
  }

  private _tile(plant: PlantData, showPhoto: boolean) {
    const data = this._data!;
    const next = nextText(data, plant);
    return html`<button class="tile" @click=${() => this.moreInfo(plant.status_entity)}>
      ${showPhoto
        ? plant.photo
          ? html`<div class="photo" style="background-image: url('${plant.photo.url}')"></div>`
          : html`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`
        : nothing}
      <div class="body">
        <div class="name">${plant.name}</div>
        <span class="chip ${plant.level}">${plant.status_label}</span>
        ${plant.moisture !== null
          ? html`<div class="bar">
              <span style="width: ${plant.moisture}%"></span>
              ${plant.threshold !== null ? html`<i style="left: ${plant.threshold}%"></i>` : nothing}
            </div>`
          : nothing}
        <div class="line">
          ${[plant.moisture !== null ? `${plant.moisture}%` : plant.has_sensor ? null : text(data, "no_sensor"), next]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </div>
    </button>`;
  }
}
