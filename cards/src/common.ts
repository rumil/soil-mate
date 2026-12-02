// Base class, styles and the task rows shared by the cards.

import { LitElement, css, html, nothing, type TemplateResult } from "lit";

import { taskIcon, text } from "./logic";
import { cardLanguage, pressButton, subscribe } from "./store";
import type { Button, CardData, Hass, TaskData } from "./types";

export const SAVED_FOR_MS = 2000;

interface Saved {
  /** ``saved`` while the call runs and after it worked; ``gone`` when the task was done already. */
  outcome: "saved" | "gone" | "failed";
  label: string;
  target: string;
}

/** A card that receives Soil Mate's data while it is on the page. */
export abstract class SoilMateElement<C extends object> extends LitElement {
  static override properties = {
    hass: { attribute: false },
    _config: { state: true },
    _data: { state: true },
    _open: { state: true },
    _saved: { state: true },
  };

  hass?: Hass;
  protected _config?: C;
  protected _data?: CardData;
  protected _open = new Set<string>();
  protected _saved = new Map<string, Saved>();
  private _stop?: () => void;
  private _language?: string;
  // Tasks as last shown, so a pressed task keeps its place while "Saved" shows.
  private _shown: TaskData[] = [];

  setConfig(config: C): void {
    this._config = { ...config };
  }

  override connectedCallback(): void {
    super.connectedCallback();
    this._listen();
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    this._stop?.();
    this._stop = undefined;
  }

  protected override updated(changed: Map<string, unknown>): void {
    if (!changed.has("hass") || !this.hass) return;
    if (this._stop && cardLanguage(this.hass) !== this._language) {
      this._stop(); // the user changed their language: the cards' words follow
      this._stop = undefined;
    }
    this._listen();
  }

  private _listen(): void {
    if (this._stop || !this.hass || !this.isConnected) return;
    this._language = cardLanguage(this.hass);
    this._stop = subscribe(this.hass, (data) => {
      this._data = data;
    });
  }

