// Which profile should be active: the running game and the power source.

import { Router } from "@decky/ui";

function currentGameId(): { id: string; name: string } {
  const appId = Router.MainRunningApp?.appid || "default";
  const displayName = Router.MainRunningApp?.display_name || "Default";
  let id = appId;
  if (displayName !== "Default" && displayName !== "Steam") {
    const clean = displayName.replace(/[^a-zA-Z0-9]/g, "").toLowerCase();
    if (clean && (appId === "default" || appId === "00000000" || appId.length < 3)) {
      let hash = 0;
      for (let i = 0; i < clean.length; i++) {
        hash = (hash << 5) - hash + clean.charCodeAt(i);
        hash |= 0;
      }
      id = `nonsteam_${Math.abs(hash)}`;
    }
  }
  return { id, name: displayName };
}

// Whether the AC profile is the one to use: the user may have chosen the other
// source's, until the machine is plugged in or unplugged.
export function viewedAc(ac: boolean, view: "ac" | "battery" | null | undefined): boolean {
  return view ? view === "ac" : ac;
}

export function targetProfileId(perGame: boolean, ac: boolean): string {
  let gameId = "00000000";
  if (perGame) {
    const game = currentGameId();
    if (game.id !== "default" && game.id !== "00000000") gameId = game.id;
  }
  return `${gameId}${ac ? "_ac" : "_battery"}`;
}
