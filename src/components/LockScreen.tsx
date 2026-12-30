import { PanelSection, PanelSectionRow } from "@decky/ui";

import { UpdatesSection } from "./sections/Updates";

export type LockReason = "secure_boot" | "intel";

const TEXT: Record<LockReason, { title: string; lines: string[] }> = {
  secure_boot: {
    title: "Turn off Secure Boot",
    lines: [
      "Secure Boot is on, so PowerDeck EX cannot set power limits. Everything is disabled until it is off.",
      "1. Restart and open the BIOS/UEFI setup.",
      "2. Set Secure Boot to Disabled.",
      "3. Save and start the system again.",
      "Dual-booting Windows? Save your BitLocker recovery key first.",
    ],
  },
  intel: {
    title: "Not supported yet",
    lines: [
      "Intel processors are not supported yet, so PowerDeck EX changes nothing on this device.",
    ],
  },
};

// Shown instead of every tab. Updates stay reachable, so that a later version
// can lift the lock.
export function LockScreen({ reason }: { reason: LockReason }) {
  const { title, lines } = TEXT[reason];
  return (
    <>
      <PanelSection title={title}>
        {lines.map((line) => (
          <PanelSectionRow key={line}>
            <div style={{ fontSize: 13, color: "#ffc669" }}>{line}</div>
          </PanelSectionRow>
        ))}
      </PanelSection>
      <UpdatesSection locked />
    </>
  );
}
