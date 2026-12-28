import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";

import { useSettings } from "../../settings/SettingsProvider";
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
  // Without a value of its own a profile follows the other power source
  // ("derived") or leaves the BIOS limit in place ("firmware"). The first
  // drag commits a value into the profile and it stops following.
  const { watts, source } = state.capabilities.tdp;
  const managed = profileTdp != null;
  const onBattery = state.current_profile_id.endsWith("_battery");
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
  // sPPT can never exceed fPPT: whichever is dragged past pushes the other.
  const setSlowPpt = (watts: number) =>
    applySettings({
      slowPptOffset: watts - tdp,
      ...(watts > fast ? { fastPptOffset: watts - tdp } : {}),
    });
  const setFastPpt = (watts: number) =>
    applySettings({
      fastPptOffset: watts - tdp,
      ...(watts < slow ? { slowPptOffset: watts - tdp } : {}),
    });
  const pptSlider = (
    label: string,
    value: number,
    ceiling: number,
    onChange: (watts: number) => void
  ) => (
    <PanelSectionRow>
      {tdp < ceiling ? (
        <LabeledSlider
          label={label}
          value={value}
          min={tdp}
          max={ceiling}
          step={1}
          displayValue={`${value} Watts (+${value - tdp})`}
          onChange={onChange}
          description={`Range: ${tdp}-${ceiling}W`}
        />
      ) : (
        // Nothing left to choose. Rendering a slider here would let a touch
        // overwrite the stored offset with a meaningless one.
        <div style={{ padding: "8px 0", fontSize: 12, color: "#aaa" }}>
          {label}: {value} Watts (chip limit)
        </div>
      )}
    </PanelSectionRow>
  );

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
              : `${tdp} Watts (${source === "derived" ? "auto" : "firmware"})`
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
            <>
              {pptSlider("sPPT (slow)", slow, slowMax, setSlowPpt)}
              {pptSlider("fPPT (fast)", fast, fastMax, setFastPpt)}
            </>
          )}
        </>
      )}
      {!softMode && (
        <>
          <PanelSectionRow>
            <ToggleField
              label="Custom TDP Range"
              checked={range.enabled}
              onChange={(v) => setTdpRange(v as boolean, range.min, range.max)}
              description="Applies to every profile"
            />
          </PanelSectionRow>
          {range.enabled && (
            <>
              <PanelSectionRow>
                <LabeledSlider
                  label="TDP Min"
                  value={range.min}
                  min={range.floor}
                  max={range.max}
                  step={1}
                  displayValue={`${range.min} Watts`}
                  onChange={(value) => setTdpRange(true, value, range.max)}
                  description={`Range: ${range.floor}-${range.max}W`}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <LabeledSlider
                  label="TDP Max"
                  value={range.max}
                  min={range.min}
                  max={limits.max}
                  step={1}
                  displayValue={`${range.max} Watts`}
                  onChange={(value) => setTdpRange(true, range.min, value)}
                  description={`Range: ${range.min}-${limits.max}W`}
                />
              </PanelSectionRow>
            </>
          )}
        </>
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
