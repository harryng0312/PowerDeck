export interface PowerProfile {
  tdp: number | null;
  /** gpd-fan level; "auto" leaves the fan to the device. */
  pptCustom?: boolean;
  fastPptOffset?: number | null;
  slowPptOffset?: number | null;
  cpuBoost: boolean;
  cpuCores: number;
  governor: string;
  fanProfile: string;
  smt: boolean;
  epp: string;
  gpuMode: string;
  gpuFreqMin: number;
  gpuFreqMax: number;
  gpuFreqFixed: number;
  wifiPowerSave?: boolean;
  usbAutosuspend?: boolean;
  pcieAspm?: boolean;
  pciRuntimePm?: boolean;
  platformProfile?: string;
  thermalPolicy?: number;
  pstateMode?: string;
  /** Steam's own display settings; null leaves Steam's value alone. */
  frameLimit?: number | null;
  frameLimitOff?: boolean | null;
  refreshRate?: number | null;
  vrr?: boolean | null;
  /** The same while an external screen is in use. */
  frameLimitExternal?: number | null;
  frameLimitOffExternal?: boolean | null;
  vrrExternal?: boolean | null;
}

/** What the EDID of the screen in use declares. */
export interface PanelRefresh {
  min: number | null;
  max: number;
}

export type DisplayKey = "frameLimit" | "frameLimitOff" | "refreshRate" | "vrr";
/** What Steam reports; a missing key is a setting Steam does not offer. */
export type DisplayValues = Partial<{
  frameLimit: number;
  frameLimitOff: boolean;
  refreshRate: number;
  vrr: boolean;
}>;
/** What a profile has saved. */
export type DisplaySettings = Pick<
  PowerProfile,
  DisplayKey | "frameLimitExternal" | "frameLimitOffExternal" | "vrrExternal"
>;
export type PowerSource = "ac" | "battery";

export interface DisplayContext {
  profile_id: string;
  ac_power: boolean;
  source_view: PowerSource | null;
  per_game: boolean;
  settings: DisplaySettings;
}

export interface RogAllyFanMode {
  speed: number | null;
  mode: number;
  label: string;
}

export interface RogAllyFanStatus {
  cpu_fan: RogAllyFanMode;
  gpu_fan: RogAllyFanMode;
}

export interface RogAllyControls {
  fan_control?: boolean;
  thermal_policy?: boolean;
  mcu_powersave?: boolean;
  power_limits?: boolean;
  platform_profiles?: boolean;
  battery_charge_limit?: boolean;
}

export interface RogAllyDeviceInfo {
  device_name: string;
  available_controls: RogAllyControls;
}

export interface PowerControlCapabilities {
  active_method: "platform_profile" | "native_tdp" | "none";
  platform_profile_available: boolean;
  platform_profile_choices: string[];
  native_tdp_available: boolean;
  reason: string;
}

export interface PStateModeCapabilities {
  current_mode: string;
  available_modes: string[];
  available_governors: string[];
  epp_available: boolean;
  epp_preferences: string[];
  mode_switch_supported: boolean;
}

export interface TdpRange {
  enabled: boolean;
  min: number;
  max: number;
  // Lowest value the Min slider offers.
  floor: number;
  // Bounds for the TDP slider itself: widened to fit the profile's TDP.
  slider_min: number;
  slider_max: number;
}

export interface PptState {
  available: boolean;
  fast?: number;
  slow?: number;
  fast_max?: number;
  slow_max?: number;
}

export interface TdpControlAvailability {
  available: boolean;
  method: string;
  has_soft_control: boolean;
  reason: string;
}

export interface ControllerMode {
  name: string;
  description: string;
}

export interface ControllerInfo {
  available: boolean;
  current_mode: string;
  dbus_mode: boolean;
  modes: string[];
}

export interface UpdateCheckResult {
  update_available: boolean;
  current_version: string;
  latest_version: string;
  download_url?: string;
  error?: string;
}

export interface UpdateStageResult {
  success: boolean;
  staged_path?: string;
  error?: string;
}

export interface UpdateStatus {
  update_available: boolean;
  latest_version: string | null;
  hours_since_last_check: number | null;
}

export interface UpdateStageResult {
  success: boolean;
  error?: string;
}

export interface DeviceInfo {
  // Why PowerDeck changes nothing on this machine, or null.
  locked: "secure_boot" | "intel" | null;
  device_name: string;
  cpu_name: string;
  tdp_min: number;
  tdp_max: number;
  cpu_core_count: number;
  max_cpu_cores: number;
  has_fan_control: boolean;
  supports_cpu_boost: boolean;
  cpu_boost_bios_disabled: boolean;
  supports_smt: boolean;
  supports_gpu_control: boolean;
  min_gpu_freq: number;
  max_gpu_freq: number;
  scalingDriver?: string;
  supports_wifi_power_save?: boolean;
  supports_usb_power_mgmt?: boolean;
  supports_pcie_aspm?: boolean;
  battery_charge_limit_available?: boolean;
  isJELOS?: boolean;
  powerControl?: PowerControlCapabilities;
  cpu_family?: string;
  cpu_series?: string;
  cpu_vendor?: string;
  form_factor?: string;
}

export interface FanControlState {
  available: boolean;
  levels: string[];
  /** [temperature, percent] points of each level. */
  curves: { [level: string]: [number, number][] };
  /** [temperature, percent] minimum of the custom curve. */
  custom_floor: [number, number][];
  level: string;
  percent: number | null;
  temp: number | null;
  rpm: number | null;
  error: string | null;
}

export interface BackendState {
  plugin_version: string;
  plugin_loader_restart_in_progress: boolean;
  device_info: DeviceInfo;
  ac_power: boolean;
  // The other source's profile the user chose to use, or null.
  source_view: PowerSource | null;
  per_game_profiles_enabled: boolean;
  update_status: UpdateStatus;
  defaults: {
    tdp: number;
    gpu_freq_min: number;
    gpu_freq_max: number;
  };
  capabilities: {
    governors: string[];
    governor: string | null;
    epp: string | null;
    gpu_mode: string | null;
    platform_profile: string | null;
    fan_profiles: string[];
    fan_control: FanControlState;
    tdp_limits: {
      min: number;
      max: number;
      current: number;
      fast_max?: number | null;
      slow_max?: number | null;
      burst_delta?: number | null;
    };
    // "derived": computed from the other power source; "inherited": from the
    // Default profile; "reduced": a share of the BIOS limit; "default": the
    // chip's fallback where the BIOS limit cannot be read; "firmware": no watts
    // are written.
    tdp: {
      watts: number | null;
      source: "set" | "derived" | "inherited" | "reduced" | "firmware" | "default";
    };
    tdp_range: TdpRange;
    ppt: PptState;
    tdp_control: TdpControlAvailability;
    pstate: PStateModeCapabilities | null;
    battery_charge_limit: number | null;
    usb_autosuspend: { [key: string]: boolean };
    pci_runtime_pm: { [key: string]: boolean };
    wifi_power_save: boolean | null;
    pcie_aspm_policy: string | null;
    controller: ControllerInfo;
    rog_ally: RogAllyDeviceInfo | null;
    rog_ally_platform_profile: string | null;
    rog_ally_thermal_policy: number | null;
    rog_ally_mcu_powersave: boolean | null;
    rog_ally_fan_status: RogAllyFanStatus | null;
  };
  current_profile_id: string;
  current_profile: PowerProfile;
}
