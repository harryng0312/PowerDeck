import { DialogButton, Focusable } from "@decky/ui";
import { FaBatteryThreeQuarters, FaPlug } from "react-icons/fa";

import { useSettings } from "../settings/SettingsProvider";
import { viewedAc } from "../settings/target";
import { PowerSource } from "../types";

const NAMES: Record<PowerSource, string> = { ac: "Plugged in", battery: "Battery" };
const ICONS: Record<PowerSource, typeof FaPlug> = { ac: FaPlug, battery: FaBatteryThreeQuarters };
const ACTIVE_COLOR = "#1a9fff";

// Which source's profile is in use and being edited. The dot marks the source
// the machine is really on; choosing the other one applies its profile at once.
export function PowerSourceSwitch() {
  const { state, setSourceView } = useSettings();
  if (!state) return null;

  const real: PowerSource = state.ac_power ? "ac" : "battery";
  const viewed: PowerSource = viewedAc(state.ac_power, state.source_view) ? "ac" : "battery";

  return (
    <div style={{ padding: "0 8px 8px" }}>
      <Focusable flow-children="horizontal" style={{ display: "flex", gap: 4 }}>
        {(["ac", "battery"] as PowerSource[]).map((source) => {
          const Icon = ICONS[source];
          return (
            <DialogButton
              key={source}
              aria-pressed={source === viewed}
              onClick={() => setSourceView(source)}
              // No background here: it would hide Steam's focus highlight.
              style={{
                flex: 1,
                minWidth: 0,
                padding: "6px 0",
                fontSize: 12,
                borderBottom: `3px solid ${source === viewed ? ACTIVE_COLOR : "transparent"}`,
              }}
            >
              <Icon aria-hidden style={{ marginRight: 6, verticalAlign: "-0.125em" }} />
              {NAMES[source]}
              {source === real ? " ●" : ""}
            </DialogButton>
          );
        })}
      </Focusable>
      {viewed !== real && (
        <>
          <div style={{ fontSize: 12, color: "#ffc669", padding: "4px 0" }}>
            Using {NAMES[viewed]} profile while {real === "ac" ? "plugged in" : "on battery"}
          </div>
          <DialogButton style={{ fontSize: 12, padding: "6px 0" }} onClick={() => setSourceView(real)}>
            Back to {NAMES[real]}
          </DialogButton>
        </>
      )}
    </div>
  );
}
