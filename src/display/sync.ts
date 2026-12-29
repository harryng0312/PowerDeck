// Keeps Steam's display settings and the active profile in step, both ways.

import { DisplayContext, DisplayKey, DisplaySettings, DisplayValues } from "../types";
import { SteamDisplay } from "./steam";

export interface DisplayBackend {
  context(): Promise<DisplayContext>;
  record(profileId: string, values: DisplaySettings): Promise<boolean>;
  switchProfile(profileId: string): Promise<unknown>;
}

const KEYS: DisplayKey[] = ["frameLimit", "frameLimitOff", "refreshRate", "vrr"];

// Ticks to let Steam load a game's own settings before the profile's go on top.
const SETTLE_TICKS = 3;
// Ticks Steam gets to report a value we have just written.
const QUIET_TICKS = 2;

type Value = number | boolean;

// Steam only lets the user move a slider in one of these two states. A change
// outside it is Steam's own doing and is not saved.
function editable(key: DisplayKey, now: DisplayValues): boolean {
  if (key === "frameLimit") return !now.frameLimitOff;
  if (key === "refreshRate") return !!now.frameLimitOff;
  return true;
}

export function createDisplaySync(
  backend: DisplayBackend,
  steam: SteamDisplay,
  targetProfileId: (context: DisplayContext) => string,
) {
  let profileId: string | null = null;
  let settling = 0;
  // What the profile asked for and what Steam reported, when last dealt with.
  const applied: DisplaySettings = {};
  const last: DisplayValues = {};
  const pending: DisplayValues = {};
  const quiet: Partial<Record<DisplayKey, number>> = {};
  // Steam's value from before a profile wrote over it, to give back to a
  // profile that has nothing saved.
  const overrides: Partial<Record<DisplayKey, { before: Value; written: Value }>> = {};

  function write(key: DisplayKey, value: Value) {
    steam.write(key, value);
    quiet[key] = QUIET_TICKS;
    last[key] = value as never;
  }

  function apply(key: DisplayKey, want: Value | null, now: Value) {
    const override = overrides[key];
    applied[key] = want as never;
    last[key] = now as never;
    delete pending[key];
    delete quiet[key];
    if (want === null) {
      delete overrides[key];
      // Only undo our own write; anything else is a value Steam or the user chose.
      if (override && now === override.written && override.before !== now && override.before !== 0) {
        write(key, override.before);
      }
      return;
    }
    const ours = override && now === override.written;
    if (now !== want) {
      overrides[key] = { before: ours ? override.before : now, written: want };
      write(key, want);
    } else if (ours) {
      override.written = want;
    } else {
      delete overrides[key];
    }
  }

  async function tick(): Promise<void> {
    const context = await backend.context();
    const target = targetProfileId(context);
    if (target !== context.profile_id) {
      // A game or the power source changed and the backend has not caught up.
      profileId = null;
      await backend.switchProfile(target);
      return;
    }
    if (context.profile_id !== profileId) {
      profileId = context.profile_id;
      settling = SETTLE_TICKS;
      for (const key of KEYS) delete last[key];
      return;
    }
    if (settling > 0 && --settling > 0) return;

    const now = steam.read();
    for (const key of KEYS) {
      const value = now[key];
      if (value === undefined) {
        delete last[key];
        continue;
      }
      const want = context.settings[key] ?? null;
      if (last[key] === undefined || want !== applied[key]) {
        apply(key, want, value);
      } else if (quiet[key]) {
        if (--quiet[key]! === 0) last[key] = value as never;
      } else if (value === last[key] || value === 0 || !editable(key, now)) {
        last[key] = value as never;
        delete pending[key];
      } else if (pending[key] !== value) {
        // Saved on the next tick if it is still there.
        pending[key] = value as never;
      } else if (await backend.record(context.profile_id, { [key]: value })) {
        applied[key] = value as never;
        last[key] = value as never;
        delete pending[key];
        if (overrides[key]) overrides[key]!.written = value;
      }
    }
  }

  return { tick };
}
