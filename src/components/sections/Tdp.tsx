import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";

import { useSettings } from "../../settings/SettingsProvider";
import { RangeSlider } from "../RangeSlider";
import { LabeledSlider } from "../shared";

interface TdpSectionProps {
  softMode?: boolean;
}

export function TdpSection({ softMode = false }: TdpSectionProps) {
  const { state, applySettings, setTdpRange } = useSettings();

  if (!state) return null;

  const profileTdp = state.current_profile.tdp;
  const limits = state.capabilities.tdp_limits;
  const range = state.capabilities.tdp_range;
  const min = softMode ? limits.min : range.slider_min;
  const max = softMode ? limits.max : range.slider_max;
  // Without a value of its own a profile follows the other power source, then
  // the Default profile, then a share of the BIOS limit. The first drag commits
  // a value into the profile and it stops following.
  const { watts, source } = state.capabilities.tdp;
  const managed = profileTdp != null;
  const onBattery = state.current_profile_id.endsWith("_battery");
  const sourceNames: Record<string, string> = {
    derived: "auto", reduced: "auto", inherited: "from Default",
  };
  const tdp = Math.min(Math.max(watts ?? limits.current ?? min, min), max);
  // A part can be rated to a burst figure it cannot hold indefinitely.
  // The 395 tops out at 120W cTDP but measures a 100W slow ceiling, so a
  // 120W selection is 120W burst and 100W sustained. Say so rather than
  // implying the sustained figure it is.
  const sustained =
    limits.slow_max != null && limits.slow_max < tdp ? limits.slow_max : tdp;

  const ppt = state.capabilities.ppt;
  const pptCustom = !!state.current_profile.pptCustom;
  const fast = ppt.fast ?? tdp;
  const slow = ppt.slow ?? tdp;
  const fastMax = ppt.fast_max ?? tdp;
  const slowMax = ppt.slow_max ?? tdp;
  // Offsets are stored, not watts, so both limits follow the TDP slider.
  // sPPT is the low knob and fPPT the high one.
  const setPpt = (changed: { low?: number; high?: number }) =>
    applySettings({
      ...(changed.low != null ? { slowPptOffset: changed.low - tdp } : {}),
      ...(changed.high != null ? { fastPptOffset: changed.high - tdp } : {}),
    });
  // A range that was switched off counts as no limit: the whole chip range.
  const rangeLow = range.enabled ? range.min : range.floor;
  const rangeHigh = range.enabled ? range.max : limits.max;

  return (
    <PanelSection title={softMode ? "TDP Control (Soft - Governor/EPP Mapping)" : "TDP Control"}>
      {softMode && (
        <PanelSectionRow>
          <div style={{ padding: "8px 0", fontSize: 12, color: "#aaa" }}>
            Hardware TDP control is unavailable (likely Secure Boot blocking ryzenadj).
            <br />
            The TDP slider below maps to CPU governor/EPP profiles instead of actual watts:
          </div>
        </PanelSectionRow>
      )}
      {softMode && (
        <PanelSectionRow>
          <div style={{ padding: "8px 0", fontSize: 11, color: "#666" }}>
            Battery Saver (Low TDP): powersave governor + power EPP<br />
            Balanced (Medium TDP): best available balanced governor (schedutil or powersave) + balance_power EPP<br />
            Performance (High TDP): performance governor + performance EPP
          </div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <LabeledSlider
          label="TDP"
          value={tdp}
          min={min}
          max={max}
          step={1}
          displayValue={
            source === "set"
              ? `${tdp} Watts`
              : `${tdp} Watts (${sourceNames[source] ?? source})`
          }
          onChange={(value) => applySettings({ tdp: value })}
          description={
            softMode
              ? "Mapped to governor + EPP"
              : managed
                ? sustained < tdp
                  ? `${tdp}W burst / ${sustained}W sustained. Range: ${min}-${max}W`
                  : `Range: ${min}-${max}W`
                : source === "derived"
                  ? `${onBattery ? "2/3 of plugged-in" : "3/2 of battery"} TDP. Move to set your own. Range: ${min}-${max}W`
                  : source === "inherited"
                    ? `From the Default profile. Move to set your own. Range: ${min}-${max}W`
                    : source === "reduced"
                      ? `Reduced from the firmware limit. Move to set your own. Range: ${min}-${max}W`
                      : source === "default"
                        ? `Firmware limit unreadable, using the default. Move to set. Range: ${min}-${max}W`
                        : `Not managed by PowerDeck - firmware limit. Move to set. Range: ${min}-${max}W`
          }
        />
      </PanelSectionRow>
      {!softMode && ppt.available && (
        <>
          <PanelSectionRow>
            <ToggleField
              label="Custom PPT"
              checked={pptCustom}
              onChange={(v) => applySettings({ pptCustom: v as boolean })}
              description={
                pptCustom
                  ? undefined
                  : source !== "firmware"
                    ? `Default: fPPT ${fast}W, sPPT ${slow}W`
                    : "Off - firmware values in use"
              }
            />
          </PanelSectionRow>
          {pptCustom && (
            <PanelSectionRow>
              {tdp < fastMax ? (
                <RangeSlider
                  low={slow}
                  high={fast}
                  min={tdp}
                  max={fastMax}
                  lowMax={slowMax}
                  names={{ low: "sPPT", high: "fPPT" }}
                  letters={{ low: "S", high: "F" }}
                  label={(knob, watts) =>
                    `${knob === "low" ? "sPPT" : "fPPT"}: ${watts}W (+${watts - tdp})`
                  }
                  caption={
                    slowMax < fastMax
                      ? `Range: ${tdp}W to sPPT ${slowMax}W / fPPT ${fastMax}W`
                      : `Range: ${tdp}-${fastMax}W`
                  }
                  onChange={setPpt}
                />
              ) : (
                // Nothing left to choose. Rendering a slider here would let a
                // touch overwrite the stored offsets with meaningless ones.
                <div style={{ padding: "8px 0", fontSize: 12, color: "#aaa" }}>
                  sPPT: {slow} Watts, fPPT: {fast} Watts (chip limit)
                </div>
              )}
            </PanelSectionRow>
          )}
        </>
      )}
      {!softMode && (
        <PanelSectionRow>
          <RangeSlider
            low={rangeLow}
            high={rangeHigh}
            min={range.floor}
            max={limits.max}
            names={{ low: "TDP Min", high: "TDP Max" }}
            letters={{ low: "L", high: "H" }}
            label={(knob, watts) => `TDP ${knob === "low" ? "Min" : "Max"}: ${watts}W`}
            caption={`Applies to every profile. Range: ${range.floor}-${limits.max}W`}
            onChange={(changed) =>
              setTdpRange(true, changed.low ?? rangeLow, changed.high ?? rangeHigh)
            }
          />
        </PanelSectionRow>
      )}
      {softMode && state.capabilities.tdp_control.method && (
        <PanelSectionRow>
          <div style={{ padding: "4px 0", fontSize: 11, color: "#666" }}>
            Method: {state.capabilities.tdp_control.method} - {state.capabilities.tdp_control.reason}
          </div>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}
