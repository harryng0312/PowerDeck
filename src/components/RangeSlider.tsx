import { PointerEvent, useEffect, useRef, useState } from "react";
import { Focusable, GamepadButton, GamepadEvent } from "@decky/ui";

import { COLORS } from "./shared";

// @decky/ui has no slider with two knobs, so this one is drawn here: a low and
// a high value on one track. The low one can never pass the high one.

type Knob = "low" | "high";
type Pair = Record<Knob, number>;
const KNOBS: Knob[] = ["low", "high"];

interface RangeSliderProps {
  low: number;
  high: number;
  min: number;
  max: number;
  /** Where the low knob stops, when that is short of `max`. */
  lowMax?: number;
  /** What each knob is called. */
  names: Record<Knob, string>;
  /** One character drawn on each knob. */
  letters: Record<Knob, string>;
  /** Text above the track for a knob at `watts`. */
  label: (knob: Knob, watts: number) => string;
  caption: string;
  /** Called with the values that changed. */
  onChange: (changed: Partial<Pair>) => void;
}

const TINT: Record<Knob, string> = { low: COLORS.accent, high: COLORS.statusWarn };
const KNOB_PX = 18;
// A tap on the track also arrives as a press of A; ignore A for this long.
const TAP_CLICK_MS = 400;

export function RangeSlider({
  low, high, min, max, lowMax = max, names, letters, label, caption, onChange,
}: RangeSliderProps) {
  const [pair, setPair] = useState<Pair>({ low, high });
  const [active, setActive] = useState<Knob>("low");
  const [focused, setFocused] = useState(false);
  // Read by the event handlers, which can run again before React re-renders.
  const current = useRef<Pair>(pair);
  const drag = useRef<{ knob: Knob; from: Pair } | null>(null);
  const touchedAt = useRef(0);

  const show = (next: Pair) => {
    current.current = next;
    setPair(next);
  };

  useEffect(() => show({ low, high }), [low, high]);

  const top = (knob: Knob) => (knob === "low" ? Math.min(lowMax, max) : max);
  const clamp = (value: number, knob: Knob) => Math.min(Math.max(value, min), top(knob));

  // Whichever knob is moved past the other pushes it along.
  const move = (knob: Knob, watts: number) => {
    const { low: l, high: h } = current.current;
    const next = clamp(watts, knob);
    show(knob === "low" ? { low: next, high: Math.max(h, next) } : { low: Math.min(l, next), high: next });
  };

  const save = (from: Pair) => {
    const changed: Partial<Pair> = {};
    if (current.current.low !== from.low) changed.low = current.current.low;
    if (current.current.high !== from.high) changed.high = current.current.high;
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
    setActive((knob) => (knob === "low" ? "high" : "low"));
  };

  const wattsAt = (evt: PointerEvent<HTMLDivElement>) => {
    const box = evt.currentTarget.getBoundingClientRect();
    return Math.round(min + ((evt.clientX - box.left) / box.width) * (max - min));
  };

  const onPointerDown = (evt: PointerEvent<HTMLDivElement>) => {
    touchedAt.current = Date.now();
    evt.currentTarget.setPointerCapture?.(evt.pointerId);
    const watts = wattsAt(evt);
    const { low: l, high: h } = current.current;
    // Stacked knobs come apart towards whichever side was touched.
    const knob: Knob =
      l === h ? (watts < l ? "low" : "high")
        : Math.abs(watts - l) <= Math.abs(watts - h) ? "low" : "high";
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

  const percent = (watts: number) => ((watts - min) / (max - min)) * 100;
  const other: Knob = active === "low" ? "high" : "low";

  return (
    <Focusable
      onActivate={switchKnob}
      onOKActionDescription={`Adjust ${names[other]}`}
      onGamepadDirection={onDirection}
      onGamepadFocus={() => setFocused(true)}
      onGamepadBlur={() => setFocused(false)}
      style={{ padding: "8px 0" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
        {KNOBS.map((knob) => (
          <span
            key={knob}
            style={{ color: TINT[knob], fontWeight: focused && knob === active ? 700 : 400 }}
          >
            {label(knob, pair[knob])}
          </span>
        ))}
      </div>
      <div
        data-range-track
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
            left: `${percent(pair.low)}%`, width: `${percent(pair.high) - percent(pair.low)}%`,
          }}
        />
        {KNOBS.map((knob) => (
          <div
            key={knob}
            role="slider"
            aria-label={names[knob]}
            aria-valuemin={min}
            aria-valuemax={top(knob)}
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
            {letters[knob]}
          </div>
        ))}
      </div>
      <div style={{ fontSize: 11, color: COLORS.textSecondary, textAlign: "right" }}>
        {caption}
      </div>
    </Focusable>
  );
}
