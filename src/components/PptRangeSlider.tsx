import { PointerEvent, useEffect, useRef, useState } from "react";
import { Focusable, GamepadButton, GamepadEvent } from "@decky/ui";

import { COLORS } from "./shared";

// @decky/ui has no slider with two knobs, so this one is drawn here: sPPT and
// fPPT share a track that runs from the TDP to the burst ceiling.

type Knob = "slow" | "fast";
type Pair = Record<Knob, number>;

interface PptRangeSliderProps {
  slow: number;
  fast: number;
  min: number;
  slowMax: number;
  fastMax: number;
  /** Called with the limits that changed, in watts. */
  onChange: (changed: Partial<Pair>) => void;
}

const NAMES: Record<Knob, string> = { slow: "sPPT", fast: "fPPT" };
const TINT: Record<Knob, string> = { slow: COLORS.accent, fast: COLORS.statusWarn };
const KNOB_PX = 18;
// A tap on the track also arrives as a press of A; ignore A for this long.
const TAP_CLICK_MS = 400;

export function PptRangeSlider({ slow, fast, min, slowMax, fastMax, onChange }: PptRangeSliderProps) {
  const [pair, setPair] = useState<Pair>({ slow, fast });
  const [active, setActive] = useState<Knob>("slow");
  const [focused, setFocused] = useState(false);
  // Read by the event handlers, which can run again before React re-renders.
  const current = useRef<Pair>(pair);
  const drag = useRef<{ knob: Knob; from: Pair } | null>(null);
  const touchedAt = useRef(0);

  const show = (next: Pair) => {
    current.current = next;
    setPair(next);
  };

  useEffect(() => show({ slow, fast }), [slow, fast]);

  const clamp = (value: number, max: number) => Math.min(Math.max(value, min), max);

  // sPPT can never exceed fPPT: whichever is moved past pushes the other.
  const move = (knob: Knob, watts: number) => {
    const { slow: s, fast: f } = current.current;
    if (knob === "slow") {
      const next = clamp(watts, Math.min(slowMax, fastMax));
      show({ slow: next, fast: Math.max(f, next) });
    } else {
      const next = clamp(watts, fastMax);
      show({ slow: Math.min(s, next), fast: next });
    }
  };

  const save = (from: Pair) => {
    const changed: Partial<Pair> = {};
    if (current.current.slow !== from.slow) changed.slow = current.current.slow;
    if (current.current.fast !== from.fast) changed.fast = current.current.fast;
    if (Object.keys(changed).length) onChange(changed);
  };

  const onDirection = (evt: GamepadEvent) => {
    const button = evt.detail.button;
    // Steam takes the press as used unless the handler returns exactly false,
    // so without it up and down could never leave the bar.
    if (button !== GamepadButton.DIR_LEFT && button !== GamepadButton.DIR_RIGHT) return false;
    evt.preventDefault();
    evt.stopPropagation();
    const from = current.current;
    move(active, from[active] + (button === GamepadButton.DIR_RIGHT ? 1 : -1));
    save(from);
    return true;
  };

  const switchKnob = () => {
    if (Date.now() - touchedAt.current < TAP_CLICK_MS) return;
    setActive((knob) => (knob === "slow" ? "fast" : "slow"));
  };

  const wattsAt = (evt: PointerEvent<HTMLDivElement>) => {
    const box = evt.currentTarget.getBoundingClientRect();
    return Math.round(min + ((evt.clientX - box.left) / box.width) * (fastMax - min));
  };

  const onPointerDown = (evt: PointerEvent<HTMLDivElement>) => {
    touchedAt.current = Date.now();
    evt.currentTarget.setPointerCapture?.(evt.pointerId);
    const watts = wattsAt(evt);
    const { slow: s, fast: f } = current.current;
    // Stacked knobs come apart towards whichever side was touched.
    const knob: Knob =
      s === f ? (watts < s ? "slow" : "fast")
        : Math.abs(watts - s) <= Math.abs(watts - f) ? "slow" : "fast";
    drag.current = { knob, from: current.current };
    setActive(knob);
    move(knob, watts);
  };

  const onPointerMove = (evt: PointerEvent<HTMLDivElement>) => {
    if (drag.current) move(drag.current.knob, wattsAt(evt));
  };

  const onPointerUp = () => {
    if (!drag.current) return;
    touchedAt.current = Date.now();
    const { from } = drag.current;
    drag.current = null;
    save(from);
  };

  // The system took the touch away (e.g. a gesture): put the knobs back.
  const onPointerCancel = () => {
    if (!drag.current) return;
    show(drag.current.from);
    drag.current = null;
  };

  const percent = (watts: number) => ((watts - min) / (fastMax - min)) * 100;
  const other: Knob = active === "slow" ? "fast" : "slow";

  return (
    <Focusable
      onActivate={switchKnob}
      onOKActionDescription={`Adjust ${NAMES[other]}`}
      onGamepadDirection={onDirection}
      onGamepadFocus={() => setFocused(true)}
      onGamepadBlur={() => setFocused(false)}
      style={{ padding: "8px 0" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
        {(["slow", "fast"] as Knob[]).map((knob) => (
          <span
            key={knob}
            style={{ color: TINT[knob], fontWeight: focused && knob === active ? 700 : 400 }}
          >
            {NAMES[knob]}: {pair[knob]}W (+{pair[knob] - min})
          </span>
        ))}
      </div>
      <div
        data-ppt-track
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerCancel}
        // Without this a sideways drag scrolls the panel instead.
        style={{ position: "relative", height: 32, margin: `0 ${KNOB_PX / 2}px`, touchAction: "none" }}
      >
        <div style={{ position: "absolute", top: 14, left: 0, right: 0, height: 4, borderRadius: 2, background: "#3d4450" }} />
        <div
          style={{
            position: "absolute", top: 14, height: 4, background: "#fff",
            left: `${percent(pair.slow)}%`, width: `${percent(pair.fast) - percent(pair.slow)}%`,
          }}
        />
        {(["slow", "fast"] as Knob[]).map((knob) => (
          <div
            key={knob}
            role="slider"
            aria-label={NAMES[knob]}
            aria-valuemin={min}
            aria-valuemax={knob === "slow" ? Math.min(slowMax, fastMax) : fastMax}
            aria-valuenow={pair[knob]}
            style={{
              position: "absolute", top: 16 - KNOB_PX / 2, width: KNOB_PX, height: KNOB_PX,
              left: `${percent(pair[knob])}%`, marginLeft: -KNOB_PX / 2, borderRadius: "50%",
              background: TINT[knob], color: "#000", fontSize: 11, fontWeight: 700,
              display: "flex", alignItems: "center", justifyContent: "center", boxSizing: "border-box",
              border: focused && knob === active ? "3px solid #fff" : "none",
              zIndex: knob === active ? 2 : 1,
            }}
          >
            {knob === "slow" ? "S" : "F"}
          </div>
        ))}
      </div>
      <div style={{ fontSize: 11, color: COLORS.textSecondary, textAlign: "right" }}>
        {slowMax < fastMax
          ? `Range: ${min}W to sPPT ${slowMax}W / fPPT ${fastMax}W`
          : `Range: ${min}-${fastMax}W`}
      </div>
    </Focusable>
  );
}
