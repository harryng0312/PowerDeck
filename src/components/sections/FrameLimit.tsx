import { useEffect, useState } from "react";
import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";

import { getPanelRefresh, logDisplayInfo } from "../../api";
import { storedKey } from "../../display/keys";
import { DisplayPanel, readPanel, steamDisplay } from "../../display/steam";
import { useSettings } from "../../settings/SettingsProvider";
import { DisplayKey, DisplayValues, PanelRefresh } from "../../types";
import { LabeledSlider } from "../shared";

const MIN_FPS = 10;
const REFRESH_MS = 1000;
// How long a change made here is shown before Steam has reported it.
const DRAFT_MS = 3000;

// The refresh rate Steam pairs with a frame limit: the highest multiple of it
// that the screen offers.
function refreshRateFor(fps: number, rates: number[]): number | undefined {
  if (!rates.length) return undefined;
  for (let n = Math.min(Math.ceil(Math.max(...rates) / fps), 100); n > 0; n--) {
    if (rates.includes(fps * n)) return fps * n;
  }
  return undefined;
}

const range = (from: number, to: number) =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i);

// Steam's own list where it gave one; with VRR, every rate between its ends.
// Without a list, the rates the screen can pace.
function frameRates(panel: DisplayPanel, vrr: boolean, current: number): number[] {
  let offered = panel.frameRates;
  if (!offered.length) {
    const all = range(MIN_FPS, panel.maxRate);
    offered = vrr || !panel.refreshRates.length
      ? all
      : all.filter((fps) => refreshRateFor(fps, panel.refreshRates) !== undefined);
  } else if (vrr) {
    offered = range(offered[0], offered[offered.length - 1]);
  }
  return offered.includes(current) ? offered : [...offered, current].sort((a, b) => a - b);
}

const NO_PANEL: DisplayPanel = {
  maxRate: 120, refreshRates: [], frameRates: [], vrrCapable: true, vrrActive: false,
  reported: { gamescope: null, displayManager: null },
};

// The screen's own maximum, where Steam reports less than it can do and gave no
// list of its own. Its other rates cannot be trusted then either.
function withPanel(panel: DisplayPanel, hardware: PanelRefresh | null): DisplayPanel {
  if (!hardware || panel.frameRates.length) return panel;
  if (panel.refreshRates.length && hardware.max <= panel.maxRate) return panel;
  const refreshRates = hardware.min
    ? range(hardware.min, hardware.max)
    : [...new Set([...panel.refreshRates, hardware.max])];
  return { ...panel, maxRate: hardware.max, refreshRates };
}

// Temporary: shows on the device which source the slider was built from.
function rateSources(panel: DisplayPanel, hardware: PanelRefresh | null): string {
  const { gamescope, displayManager } = panel.reported;
  const top = (rates?: number[]) => (rates?.length ? Math.max(...rates) : "none");
  const screen = displayManager?.refresh_rate_max || top(displayManager?.supported_refresh_rates);
  const builtIn = hardware ? `${hardware.min ?? "?"}-${hardware.max}` : "none";
  const vrr = panel.vrrCapable ? "yes" : "no";
  return `Rates: gamescope ${top(gamescope?.supported_frame_rates)} · screen ${screen} · edid ${builtIn} · vrr ${vrr}`;
}

