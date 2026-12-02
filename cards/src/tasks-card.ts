import { html, nothing } from "lit";

import { SoilMateElement, cardStyles } from "./common";
import { countText, filterTasks, text } from "./logic";
import type { FilterConfig } from "./types";

export interface TasksConfig extends FilterConfig {
  type: string;
  title?: string;
  show_why?: boolean;
  max_items?: number;
}

/** Tasks to do for all plants (or an area or chosen plants), with their buttons. */
export class SoilMateTasksCard extends SoilMateElement<TasksConfig> {
  static override styles = cardStyles;

  static getConfigElement(): HTMLElement {
    return document.createElement("soil-mate-card-editor");
  }

  static getStubConfig(): TasksConfig {
    return { type: "custom:soil-mate-tasks-card" };
  }

  getCardSize(): number {
    return 1 + (this._data?.tasks?.length ?? 1) * 2;
  }

  override render() {
    const data = this._data;
    const config = this._config;
    if (!data || !config) return html`<ha-card></ha-card>`;
    if (data.error) return this.message(data.error === "not_set_up" ? "not_set_up" : data.error);
    let tasks = filterTasks(data, config);
    const count = tasks.length;
    if (config.max_items) tasks = tasks.slice(0, config.max_items);
    const shown = this.withSaved(tasks);
    return html`<ha-card>
      <div class="header">
        <h2>${config.title || text(data, "tasks_title")}</h2>
        ${count ? html`<span class="count">${countText(data, count)}</span>` : nothing}
      </div>
      ${shown.length
        ? html`<div>${shown.map((t) => this.renderTask(t, true, config.show_why !== false))}</div>`
        : html`<div class="empty"><ha-icon icon="mdi:check-circle-outline"></ha-icon>${text(data, "nothing_to_do")}</div>`}
    </ha-card>`;
  }
}
