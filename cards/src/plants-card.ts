import { css, html, nothing } from "lit";

import { SoilMateElement, cardStyles } from "./common";
import { PlantDetailsElement, detailStyles } from "./details";
import { filterPlants, nextText, text } from "./logic";
import type { FilterConfig, PlantData } from "./types";

export interface PlantsConfig extends FilterConfig {
  type: string;
  title?: string;
  columns?: number;
  hide_photo?: boolean;
  /** What a click on a tile does: open Home Assistant's dialog (also when unset) or open the
   * plant's details below the tile's row. */
  on_click?: "more_info" | "expand";
}

/** Tiles of the plants: photo, status, moisture and when to water. A click shows the details. */
export class SoilMatePlantsCard extends PlantDetailsElement<PlantsConfig> {
  static override properties = { ...SoilMateElement.properties, _expanded: { state: true } };

  /** The plant whose details are open below its row. */
  protected _expanded?: string;
  private _scroll = false;

  static override styles = [
    cardStyles,
    detailStyles,
    css`
      .tiles {
        display: grid;
        grid-template-columns: repeat(var(--sm-columns, auto-fill), minmax(118px, 1fr));
        /* The full-width details follow the tile; the tiles after it fill its row first. */
        grid-auto-flow: row dense;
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
      .tile[aria-expanded="true"] {
        border-color: var(--primary-color);
        box-shadow: 0 0 0 1px var(--primary-color);
      }
      .tile .photo {
        aspect-ratio: 4 / 3;
        --mdc-icon-size: 32px;
      }
      .body {
        padding: 8px 10px 10px;
      }
      .tile .name {
        font-weight: 500;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .tile .chip {
        margin: 4px 0 2px;
        max-width: 100%;
        box-sizing: border-box;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .tile .bar {
        height: 5px;
        border-radius: 3px;
        background: var(--sm-soft);
        position: relative;
        margin: 5px 0 3px;
      }
      .tile .bar span {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 3px;
        background: var(--sm-info);
      }
      .tile .bar i {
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
      .panel {
        grid-column: 1 / -1;
        position: relative;
        border: 1px solid var(--primary-color);
        border-radius: 10px;
        overflow: hidden;
        scroll-margin: 8px;
      }
      .panel .head {
        padding-right: 52px;
      }
      .close {
        position: absolute;
        top: 6px;
        right: 6px;
        border: 0;
        background: none;
        color: var(--sm-muted);
        width: 40px;
        height: 40px;
        border-radius: 50%;
        cursor: pointer;
        display: grid;
        place-items: center;
      }
      .close:hover {
        background: var(--sm-soft);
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
    return { type: "custom:soil-mate-plants-card", on_click: "expand" };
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
      <div class="tiles" style=${columns}>
        ${plants.map((p) => html`${this._tile(p, showPhotos)}${this._expanded === p.id ? this._panel(p, showPhotos) : nothing}`)}
      </div>
      ${showPhotos && plants.some((p) => p.photo) ? html`<div class="footer">${text(data, "photos")}</div>` : nothing}
    </ha-card>`;
  }

  protected override updated(changed: Map<string, unknown>): void {
    super.updated(changed);
    if (!this._scroll) return;
    this._scroll = false;
    const panel = this.shadowRoot?.querySelector(".panel");
    panel?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }

  private _click(plant: PlantData): void {
    if (this._config?.on_click !== "expand") {
      this.moreInfo(plant.status_entity);
      return;
    }
    this._expanded = this._expanded === plant.id ? undefined : plant.id;
    this._scroll = this._expanded !== undefined;
  }

  private _panel(plant: PlantData, showPhoto: boolean) {
    const data = this._data!;
    return html`<div class="panel plant" id="details-${plant.id}">
      ${this.renderDetails(plant, { hidePhoto: !showPhoto })}
      <button
        class="close"
        title=${text(data, "close")}
        aria-label=${text(data, "close")}
        @click=${() => (this._expanded = undefined)}
      >
        <ha-icon icon="mdi:chevron-up"></ha-icon>
      </button>
    </div>`;
  }

  private _tile(plant: PlantData, showPhoto: boolean) {
    const data = this._data!;
    const next = nextText(data, plant);
    const expanding = this._config?.on_click === "expand";
    return html`<button
      class="tile"
      aria-expanded=${expanding ? (this._expanded === plant.id ? "true" : "false") : nothing}
      aria-controls=${expanding && this._expanded === plant.id ? `details-${plant.id}` : nothing}
      @click=${() => this._click(plant)}
    >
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
