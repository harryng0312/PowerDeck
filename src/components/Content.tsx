import { ReactNode, useEffect, useRef, useState } from "react";
import { DialogButton, Focusable, GamepadButton, PanelSection, PanelSectionRow } from "@decky/ui";
import { FaBolt, FaDesktop, FaFan, FaLayerGroup, FaMicrochip } from "react-icons/fa";

import { SettingsProvider, useSettings } from "../settings/SettingsProvider";
import { LockScreen } from "./LockScreen";
import { PowerSourceSwitch } from "./PowerSourceSwitch";
import { DeviceStatusSection } from "./sections/DeviceStatus";
import { CoolingSection } from "./sections/Cooling";
import { FanLevelSection } from "./sections/FanLevel";
import { RogAllyFansSection } from "./sections/RogAllyFans";
import { TdpSection } from "./sections/Tdp";
import { PlatformProfileSection } from "./sections/PlatformProfile";
import { RogAllyThermalSection } from "./sections/RogAllyThermal";
import { CpuSection } from "./sections/Cpu";
import { FrameLimitSection } from "./sections/FrameLimit";
import { GpuSection } from "./sections/Gpu";
import { BatterySection } from "./sections/Battery";
import { ControllerSection } from "./sections/Controller";
import { AdvancedSection } from "./sections/Advanced";
import { RogAllyExtrasSection } from "./sections/RogAllyExtras";
import { UpdatesSection } from "./sections/Updates";

// The tab the user was on, so reopening the Quick Access menu returns to it.
let lastTab = "tdp";

const ACTIVE_COLOR = "#1a9fff";
const ICON_STYLE = { display: "block" };

// A shoulder button named at one end of the tab bar. Not a DialogButton, so the
// D-pad does not stop on it; a finger can still tap it. The desktop app, which
// has no controller, hides it by its class.
function Bumper({ name, usable, onTap }: { name: string; usable: boolean; onTap: () => void }) {
  return (
    <div
      className="powerdeck-bumper"
      data-bumper={name}
      onClick={onTap}
      style={{
        flex: "none",
        padding: "2px 4px",
        border: "1px solid #8b929a",
        borderRadius: 4,
        fontSize: 11,
        fontWeight: 700,
        opacity: usable ? 1 : 0.3,
      }}
    >
      {name}
    </div>
  );
}

