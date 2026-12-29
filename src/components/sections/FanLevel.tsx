import { useEffect, useState } from "react";
import { PanelSection, PanelSectionRow } from "@decky/ui";
import { FaFire, FaFan, FaMicrochip, FaStar, FaThermometerHalf } from "react-icons/fa";

import { getFanStatus } from "../../api";
import { useSettings } from "../../settings/SettingsProvider";
import type { FanControlState } from "../../types";
import { COLORS, InfoRow, LabeledSlider, coolingIcon } from "../shared";

const LEVEL_NAMES: { [level: string]: string } = {
  auto: "Auto",
  quiet: "Quiet",
  default: "Default",
  balanced: "Balanced",
  cooling: "Cooling",
  max: "Max",
};

const LEVEL_ICONS: { [level: string]: string } = {
  auto: "auto",
  quiet: "quiet",
  balanced: "moderate",
  cooling: "aggressive",
};

const POLL_MS = 2000;

export function FanLevelSection() {
  const { state, applySettings } = useSettings();
  const [live, setLive] = useState<FanControlState | null>(null);

  useEffect(() => {
    let alive = true;
    const poll = () =>
      getFanStatus()
        .then((status) => alive && setLive(status))
        .catch(() => {});
    poll();
    const timer = setInterval(poll, POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  if (!state) return null;

  const fan = live ?? state.capabilities.fan_control;
  const levels = fan.levels;
  const chosen = state.current_profile.fanLevel ?? "default";
  const level = levels.includes(chosen) ? chosen : "auto";
  const curve = fan.curves[level];

  return (
    <PanelSection title="Fan">
      <PanelSectionRow>
        <LabeledSlider
          label="Fan"
          value={levels.indexOf(level)}
          min={0}
          max={levels.length - 1}
          step={1}
          notches={levels.length}
          valueIcons={levels.map((name) => {
            if (name === "default") return <FaStar />;
            if (name === "max") return <FaFire />;
            return coolingIcon(LEVEL_ICONS[name] ?? "auto");
          })}
          displayValue={LEVEL_NAMES[level] ?? level}
          onChange={(v) => applySettings({ fanLevel: levels[v] })}
          description={
            curve
              ? curve.map(([temp, percent]) => `${temp}°:${percent}%`).join("  ")
              : "The device controls the fan"
          }
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, width: "100%" }}>
          <InfoRow
            icon={<FaThermometerHalf />}
            label="Temperature"
            value={fan.temp != null ? `${fan.temp}°C` : "-"}
          />
          <InfoRow icon={<FaFan />} label="Speed" value={fan.rpm != null ? `${fan.rpm} RPM` : "-"} />
          <InfoRow
            icon={<FaMicrochip />}
            label="Set by PowerDeck"
            value={fan.percent != null ? `${fan.percent}%` : "-"}
          />
          {fan.error && <div style={{ color: COLORS.statusError }}>{fan.error}</div>}
        </div>
      </PanelSectionRow>
    </PanelSection>
  );
}
