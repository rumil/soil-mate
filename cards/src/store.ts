// One websocket subscription per language, shared by every Soil Mate card on the page.

import type { CardData, Hass } from "./types";

type Listener = (data: CardData) => void;

interface Subscription {
  data?: CardData;
  listeners: Set<Listener>;
  unsubscribe?: Promise<() => Promise<void>>;
  timer?: ReturnType<typeof setTimeout>;
}

const subscriptions = new Map<string, Subscription>();

export function cardLanguage(hass: Hass): string {
  return hass.locale?.language ?? hass.language ?? "en";
}

/** Listen to Soil Mate's card data; returns the function that stops listening. */
export function subscribe(hass: Hass, listener: Listener): () => void {
  const language = cardLanguage(hass);
  let sub = subscriptions.get(language);
  if (!sub) {
    sub = { listeners: new Set() };
    subscriptions.set(language, sub);
  }
  const current = sub;
  if (current.timer) {
    clearTimeout(current.timer);
    current.timer = undefined;
  }
  current.listeners.add(listener);
  if (current.data) listener(current.data);
  if (!current.unsubscribe) {
    current.unsubscribe = hass.connection.subscribeMessage<CardData>(
      (data) => {
        current.data = data;
        for (const l of current.listeners) l(data);
      },
      { type: "soil_mate/cards/subscribe", language },
    );
    current.unsubscribe.catch(() => {
      current.unsubscribe = undefined; // e.g. the integration is not loaded yet: retry next time
    });
  }
  return () => {
    current.listeners.delete(listener);
    if (current.listeners.size) return;
    // Cards are re-created when a dashboard is edited: keep the subscription for a moment.
    current.timer = setTimeout(() => {
      if (current.listeners.size) return;
      current.unsubscribe?.then((stop) => stop()).catch(() => undefined);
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
  subscriptions.clear();
}
