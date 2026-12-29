import { useEffect, useState } from "react";
import { PanelSection, PanelSectionRow } from "@decky/ui";
import { FaFire, FaFan, FaMicrochip, FaSlidersH, FaStar, FaSun, FaThermometerHalf } from "react-icons/fa";

import { getFanStatus, setFanCurve, setFanLevel } from "../../api";
import { useSettings } from "../../settings/SettingsProvider";
import type { FanControlState } from "../../types";
import { FanCurveEditor } from "../FanCurveEditor";
import { COLORS, InfoRow, LabeledSlider, coolingIcon } from "../shared";

const LEVEL_NAMES: { [level: string]: string } = {
  auto: "Auto",
  quiet: "Quiet",
  default: "Default",
  balanced: "Balanced",
  cooling: "Cooling",
  max: "Max",
  custom: "Custom",
};

const LEVEL_ICONS: { [level: string]: string } = {
  auto: "auto",
  quiet: "quiet",
  balanced: "moderate",
};

const POLL_MS = 2000;

export function FanLevelSection() {
  const { state } = useSettings();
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
  const level = levels.includes(fan.level) ? fan.level : "auto";
  const curve = fan.curves[level];

  // One level for every game and power source, so it is not saved in a profile.
  const chooseLevel = (next: string) => {
    setLive((seen) => ({ ...(seen ?? fan), level: next }));
    setFanLevel(next)
      .then(() => getFanStatus())
      .then(setLive)
      .catch(() => {});
  };

  const saveCurve = (percents: number[]) => {
    // Show it now; the backend answers with the curve it will actually use.
    const withCurve = (values: number[]) => (seen: FanControlState | null) => {
      const base = seen ?? fan;
      const points = base.curves.custom.map(([temp], i): [number, number] => [temp, values[i]]);
      return { ...base, curves: { ...base.curves, custom: points } };
    };
    setLive(withCurve(percents));
    setFanCurve(percents)
      .then((used) => used && setLive(withCurve(used)))
      .catch(() => {});
  };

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
            if (name === "cooling") return <FaSun />;
            if (name === "max") return <FaFire />;
            if (name === "custom") return <FaSlidersH />;
            return coolingIcon(LEVEL_ICONS[name] ?? "auto");
          })}
          displayValue={LEVEL_NAMES[level] ?? level}
          onChange={(v) => chooseLevel(levels[v])}
          description={
            curve
              ? curve.map(([temp, percent]) => `${temp}°:${percent}%`).join("  ")
              : "The device controls the fan"
          }
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <FanCurveEditor
          key={level}
          points={curve ?? []}
          floors={fan.custom_min}
          editable={level === "custom"}
          temp={fan.temp}
          rpm={fan.rpm}
          onSave={saveCurve}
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
