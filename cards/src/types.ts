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
  where: string | null;
  description: string | null;
  plant_ids: string[];
  device_ids: string[];
  area_ids: string[];
  buttons: Button[];
}

export interface UpcomingData {
  date: string;
  type: string;
  action: string;
  target: string;
  where: string | null;
  plant_ids: string[];
  device_ids: string[];
  area_ids: string[];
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
  area_id: string | null;
  area: string | null;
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
  photo: { url: string; author: string | null; license: string; source: string } | null;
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

// Filters shared by the cards: areas and plants (devices) chosen in the editor.
export interface FilterConfig {
  area?: string | string[];
  plants?: string[];
}
