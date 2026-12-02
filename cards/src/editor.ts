// One UI editor for all four cards, built on Home Assistant's own form (ha-form with selectors).

import { LitElement, html } from "lit";

import { subscribe } from "./store";
import type { CardData, Hass } from "./types";

type Schema = Record<string, unknown>[];

const FILTERS: Schema = [
  { name: "area", selector: { area: { multiple: true } } },
  { name: "plants", selector: { device: { integration: "soil_mate", multiple: true } } },
];

const SCHEMAS: Record<string, (texts: Record<string, string>) => Schema> = {
  "custom:soil-mate-tasks-card": () => [
    { name: "title", selector: { text: {} } },
    ...FILTERS,
    { name: "show_why", default: true, selector: { boolean: {} } },
    { name: "max_items", selector: { number: { min: 0, max: 50, mode: "box" } } },
  ],
  "custom:soil-mate-upcoming-card": () => [
    { name: "title", selector: { text: {} } },
    ...FILTERS,
    { name: "days", default: 7, selector: { number: { min: 1, max: 14, mode: "slider" } } },
  ],
  "custom:soil-mate-plants-card": (texts) => [
    { name: "title", selector: { text: {} } },
    ...FILTERS,
    { name: "columns", selector: { number: { min: 0, max: 6, mode: "box" } } },
    { name: "hide_photo", selector: { boolean: {} } },
    {
      name: "on_click",
      default: "more_info",
      selector: {
        select: {
          mode: "list",
          options: [
            { value: "expand", label: texts.on_click_expand ?? "Show the details below the tile" },
            { value: "more_info", label: texts.on_click_more_info ?? "Open Home Assistant's dialog" },
          ],
        },
      },
    },
  ],
  "custom:soil-mate-plant-card": (texts) => [
    { name: "plant", required: true, selector: { device: { integration: "soil_mate" } } },
    {
      name: "display",
      selector: {
        select: {
          mode: "list",
          options: [
            { value: "full", label: texts.display_full ?? "Full" },
            { value: "compact", label: texts.display_compact ?? "Compact" },
          ],
        },
      },
    },
    { name: "show_bars", default: true, selector: { boolean: {} } },
    { name: "show_facts", default: true, selector: { boolean: {} } },
    { name: "show_tasks", default: true, selector: { boolean: {} } },
    { name: "hide_photo", selector: { boolean: {} } },
    { name: "hide_species", selector: { boolean: {} } },
  ],
};

export class SoilMateCardEditor extends LitElement {
  static override properties = {
    hass: { attribute: false },
    _config: { state: true },
    _data: { state: true },
  };

  hass?: Hass;
  private _config?: Record<string, unknown>;
  private _data?: CardData;
  private _stop?: () => void;

  setConfig(config: Record<string, unknown>): void {
    this._config = config;
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    this._stop?.();
    this._stop = undefined;
  }

  protected override updated(): void {
    if (!this._stop && this.hass) this._stop = subscribe(this.hass, (data) => (this._data = data));
  }

  override render() {
    if (!this.hass || !this._config) return html``;
    const texts = this._data?.texts ?? {};
    const schema = (SCHEMAS[String(this._config.type)] ?? SCHEMAS["custom:soil-mate-tasks-card"])(texts);
    const data = Object.fromEntries(
      schema.map((field) => [field.name, this._config![field.name as string] ?? field.default]),
    );
    return html`<ha-form
      .hass=${this.hass}
      .data=${{ ...this._config, ...data }}
      .schema=${schema}
      .computeLabel=${(field: { name: string }) => texts[`editor_${field.name}`] ?? field.name}
      @value-changed=${this._changed}
    ></ha-form>`;
  }

  private _changed(event: CustomEvent<{ value: Record<string, unknown> }>): void {
    event.stopPropagation();
    const config: Record<string, unknown> = { type: this._config?.type };
    for (const [key, value] of Object.entries(event.detail.value)) {
      if (key === "type" || value === "" || value === undefined || (Array.isArray(value) && !value.length)) continue;
      config[key] = value;
    }
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }
}
