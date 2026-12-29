// Steam's Frame Limit, Disable Frame Limit, Refresh Rate and VRR, read and
// written through the same stores the Quick Access menu uses.

import { DisplayKey, DisplayValues } from "../types";

export interface SteamDisplay {
  /** Only the settings Steam currently offers. A number of 0 means "not set". */
  read(): DisplayValues;
  write(key: DisplayKey, value: number | boolean): void;
}

const CLIENT_SETTINGS = {
  frameLimit: "gamescope_app_target_framerate",
  frameLimitOff: "gamescope_disable_framelimit",
  refreshRate: "gamescope_display_refresh_rate",
};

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
    write(key, value) {
      if (key === "vrr") {
        win.SystemPerfStore?.SetVRREnabled(value);
        return;
      }
      win.settingsStore?.GetClientSetting(CLIENT_SETTINGS[key])[1](value);
    },
  };
}

export interface DisplayPanel {
  maxRate: number;
  refreshRates: number[];
  internal: boolean;
  vrrCapable: boolean;
  vrrActive: boolean;
}

/** The primary screen, or null if Steam has not said. */
export async function readPanel(win: any = window): Promise<DisplayPanel | null> {
  const state = await win.SystemDisplayManagerStore?.GetState?.();
  const displays: any[] = state?.displays ?? [];
  const display = displays.find((d) => d.is_primary) ?? displays.find((d) => d.is_enabled);
  if (!display) return null;
  const refreshRates: number[] = display.supported_refresh_rates ?? [];
  return {
    maxRate: display.refresh_rate_max || Math.max(0, ...refreshRates) || 120,
    refreshRates,
    internal: display.is_internal ?? true,
    vrrCapable: !!display.is_vrr_capable,
    vrrActive: !!display.is_vrr_output_active,
  };
}