function Sections() {
  const [activeTab, setActiveTab] = useState(lastTab);
  const bar = useRef<HTMLDivElement>(null);
  const { state, loading, error } = useSettings();
  const ready = !loading && !error && !!state;

  // Put the controller on the tab bar as soon as it is there, so that LB/RB
  // and the D-pad work without first moving down from Decky's title.
  useEffect(() => {
    if (ready) bar.current?.querySelector<HTMLElement>('button[aria-selected="true"]')?.focus();
  }, [ready]);

  if (loading) {
    return (
      <PanelSection title="PowerDeck EX">
        <PanelSectionRow>
          <div style={{ padding: 20, textAlign: "center" }}>Loading PowerDeck EX...</div>
        </PanelSectionRow>
      </PanelSection>
    );
  }
  if (error || !state) {
    return (
      <PanelSection title="PowerDeck EX">
        <PanelSectionRow>
          <div style={{ padding: 20, color: "#ff6b6b" }}>
            {error || "Unable to load PowerDeck EX state"}
          </div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const device = state.device_info;
  if (device.locked) return <LockScreen reason={device.locked} />;
  const caps = state.capabilities;
  const isRogAlly = !!(caps.rog_ally?.device_name);
  // A watt slider is only honest when a real watt backend is reachable.
  // "platform_profile" owns EC fan and power policy; on hardware where
  // ryzenadj also works (Emdoor N161L / Strix Halo) the platform profile
  // never writes the SMU power limit, so it cannot back this slider.
  const tdpMethod = caps.tdp_control.method;
  const hasWattControl =
    caps.tdp_control.available && (tdpMethod === "native_tdp" || tdpMethod === "intel_rapl");

  const showCooling = device.has_fan_control && !isRogAlly;
  const showAllyFans = isRogAlly && !!caps.rog_ally?.available_controls?.fan_control;
  const showFanLevels = !!caps.fan_control?.available;

  const tabs = [
    {
      id: "tdp",
      label: "TDP",
      icon: <FaBolt size={18} style={ICON_STYLE} />,
      content: (
        <>
          <DeviceStatusSection />
          {hasWattControl && <TdpSection />}
          {!caps.tdp_control.available && caps.tdp_control.has_soft_control && <TdpSection softMode />}
          {device.powerControl?.platform_profile_available && <PlatformProfileSection />}
          {isRogAlly && caps.rog_ally?.available_controls?.thermal_policy && <RogAllyThermalSection />}
        </>
      ),
    },
    {
      id: "cpu",
      label: "CPU",
      icon: <FaMicrochip size={18} style={ICON_STYLE} />,
      content: <CpuSection />,
    },
    {
      id: "gpu",
      label: "GPU",
      icon: <FaDesktop size={18} style={ICON_STYLE} />,
      content: (
        <>
          <FrameLimitSection />
          <GpuSection />
        </>
      ),
    },
    ...(showCooling || showAllyFans || showFanLevels
      ? [
          {
            id: "fan",
            label: "Fan",
            icon: <FaFan size={18} style={ICON_STYLE} />,
            content: (
              <>
                {showFanLevels && <FanLevelSection />}
                {showCooling && <CoolingSection />}
                {showAllyFans && <RogAllyFansSection />}
              </>
            ),
          },
        ]
      : []),
    {
      id: "more",
      label: "More",
      icon: <FaLayerGroup size={18} style={ICON_STYLE} />,
      content: (
        <>
          {device.battery_charge_limit_available && <BatterySection />}
          {caps.controller.available && <ControllerSection />}
          {isRogAlly && caps.rog_ally?.available_controls?.mcu_powersave && <RogAllyExtrasSection />}
          <AdvancedSection />
          <UpdatesSection />
        </>
      ),
    },
  ];

  const found = tabs.findIndex((tab) => tab.id === activeTab);
  const index = found < 0 ? 0 : found;
  const current = tabs[index];

  const showTab = (id: string) => {
    lastTab = id;
    setActiveTab(id);
  };

  // One tab left (-1) or right (+1); nothing at either end.
  const stepBy = (step: number) => {
    const next = tabs[index + step];
    if (!next) return;
    showTab(next.id);
    // The focused control goes away with its tab, so focus moves to the bar.
    bar.current?.querySelectorAll<HTMLElement>("button")[index + step]?.focus();
  };

  // LB/RB step through the tabs, as they do on Steam's tabbed pages. They are
  // kept even at either end, so they never reach Steam from inside the panel.
  const onButtonDown = (evt: any) => {
    const button = evt?.detail?.button;
    const step =
      button === GamepadButton.BUMPER_LEFT ? -1 : button === GamepadButton.BUMPER_RIGHT ? 1 : 0;
    if (!step) return;
    stepBy(step);
    evt.preventDefault?.();
    evt.stopPropagation?.();
  };

  // Not Steam's Tabs: that one is a full page that positions its content over
  // whatever box it lands in, which in the Quick Access panel made it too wide
  // and unscrollable. Here everything stays in the panel's normal flow.
  return (
    <Focusable onButtonDown={onButtonDown}>
      <div
        ref={bar}
        data-tab-bar
        style={{ display: "flex", alignItems: "center", gap: 6, padding: "0 8px 8px" }}
      >
        <Bumper name="LB" usable={index > 0} onTap={() => stepBy(-1)} />
        <Focusable flow-children="horizontal" style={{ display: "flex", flex: 1, minWidth: 0, gap: 4 }}>
          {tabs.map((tab) => (
            <DialogButton
              key={tab.id}
              aria-label={tab.label}
              aria-selected={tab.id === current.id}
              preferredFocus={tab.id === current.id}
              onClick={() => showTab(tab.id)}
              // No background here: it would hide Steam's focus highlight.
              style={{
                flex: 1,
                minWidth: 0,
                padding: "8px 0",
                display: "flex",
                justifyContent: "center",
                borderBottom: `3px solid ${tab.id === current.id ? ACTIVE_COLOR : "transparent"}`,
              }}
            >
              {tab.icon}
            </DialogButton>
          ))}
        </Focusable>
        <Bumper name="RB" usable={index < tabs.length - 1} onTap={() => stepBy(1)} />
      </div>
      <PowerSourceSwitch />
      <div key={current.id}>{current.content}</div>
    </Focusable>
  );
}

// `children` run inside the provider; the desktop app adds its refresh there.
export function Content({ children }: { children?: ReactNode }) {
  return (
    <SettingsProvider>
      <Sections />
      {children}
    </SettingsProvider>
  );
}