  protected moreInfo(entityId: string | null): void {
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  protected message(key: string): TemplateResult {
    return html`<ha-card><div class="message">${text(this._data, key)}</div></ha-card>`;
  }

  /** Current tasks plus the ones just pressed (shown as "Saved" for a moment), in shown order. */
  protected withSaved(tasks: TaskData[]): TaskData[] {
    const current = new Map(tasks.map((t) => [t.key, t]));
    const result: TaskData[] = [];
    for (const task of this._shown) {
      if (current.has(task.key)) result.push(current.get(task.key)!);
      else if (this._saved.has(task.key)) result.push(task);
    }
    for (const task of tasks) if (!result.includes(task)) result.push(task);
    this._shown = result;
    return result;
  }

  protected renderTask(task: TaskData, withTarget: boolean, showWhy = true): TemplateResult {
    const data = this._data!;
    const saved = this._saved.get(task.key);
    if (saved) {
      return html`<div class="task saved ${saved.outcome}">
        <ha-icon icon=${saved.outcome === "failed" ? "mdi:alert-circle-outline" : "mdi:check"}></ha-icon>
        <span>${text(data, saved.outcome === "saved" ? "saved" : saved.outcome === "gone" ? "already_done" : "not_saved", {
          button: saved.label,
          target: saved.target,
        })}</span>
      </div>`;
    }
    const open = this._open.has(task.key);
    const meta = [showWhy ? task.why : null, withTarget ? task.where : null].filter(Boolean).join(" · ");
    return html`<div class="task ${task.level}">
      <div class="icon"><ha-icon .icon=${taskIcon(task.type, task.reason)}></ha-icon></div>
      <div class="what">
        <div class="action">${withTarget ? `${task.action}: ${task.target}` : task.action}</div>
        ${meta ? html`<div class="meta">${meta}</div>` : nothing}
      </div>
      ${task.description
        ? html`<button
            class="more"
            aria-expanded=${open ? "true" : "false"}
            title=${text(data, "details")}
            aria-label=${text(data, "details")}
            @click=${() => this._toggle(task.key)}
          >
            <ha-icon icon="mdi:chevron-down"></ha-icon>
          </button>`
        : html`<span></span>`}
      ${open && task.description ? html`<div class="details">${task.description}</div>` : nothing}
      <div class="buttons">
        ${task.buttons.map(
          (button) =>
            html`<button class="btn ${button.primary ? "primary" : "secondary"}" @click=${() => this._press(task, button)}>
              ${button.primary ? html`<ha-icon icon="mdi:check"></ha-icon>` : nothing}${button.label}
            </button>`,
        )}
      </div>
    </div>`;
  }

  private _toggle(key: string): void {
    const open = new Set(this._open);
    if (open.has(key)) open.delete(key);
    else open.add(key);
    this._open = open;
  }

  private async _press(task: TaskData, button: Button): Promise<void> {
    if (!this.hass) return;
    const show = (outcome: Saved["outcome"]) => {
      const saved = new Map(this._saved);
      saved.set(task.key, { outcome, label: button.label, target: task.target });
      this._saved = saved;
    };
    show("saved");
    try {
      show((await pressButton(this.hass, task.key, button.action)) ? "saved" : "gone");
    } catch {
      show("failed"); // nothing was recorded: the task comes back with its buttons
    } finally {
      setTimeout(() => {
        const next = new Map(this._saved);
        next.delete(task.key);
        this._saved = next;
      }, SAVED_FOR_MS);
    }
  }
}

export const cardStyles = css`
  :host {
    --sm-critical: var(--error-color, #db4437);
    --sm-warning: var(--warning-color, #ffa600);
    --sm-info: var(--info-color, #039be5);
    --sm-ok: var(--success-color, #43a047);
    --sm-muted: var(--secondary-text-color, #727272);
    --sm-line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --sm-soft: var(--secondary-background-color, #f2f2f2);
  }
  ha-card {
    overflow: hidden;
  }
  .header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    padding: 12px 16px 4px;
  }
  .header h2 {
    margin: 0;
    font-size: var(--ha-card-header-font-size, 20px);
    font-weight: 400;
  }
  .count,
  .muted {
    color: var(--sm-muted);
    font-size: 13px;
  }
  .message,
  .empty {
    padding: 12px 16px 16px;
    color: var(--sm-muted);
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .empty ha-icon {
    color: var(--sm-ok);
  }
  .task {
    display: grid;
    grid-template-columns: 36px minmax(0, 1fr) auto;
    gap: 2px 12px;
    padding: 10px 16px;
    border-top: 1px solid var(--sm-line);
    align-items: center;
  }
  .task:first-child {
    border-top: 0;
  }
  .task.saved {
    display: flex;
    gap: 8px;
    color: var(--sm-ok);
    font-weight: 500;
  }
  .task.saved.failed {
    color: var(--sm-critical);
  }
  .icon {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    --mdc-icon-size: 20px;
  }
  .critical .icon {
    color: var(--sm-critical);
    background: color-mix(in srgb, var(--sm-critical) 14%, transparent);
  }
  .warning .icon {
    color: var(--sm-warning);
    background: color-mix(in srgb, var(--sm-warning) 16%, transparent);
  }
  .info .icon {
    color: var(--sm-info);
    background: color-mix(in srgb, var(--sm-info) 14%, transparent);
  }
  .what {
    min-width: 0;
  }
  .action {
    font-weight: 500;
  }
  .meta {
    color: var(--sm-muted);
    font-size: 13px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .more {
    border: 0;
    background: none;
    color: var(--sm-muted);
    width: 36px;
    height: 36px;
    border-radius: 50%;
    cursor: pointer;
    display: grid;
    place-items: center;
  }
  .more:hover {
    background: var(--sm-soft);
  }
  .more ha-icon {
    transition: transform 0.15s;
  }
  .more[aria-expanded="true"] ha-icon {
    transform: rotate(180deg);
  }
  .details {
    grid-column: 2 / 4;
    background: var(--sm-soft);
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    margin-top: 4px;
  }
  .buttons {
    grid-column: 2 / 4;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding-top: 6px;
  }
  .btn {
    border: 1px solid var(--primary-color);
    border-radius: 18px;
    padding: 5px 14px;
    font: inherit;
    font-weight: 500;
    cursor: pointer;
    display: inline-flex;
    gap: 6px;
    align-items: center;
    --mdc-icon-size: 16px;
  }
  .btn.primary {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
  }
  .btn.secondary {
    background: transparent;
    color: var(--primary-color);
  }
  .chip {
    display: inline-block;
    border-radius: 10px;
    padding: 1px 8px;
    font-size: 12px;
    font-weight: 500;
    color: var(--sm-muted);
    background: var(--sm-soft);
  }
  .chip.critical {
    color: var(--sm-critical);
    background: color-mix(in srgb, var(--sm-critical) 14%, transparent);
  }
  .chip.warning {
    color: var(--sm-warning);
    background: color-mix(in srgb, var(--sm-warning) 16%, transparent);
  }
  .chip.info {
    color: var(--sm-info);
    background: color-mix(in srgb, var(--sm-info) 14%, transparent);
  }
  .chip.ok {
    color: var(--sm-ok);
    background: color-mix(in srgb, var(--sm-ok) 14%, transparent);
  }
  .photo {
    background: var(--sm-soft) center / cover no-repeat;
    display: grid;
    place-items: center;
    color: var(--sm-muted);
  }
`;
