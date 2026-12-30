// Runs the display sync for as long as the plugin is loaded, so a profile's
// frame limit applies without the Quick Access menu ever being opened.

import { applySettings, getDisplayContext, recordDisplaySettings } from "../api";
import { targetProfileId, viewedAc } from "../settings/target";
import { steamDisplay } from "./steam";
import { createDisplaySync } from "./sync";

const TICK_MS = 1000;

export function startDisplaySync(): () => void {
  const sync = createDisplaySync(
    {
      context: getDisplayContext,
      record: recordDisplaySettings,
      switchProfile: (profileId) => applySettings({ target_profile_id: profileId }),
    },
    steamDisplay(),
    (context) => targetProfileId(context.per_game, viewedAc(context.ac_power, context.source_view)),
  );
  let busy = false;
  let failing = false;
  const timer = setInterval(async () => {
    if (busy) return;
    busy = true;
    try {
      await sync.tick();
      failing = false;
    } catch (e) {
      // Once per streak; this runs every second.
      if (!failing) console.warn("PowerDeck: display sync failed", e);
      failing = true;
    } finally {
      busy = false;
    }
  }, TICK_MS);
  return () => clearInterval(timer);
}
