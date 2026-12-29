// Steam's Frame Limit, Disable Frame Limit, Refresh Rate and VRR, read and
// written through the same stores the Quick Access menu uses.

import { findModuleExport } from "@decky/ui";

import { DisplayKey, DisplayValues } from "../types";

export interface SteamDisplay {
  /** Only the settings Steam currently offers. A number of 0 means "not set". */
  read(): DisplayValues;
  /** Whether the screen in use is an external one. */
  external(): Promise<boolean>;
  write(key: DisplayKey, value: number | boolean): void;
}

const CLIENT_SETTINGS = {
  frameLimit: "gamescope_app_target_framerate",
  frameLimitOff: "gamescope_disable_framelimit",
  refreshRate: "gamescope_display_refresh_rate",
};

async function displayState(win: any): Promise<any> {
  try {
    return await win.SystemDisplayManagerStore?.GetState?.();
  } catch {
    return null;
  }
}

function primaryDisplay(state: any): any {
  const displays: any[] = state?.displays ?? [];
  return displays.find((d) => d.is_primary) ?? displays.find((d) => d.is_enabled);
}

// Decided the way Steam's own frame limit code decides it.
function onExternalScreen(win: any, state: any): boolean {
  const internal = primaryDisplay(state)?.is_internal;
  if (internal == null || !state.is_mode_switching_supported) {
    return !!win.settingsStore?.settings?.bDisplayIsExternal;
  }
  return !internal;
}

export function steamDisplay(win: any = window): SteamDisplay {
  return {
    read() {
      const values: DisplayValues = {};
      const client = win.settingsStore?.clientSettings;
      if (client?.gamescope_enable_app_target_framerate) {
        values.frameLimit = client.gamescope_app_target_framerate ?? 0;
        values.frameLimitOff = !!client.gamescope_disable_framelimit;
        values.refreshRate = client.gamescope_display_refresh_rate ?? 0;
      }
      const perf = win.SystemPerfStore;
      if (perf?.msgLimits?.is_vrr_supported && perf.msgSettingsPerApp) {
        values.vrr = !!perf.msgSettingsPerApp.is_vrr_enabled;
      }
      return values;
    },
    async external() {
      return onExternalScreen(win, await displayState(win));
    },
    write(key, value) {
      if (key === "vrr") {
        win.SystemPerfStore?.SetVRREnabled(value);
        return;
      }
      win.settingsStore?.GetClientSetting(CLIENT_SETTINGS[key])[1](value);
    },
  };
}

// The service Steam's own frame limit slider gets its choices from. Looked for
// until found; Steam has no public way to reach it.
let gamescopeService: any;

async function gamescopeState(): Promise<any> {
  try {
    gamescopeService ??= findModuleExport(
      (e: any) => e?.GetStateHandler?.name === "Gamescope.GetState#1",
    );
    const reply = await gamescopeService?.GetState({});
    return reply?.BSuccess() ? reply.Body().toObject().state : null;
  } catch {
    return null;
  }
}

export interface DisplayPanel {
  maxRate: number;
  refreshRates: number[];
  /** Steam's own frame limit choices; empty if it could not be asked. */
  frameRates: number[];
  /** Whether Steam's own source says the refresh rate can be changed. */
  refreshSwitching: boolean;
  vrrCapable: boolean;
  vrrActive: boolean;
  /** What the two sources said, for the plugin's log. */
  reported: { gamescope: any; displayManager: any };
}

/** The screen in use, or null if Steam has not said. */
export async function readPanel(win: any = window): Promise<DisplayPanel | null> {
  const service = await gamescopeState();
  const screen = service?.active_display_info ?? null;
  const display = primaryDisplay(await displayState(win)) ?? null;
  if (!screen && !display) return null;
  // Gamescope first: the display manager can report fewer rates than Steam's
  // slider offers.
  const refreshRates: number[] =
    screen?.supported_refresh_rates ?? display?.supported_refresh_rates ?? [];
  const frameRates: number[] = screen?.supported_frame_rates ?? [];
  return {
    // Rounded: a 119.88 Hz screen is offered as 120.
    maxRate: frameRates.length
      ? Math.max(...frameRates)
      : Math.round(Math.max(display?.refresh_rate_max ?? 0, ...refreshRates)) || 120,
    refreshRates,
    frameRates,
    refreshSwitching: !!service?.is_refresh_rate_switching_supported,
    vrrCapable: !!(display ?? screen).is_vrr_capable,
    vrrActive: !!display?.is_vrr_output_active,
    reported: {
      gamescope: screen,
      displayManager: display && {
        is_internal: display.is_internal,
        refresh_rate_min: display.refresh_rate_min,
        refresh_rate_max: display.refresh_rate_max,
        supported_refresh_rates: display.supported_refresh_rates,
      },
    },
  };
}
