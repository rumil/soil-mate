// Data the integration sends over the websocket (custom_components/soil_mate/cards.py).

export type Level = "critical" | "warning" | "info" | "ok" | "none";

export interface Button {
  action: "done" | "dry" | "moist";
  label: string;
  primary: boolean;
}

export interface TaskData {
  key: string;
  type: string;
  reason: string | null;
  level: "critical" | "warning" | "info";
  due: string;
  action: string;
  target: string;
  why: string | null;
  description: string | null;
  plant_ids: string[];
  device_ids: string[];
  buttons: Button[];
}

export interface UpcomingData {
  date: string;
  type: string;
  action: string;
  target: string;
  plant_ids: string[];
  device_ids: string[];
}

export interface BarData {
  kind: "air_temperature" | "air_humidity";
  entity_id: string;
  min: number | null;
  max?: number | null;
}

export interface PlantData {
  id: string;
  device_id: string | null;
  name: string;
  species: string | null;
  status: string;
  status_label: string;
  level: Level;
  status_entity: string | null;
  has_sensor: boolean;
  moisture: number | null;
  threshold: number | null;
  threshold_kind: "learned" | "manual" | "fallback" | null;
  next: { kind: "water" | "check"; date: string } | null;
  last_watered: string | null;
  next_fertilizing: string | null;
  next_repotting: string | null;
  bars: BarData[];
  fertilizer?: FertilizerData | null;
  photo: { url: string; source: string } | null;
}

/** Estimated fertilizer in the soil (D-093): the share left and a word for it. */
export interface FertilizerData {
  level: "ok" | "low" | "empty" | "unknown";
  label: string;
  share: number | null;
  days_left: number | null;
  resting: boolean;
  kind: "liquid" | "long_acting";
  ec: "used" | "no_response" | "low_ec" | "waiting" | "no_sensor";
  entity_id?: string | null;
}

export interface CardData {
  error?: "not_set_up";
  language: string;
  task_language?: string;
  texts: Record<string, string>;
  today?: string;
  plants?: PlantData[];
  tasks?: TaskData[];
  upcoming?: UpcomingData[];
}

// The parts of Home Assistant's frontend object the cards use.
export interface HassEntity {
  state: string;
  attributes: Record<string, unknown>;
}

export interface Hass {
  language: string;
  locale?: { language: string };
  states: Record<string, HassEntity>;
  // The entity registry as the frontend sees it (also for users without admin rights).
  entities?: Record<string, { device_id?: string | null }>;
  connection: {
    subscribeMessage<T>(
      callback: (message: T) => void,
      message: Record<string, unknown>,
      options?: { resubscribe?: boolean },
    ): Promise<() => Promise<void>>;
    addEventListener?(event: "ready", listener: () => void): void;
    removeEventListener?(event: "ready", listener: () => void): void;
  };
  callWS<T>(message: Record<string, unknown>): Promise<T>;
}

// The filter shared by the cards: plants (devices) chosen in the editor.
export interface FilterConfig {
  plants?: string[];
}