/** Steam's settings and screen, re-read while the section is on screen. */
function useSteam() {
  const [values, setValues] = useState<DisplayValues>(() => steamDisplay().read());
  const [panel, setPanel] = useState<DisplayPanel | null>(null);
  const [external, setExternal] = useState(
    () => !!(window as any).settingsStore?.settings?.bDisplayIsExternal,
  );
  const [hardware, setHardware] = useState<PanelRefresh | null>(null);
  useEffect(() => {
    let alive = true;
    const read = async () => {
      setValues(steamDisplay().read());
      try {
        const onExternal = await steamDisplay().external();
        const next = await readPanel();
        const found = await getPanelRefresh(onExternal);
        if (!alive) return;
        setExternal(onExternal);
        setPanel(next);
        setHardware(found);
      } catch {}
    };
    read();
    const id = setInterval(read, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);
  return { values, external, panel, hardware };
}

export function FrameLimitSection() {
  const { state, applySettings } = useSettings();
  const { values, external, panel: known, hardware } = useSteam();
  const reportedPanel = known ?? NO_PANEL;
  const panel = withPanel(reportedPanel, hardware);
  const [draft, setDraft] = useState<DisplayValues>({});

  useEffect(() => setDraft({}), [external]);

  useEffect(() => {
    if (!Object.keys(draft).length) return;
    const id = setTimeout(() => setDraft({}), DRAFT_MS);
    return () => clearTimeout(id);
  }, [draft]);

  // One log line each time Steam's answer changes, to see on the device what
  // the slider was built from.
  const report = known && values.frameLimit !== undefined
    ? JSON.stringify({ ...panel.reported, panel: hardware, current: values.frameLimit, max: panel.maxRate })
    : null;
  const source = report && JSON.stringify([known!.reported, hardware]);
  useEffect(() => {
    if (report) logDisplayInfo(JSON.parse(report)).catch(() => {});
  }, [source]);

  if (!state) return null;
  const hasLimit = values.frameLimit !== undefined;
  const hasVrr = values.vrr !== undefined && (external || panel.vrrCapable);
  if (!hasLimit && !hasVrr) return null;

  // What was just chosen here, else what Steam has, else what is saved.
  function shown<K extends DisplayKey>(key: K): NonNullable<DisplayValues[K]> | undefined {
    const stored = storedKey(key, external);
    const saved = stored ? state!.current_profile[stored] : undefined;
    return (draft[key] ?? values[key] ?? saved ?? undefined) as any;
  }
  const change = (key: DisplayKey, value: number | boolean) => {
    const stored = storedKey(key, external);
    if (!stored) return;
    setDraft((prev) => ({ ...prev, [key]: value }));
    applySettings({ [stored]: value });
  };

  const off = !!shown("frameLimitOff");
  // VRR left on for another screen does nothing on one without it.
  const vrr = panel.vrrCapable && !!shown("vrr");
  // Steam can still hold a limit set on a faster screen.
  const limit = Math.min(shown("frameLimit") || panel.maxRate, panel.maxRate);
  const rates = frameRates(panel, vrr, limit);
  const paired = vrr ? undefined : refreshRateFor(limit, panel.refreshRates);
  const screenRates = [...panel.refreshRates].sort((a, b) => a - b);
  const swapForRefresh = off && !external && screenRates.length > 1;
  const refresh = shown("refreshRate") || panel.maxRate;
  const refreshIndex = screenRates.reduce(
    (best, rate, i) => (Math.abs(rate - refresh) < Math.abs(screenRates[best] - refresh) ? i : best),
    0,
  );

  return (
    <PanelSection title={`Frame Limit (${external ? "external" : "built-in"} screen)`}>
      {hasLimit && !swapForRefresh && (
        <PanelSectionRow>
          <LabeledSlider
            label="Frame Limit"
            value={off ? rates.length - 1 : rates.indexOf(limit)}
            min={0}
            max={rates.length - 1}
            disabled={off}
            displayValue={off ? "Off" : paired ? `${limit} FPS (${paired} Hz)` : `${limit} FPS`}
            onChange={(i) => change("frameLimit", rates[i])}
          />
        </PanelSectionRow>
      )}
      {hasLimit && swapForRefresh && (
        <PanelSectionRow>
          <LabeledSlider
            label="Refresh Rate"
            value={refreshIndex}
            min={0}
            max={screenRates.length - 1}
            displayValue={`${screenRates[refreshIndex]} Hz`}
            onChange={(i) => change("refreshRate", screenRates[i])}
          />
        </PanelSectionRow>
      )}
      {hasLimit && (
        <PanelSectionRow>
          <ToggleField
            label="Disable Frame Limit"
            checked={off}
            onChange={(on) => change("frameLimitOff", on)}
          />
        </PanelSectionRow>
      )}
      {hasVrr && (
        <PanelSectionRow>
          <ToggleField
            label="Enable VRR"
            description={`Display state: ${
              !panel.vrrCapable ? "Not capable" : panel.vrrActive ? "VRR Enabled" : "VRR Disabled"
            }`}
            disabled={!panel.vrrCapable}
            checked={vrr}
            onChange={(on) => change("vrr", on)}
          />
        </PanelSectionRow>
      )}
      {hasLimit && (
        <PanelSectionRow>
          <div data-rate-sources style={{ fontSize: 10, opacity: 0.6 }}>
            {rateSources(reportedPanel, hardware)}
          </div>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}
