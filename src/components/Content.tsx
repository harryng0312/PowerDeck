import { ReactNode, useRef, useState } from "react";
import { DialogButton, Focusable, GamepadButton, PanelSection, PanelSectionRow } from "@decky/ui";
import { FaBolt, FaDesktop, FaFan, FaLayerGroup, FaMicrochip } from "react-icons/fa";

import { SettingsProvider, useSettings } from "../settings/SettingsProvider";
import { DeviceStatusSection } from "./sections/DeviceStatus";
import { CoolingSection } from "./sections/Cooling";
import { FanLevelSection } from "./sections/FanLevel";
import { RogAllyFansSection } from "./sections/RogAllyFans";
import { TdpSection } from "./sections/Tdp";
import { PlatformProfileSection } from "./sections/PlatformProfile";
import { RogAllyThermalSection } from "./sections/RogAllyThermal";
import { CpuSection } from "./sections/Cpu";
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

function Sections() {
  const [activeTab, setActiveTab] = useState(lastTab);
  const bar = useRef<HTMLDivElement>(null);
  const { state, loading, error } = useSettings();

  if (loading) {
    return (
      <PanelSection title="PowerDeck">
        <PanelSectionRow>
          <div style={{ padding: 20, textAlign: "center" }}>Loading PowerDeck...</div>
        </PanelSectionRow>
      </PanelSection>
    );
  }
  if (error || !state) {
    return (
      <PanelSection title="PowerDeck">
        <PanelSectionRow>
          <div style={{ padding: 20, color: "#ff6b6b" }}>
            {error || "Unable to load PowerDeck state"}
          </div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const device = state.device_info;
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
      content: <GpuSection />,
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

  // L1/R1 step through the tabs, as they do on Steam's tabbed pages.
  const onButtonDown = (evt: any) => {
    const button = evt?.detail?.button;
    const step =
      button === GamepadButton.BUMPER_LEFT ? -1 : button === GamepadButton.BUMPER_RIGHT ? 1 : 0;
    const next = step ? tabs[index + step] : undefined;
    if (!next) return;
    evt.preventDefault?.();
    evt.stopPropagation?.();
    showTab(next.id);
    // The focused control goes away with its tab, so focus moves to the bar.
    bar.current?.querySelectorAll<HTMLElement>("button")[index + step]?.focus();
  };

  // Not Steam's Tabs: that one is a full page that positions its content over
  // whatever box it lands in, which in the Quick Access panel made it too wide
  // and unscrollable. Here everything stays in the panel's normal flow.
  return (
    <Focusable onButtonDown={onButtonDown}>
      <div ref={bar}>
        <Focusable
          flow-children="horizontal"
          style={{ display: "flex", gap: 4, padding: "0 16px 8px" }}
        >
          {tabs.map((tab) => (
            <DialogButton
              key={tab.id}
              aria-label={tab.label}
              aria-selected={tab.id === current.id}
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
      </div>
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
