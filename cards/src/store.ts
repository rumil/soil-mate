// One websocket subscription per language, shared by every Soil Mate card on the page.

import type { CardData, Hass } from "./types";

type Listener = (data: CardData) => void;

/** Wait before trying again when the subscription fails (e.g. Home Assistant is still starting). */
export const RETRY_MS = 10000;

interface Subscription {
  language: string;
  hass: Hass;
  data?: CardData;
  listeners: Set<Listener>;
  stop?: Promise<() => Promise<void>>;
  timer?: ReturnType<typeof setTimeout>;
  retry?: ReturnType<typeof setTimeout>;
  onReady: () => void;
}

const subscriptions = new Map<string, Subscription>();

export function cardLanguage(hass: Hass): string {
  return hass.locale?.language ?? hass.language ?? "en";
}

function start(sub: Subscription): void {
  if (sub.retry) clearTimeout(sub.retry);
  sub.retry = undefined;
  const stop = sub.hass.connection.subscribeMessage<CardData>(
    (data) => {
      sub.data = data;
      for (const l of sub.listeners) l(data);
    },
    { type: "soil_mate/cards/subscribe", language: sub.language },
    { resubscribe: false }, // after a reconnect, ``onReady`` subscribes again (and retries)
  );
  sub.stop = stop;
  stop.catch(() => {
    if (sub.stop !== stop) return;
    sub.stop = undefined;
    if (sub.listeners.size) sub.retry = setTimeout(() => start(sub), RETRY_MS);
  });
}

function stopSubscription(sub: Subscription): void {
  const stop = sub.stop;
  sub.stop = undefined;
  stop?.then((unsubscribe) => unsubscribe()).catch(() => undefined);
}

/** Listen to Soil Mate's card data; returns the function that stops listening. */
export function subscribe(hass: Hass, listener: Listener): () => void {
  const language = cardLanguage(hass);
  let sub = subscriptions.get(language);
  if (!sub) {
    const created: Subscription = {
      language,
      hass,
      listeners: new Set(),
      onReady: () => {
        // Reconnected (e.g. Home Assistant restarted): subscribe anew.
        stopSubscription(created);
        start(created);
      },
    };
    hass.connection.addEventListener?.("ready", created.onReady);
    subscriptions.set(language, created);
    sub = created;
  }
  const current = sub;
  current.hass = hass;
  if (current.timer) {
    clearTimeout(current.timer);
    current.timer = undefined;
  }
  current.listeners.add(listener);
  if (current.data) listener(current.data);
  if (!current.stop && !current.retry) start(current);
  return () => {
    current.listeners.delete(listener);
    if (current.listeners.size) return;
    // Cards are re-created when a dashboard is edited: keep the subscription for a moment.
    current.timer = setTimeout(() => {
      if (current.listeners.size) return;
      if (current.retry) clearTimeout(current.retry);
      current.retry = undefined;
      stopSubscription(current);
      current.hass.connection.removeEventListener?.("ready", current.onReady);
      subscriptions.delete(language);
    }, 5000);
  };
}

/** Press a task's button; false when the task was already gone. */
export async function pressButton(hass: Hass, key: string, action: string): Promise<boolean> {
  const result = await hass.callWS<{ done: boolean }>({ type: "soil_mate/cards/action", key, action });
  return result.done;
}

/** For tests: forget every subscription. */
export function resetStore(): void {
  for (const sub of subscriptions.values()) {
    if (sub.timer) clearTimeout(sub.timer);
    if (sub.retry) clearTimeout(sub.retry);
  }
  subscriptions.clear();
}
