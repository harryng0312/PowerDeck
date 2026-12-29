import { useEffect, useState } from "react";
import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";

import { storedKey } from "../../display/keys";
import { DisplayPanel, readPanel, steamDisplay } from "../../display/steam";
import { useSettings } from "../../settings/SettingsProvider";
import { DisplayKey, DisplayValues } from "../../types";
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

// VRR takes any frame rate; otherwise only those the screen can pace.
function frameRates(panel: DisplayPanel, vrr: boolean, current: number): number[] {
  const all = Array.from({ length: panel.maxRate - MIN_FPS + 1 }, (_, i) => MIN_FPS + i);
  const offered = vrr || !panel.refreshRates.length
    ? all
    : all.filter((fps) => refreshRateFor(fps, panel.refreshRates) !== undefined);
  return offered.includes(current) ? offered : [...offered, current].sort((a, b) => a - b);
}

const NO_PANEL: DisplayPanel = {
  maxRate: 120, refreshRates: [], vrrCapable: true, vrrActive: false,
};

/** Steam's settings and screen, re-read while the section is on screen. */
function useSteam() {
  const [values, setValues] = useState<DisplayValues>(() => steamDisplay().read());
  const [panel, setPanel] = useState<DisplayPanel | null>(null);
  const [external, setExternal] = useState(
    () => !!(window as any).settingsStore?.settings?.bDisplayIsExternal,
  );
  useEffect(() => {
    let alive = true;
    const read = async () => {
      setValues(steamDisplay().read());
      try {
        const onExternal = await steamDisplay().external();
        const next = await readPanel();
        if (!alive) return;
        setExternal(onExternal);
        setPanel(next);
      } catch {}
    };
    read();
    const id = setInterval(read, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);
  return { values, external, panel: panel ?? NO_PANEL };
}

export function FrameLimitSection() {
  const { state, applySettings } = useSettings();
  const { values, external, panel } = useSteam();
  const [draft, setDraft] = useState<DisplayValues>({});

  useEffect(() => setDraft({}), [external]);

  useEffect(() => {
    if (!Object.keys(draft).length) return;
    const id = setTimeout(() => setDraft({}), DRAFT_MS);
    return () => clearTimeout(id);
  }, [draft]);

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
  const vrr = !!shown("vrr");
  const limit = shown("frameLimit") || panel.maxRate;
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
            description={`Display state: ${panel.vrrActive ? "VRR Enabled" : "VRR Disabled"}`}
            checked={vrr}
            onChange={(on) => change("vrr", on)}
          />
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}
