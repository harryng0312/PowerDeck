import { DisplayKey, DisplaySettings } from "../types";

// Where a profile keeps each value for an external screen. Steam has no
// refresh rate slider on one, so there is nothing to keep for it.
const EXTERNAL: Record<DisplayKey, keyof DisplaySettings | null> = {
  frameLimit: "frameLimitExternal",
  frameLimitOff: "frameLimitOffExternal",
  refreshRate: null,
  vrr: "vrrExternal",
};

export function storedKey(key: DisplayKey, external: boolean): keyof DisplaySettings | null {
  return external ? EXTERNAL[key] : key;
}
