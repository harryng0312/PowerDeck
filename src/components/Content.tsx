import { useState } from "react";
import { PanelSection, PanelSectionRow, Tabs } from "@decky/ui";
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

const ICON_STYLE = { display: "block" };

function Sections() {
  const [activeTab, setActiveTab] = useState(lastTab);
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
      title: <FaBolt size={20} style={ICON_STYLE} />,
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
      title: <FaMicrochip size={20} style={ICON_STYLE} />,
      content: <CpuSection />,
    },
    {
      id: "gpu",
      title: <FaDesktop size={20} style={ICON_STYLE} />,
      content: <GpuSection />,
    },
    ...(showCooling || showAllyFans || showFanLevels
      ? [
          {
            id: "fan",
            title: <FaFan size={20} style={ICON_STYLE} />,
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
      title: <FaLayerGroup size={20} style={ICON_STYLE} />,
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

  // Decky's Tabs is made for a full page, so it is boxed into the Quick Access
  // panel. Layout adapted from PowerControl's src/index.tsx (GPL-3.0-or-later,
  // https://github.com/mengmeet/PowerControl).
  return (
    <>
      <style>
        {`
.powerdeck-tabs > div > div:first-child::before {
  background: transparent;
  box-shadow: none;
  backdrop-filter: blur(50px);
}
`}
      </style>
      <div
        className="powerdeck-tabs"
        style={{
          height: "95%",
          width: "calc(100vw - 50px)",
          maxWidth: "100%",
          marginTop: "-12px",
          position: "absolute",
          contain: "layout style paint",
        }}
      >
        <Tabs
          activeTab={tabs.some((tab) => tab.id === activeTab) ? activeTab : "tdp"}
          onShowTab={(id: string) => {
            lastTab = id;
            setActiveTab(id);
          }}
          autoFocusContents={true}
          tabs={tabs as any}
        />
      </div>
    </>
  );
}

export function Content() {
  return (
    <SettingsProvider>
      <Sections />
    </SettingsProvider>
  );
}
