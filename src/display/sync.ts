// Keeps Steam's display settings and the active profile in step, both ways.

import { DisplayContext, DisplayKey, DisplaySettings, DisplayValues } from "../types";
import { storedKey } from "./keys";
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

type Overrides = Partial<Record<DisplayKey, { before: Value; written: Value }>>;

// Steam only lets the user move a slider in these states. A change outside them
// is Steam's own doing and is not saved.
function editable(key: DisplayKey, now: DisplayValues, external: boolean): boolean {
  if (key === "frameLimit") return !now.frameLimitOff;
  if (key === "refreshRate") return !external && !!now.frameLimitOff;
  return true;
}

export function createDisplaySync(
  backend: DisplayBackend,
  steam: SteamDisplay,
  targetProfileId: (context: DisplayContext) => string,
) {
  // The profile and screen last seen.
  let view: string | null = null;
  let settling = 0;
  // What the profile asked for and what Steam reported, when last dealt with.
  const applied: DisplaySettings = {};
  const last: DisplayValues = {};
  const pending: DisplayValues = {};
  const quiet: Partial<Record<DisplayKey, number>> = {};
  // Steam's value from before a profile wrote over it, to give back to a
  // profile that has nothing saved. One set per screen (built-in, external),
  // because Steam may keep a value for each.
  const overrides: [Overrides, Overrides] = [{}, {}];

  function write(key: DisplayKey, value: Value) {
    steam.write(key, value);
    quiet[key] = QUIET_TICKS;
    last[key] = value as never;
  }

  function apply(key: DisplayKey, want: Value | null, now: Value, screen: 0 | 1) {
    // A write of ours that is still showing, whichever screen it was made for:
    // Steam may carry one value across both.
    const ours = [overrides[screen][key], overrides[screen ? 0 : 1][key]]
      .find((o) => o?.written === now);
    applied[key] = want as never;
    last[key] = now as never;
    delete pending[key];
    delete quiet[key];
    if (want === null) {
      // Only undo our own write; anything else is a value Steam or the user chose.
      if (!ours) return;
      delete overrides[screen][key];
      if (ours.before !== now && ours.before !== 0) write(key, ours.before);
      return;
    }
    if (now !== want) {
      overrides[screen][key] = { before: ours ? ours.before : now, written: want };
      write(key, want);
    } else if (ours) {
      overrides[screen][key] = { before: ours.before, written: want };
    }
  }

  async function tick(): Promise<void> {
    const context = await backend.context();
    const target = targetProfileId(context);
    if (target !== context.profile_id) {
      // A game or the power source changed and the backend has not caught up.
      view = null;
      await backend.switchProfile(target);
      return;
    }
    const external = await steam.external();
    const seen = `${context.profile_id} ${external}`;
    if (seen !== view) {
      view = seen;
      settling = SETTLE_TICKS;
      for (const key of KEYS) delete last[key];
      return;
    }
    if (settling > 0 && --settling > 0) return;

    const screen = external ? 1 : 0;
    const now = steam.read();
    for (const key of KEYS) {
      const value = now[key];
      if (value === undefined) {
        delete last[key];
        continue;
      }
      const stored = storedKey(key, external);
      const want = stored ? context.settings[stored] ?? null : null;
      if (last[key] === undefined || want !== applied[key]) {
        apply(key, want, value, screen);
      } else if (quiet[key]) {
        if (--quiet[key]! === 0) last[key] = value as never;
      } else if (value === last[key] || value === 0 || !stored || !editable(key, now, external)) {
        last[key] = value as never;
        delete pending[key];
      } else if (pending[key] !== value) {
        // Saved on the next tick if it is still there.
        pending[key] = value as never;
      } else if (await backend.record(context.profile_id, { [stored]: value })) {
        applied[key] = value as never;
        last[key] = value as never;
        delete pending[key];
        const written = overrides[screen][key] ?? overrides[screen ? 0 : 1][key];
        if (written) overrides[screen][key] = { before: written.before, written: value };
      }
    }
  }

  return { tick };
}
