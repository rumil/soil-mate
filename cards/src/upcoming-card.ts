import { css, html } from "lit";

import { SoilMateElement, cardStyles } from "./common";
import { byDay, dayHeading, filterUpcoming, taskIcon, text } from "./logic";
import type { FilterConfig } from "./types";

export interface UpcomingConfig extends FilterConfig {
  type: string;
  title?: string;
  days?: number;
}

/** What comes up in the next days, grouped by day, without buttons. */
export class SoilMateUpcomingCard extends SoilMateElement<UpcomingConfig> {
  static override styles = [
    cardStyles,
    css`
      .list {
        padding: 0 16px 12px;
      }
      .day {
        color: var(--sm-muted);
        font-size: 12px;
        font-weight: 500;
        padding: 8px 0 2px;
      }
      .row {
        display: flex;
        gap: 10px;
        align-items: center;
        padding: 4px 0;
      }
      .dot {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        display: grid;
        place-items: center;
        background: var(--sm-soft);
        color: var(--sm-muted);
        flex: none;
        --mdc-icon-size: 16px;
      }
      .where {
        margin-left: auto;
        color: var(--sm-muted);
        font-size: 12px;
        white-space: nowrap;
      }
    `,
  ];

  static getConfigElement(): HTMLElement {
    return document.createElement("soil-mate-card-editor");
  }

  static getStubConfig(): UpcomingConfig {
    return { type: "custom:soil-mate-upcoming-card" };
  }

  getCardSize(): number {
    return 1 + Math.min(8, this._data?.upcoming?.length ?? 1);
  }

  override render() {
    const data = this._data;
    const config = this._config;
    if (!data || !config) return html`<ha-card></ha-card>`;
    if (data.error) return this.message("not_set_up");
    const days = Math.min(14, Math.max(1, config.days ?? 7));
    const groups = byDay(filterUpcoming(data, config, days));
    return html`<ha-card>
      <div class="header"><h2>${config.title || text(data, "upcoming_title")}</h2></div>
      ${groups.length
        ? html`<div class="list">
            ${groups.map(
              ([day, items]) => html`<div class="day">${dayHeading(data, day)}</div>
                ${items.map(
                  (item) => html`<div class="row">
                    <span class="dot"><ha-icon .icon=${taskIcon(item.type)}></ha-icon></span>
                    <span>${item.action}: ${item.target}</span>
                    ${item.where ? html`<span class="where">${item.where}</span>` : ""}
                  </div>`,
                )}`,
            )}
          </div>`
        : html`<div class="empty">${text(data, "nothing_coming")}</div>`}
    </ha-card>`;
  }
}
