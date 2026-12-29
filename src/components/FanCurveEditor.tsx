import { PointerEvent, useEffect, useRef, useState } from "react";
import { Focusable, GamepadButton, GamepadEvent } from "@decky/ui";

import { COLORS } from "./shared";

// A fan curve, temperature across and fan percent up, with a line at the
// temperature right now. Only the custom curve can be edited: its
// temperatures are fixed and the user moves each point up and down.

interface FanCurveEditorProps {
  /** [temperature, percent] points of the curve; none when the device decides. */
  points: [number, number][];
  /** Lowest percent allowed at each point. */
  floors: number[];
  editable: boolean;
  temp: number | null;
  rpm: number | null;
  onSave: (percents: number[]) => void;
}

// How hard the chip is working, in the colour of the temperature line.
const WARM_FROM = 72;
const HOT_FROM = 80;
// A colour only steps down this far below its threshold, so that a reading
// hovering there does not make the line blink.
const COOL_MARGIN = 2;
const ZONE_COLORS = [COLORS.statusOk, COLORS.statusWarn, COLORS.statusError];

const zoneOf = (temp: number) => (temp >= HOT_FROM ? 2 : temp >= WARM_FROM ? 1 : 0);

function nextZone(temp: number, previous: number): number {
  const zone = zoneOf(temp);
  return zone >= previous ? zone : Math.min(zoneOf(temp + COOL_MARGIN), previous);
}

/** Percent the curve asks for at `temp`: straight between points, flat beyond. */
function percentOn(temps: number[], percents: number[], temp: number): number {
  const after = temps.findIndex((t) => t >= temp);
  if (after === 0) return percents[0];
  if (after < 0) return percents[percents.length - 1];
  const share = (temp - temps[after - 1]) / (temps[after] - temps[after - 1]);
  return percents[after - 1] + share * (percents[after] - percents[after - 1]);
}

// viewBox units.
const WIDTH = 300;
const HEIGHT = 190;
const PLOT = { left: 30, top: 16, width: 260, height: 150 };
const TEMP_FROM = 40;
const TEMP_TO = 95;
const STEP = 5;
// How close a touch must land to take hold of a point. Anything further is a
// swipe meant for the panel and must not bend the curve.
const GRAB_RADIUS = 22;
// Room the RPM label needs; nearer the right edge than this it goes left.
const LABEL_WIDTH = 56;
// A tap on the graph also arrives as a press of A; ignore A for this long.
const TAP_CLICK_MS = 400;

const x = (temp: number) => PLOT.left + ((temp - TEMP_FROM) / (TEMP_TO - TEMP_FROM)) * PLOT.width;
const y = (percent: number) => PLOT.top + (1 - percent / 100) * PLOT.height;

export function FanCurveEditor({ points, floors, editable, temp: reading, rpm, onSave }: FanCurveEditorProps) {
  const temps = points.map(([temp]) => temp);
  const saved = points.map(([, percent]) => percent);
  const [percents, setPercents] = useState<number[]>(saved);
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState(0);
  // Read by the event handlers, which can run again before React re-renders.
  const current = useRef(percents);
  const drag = useRef<{ index: number; from: number[] } | null>(null);
  const touchedAt = useRef(0);
  const zone = useRef(0);

  const show = (next: number[]) => {
    current.current = next;
    setPercents(next);
  };

  // The status poll repeats the same curve every 2s; only a changed one may
  // replace what is on screen, and never under the user's hands.
  const savedKey = saved.join(",");
  useEffect(() => {
    if (!editing && !drag.current) show(saved);
  }, [savedKey]);

  // The curve may not fall as it gets hotter: moving a point takes the
  // neighbours it would cross along with it.
  const move = (index: number, percent: number) => {
    const value = Math.min(100, Math.max(floors[index] ?? 0, percent));
    show(current.current.map((other, i) => {
      if (i === index) return value;
      return i > index ? Math.max(other, value) : Math.min(other, value);
    }));
  };

  const save = (from: number[]) => {
    if (current.current.join(",") !== from.join(",")) onSave(current.current);
  };

  const onDirection = (evt: GamepadEvent) => {
    const button = evt.detail.button;
    evt.preventDefault();
    evt.stopPropagation();
    if (button === GamepadButton.DIR_LEFT) setPicked((i) => Math.max(0, i - 1));
    if (button === GamepadButton.DIR_RIGHT) setPicked((i) => Math.min(points.length - 1, i + 1));
    if (button === GamepadButton.DIR_UP || button === GamepadButton.DIR_DOWN) {
      const from = current.current;
      move(picked, from[picked] + (button === GamepadButton.DIR_UP ? STEP : -STEP));
      save(from);
    }
  };

  const onActivate = () => {
    if (Date.now() - touchedAt.current < TAP_CLICK_MS) return;
    setEditing((on) => !on);
  };

  const at = (evt: PointerEvent<SVGSVGElement>) => {
    const box = evt.currentTarget.getBoundingClientRect();
    return {
      px: ((evt.clientX - box.left) / box.width) * WIDTH,
      py: ((evt.clientY - box.top) / box.height) * HEIGHT,
    };
  };
  const percentAt = (py: number) =>
    Math.round((((PLOT.top + PLOT.height - py) / PLOT.height) * 100) / STEP) * STEP;

  const onPointerDown = (evt: PointerEvent<SVGSVGElement>) => {
    touchedAt.current = Date.now();
    const { px, py } = at(evt);
    const distances = temps.map((temp, i) => Math.hypot(px - x(temp), py - y(current.current[i])));
    const index = distances.indexOf(Math.min(...distances));
    if (distances[index] > GRAB_RADIUS) return;
    evt.currentTarget.setPointerCapture?.(evt.pointerId);
    drag.current = { index, from: current.current };
    setPicked(index);
  };

  const onPointerMove = (evt: PointerEvent<SVGSVGElement>) => {
    if (drag.current) move(drag.current.index, percentAt(at(evt).py));
  };

  const onPointerUp = () => {
    touchedAt.current = Date.now();
    if (!drag.current) return;
    const { from } = drag.current;
    drag.current = null;
    save(from);
  };

  // The system took the touch away (e.g. a gesture): put the curve back.
  const onPointerCancel = () => {
    if (!drag.current) return;
    show(drag.current.from);
    drag.current = null;
  };

  // What the user is editing, or else simply what the backend reports.
  const drawn = editable ? percents : saved;
  const hasCurve = drawn.length > 0;
  // Flat beyond the first and last points, as the backend reads it.
  const curve = !hasCurve ? "" : [
    [TEMP_FROM, drawn[0]],
    ...temps.map((temp, i) => [temp, drawn[i]]),
    [TEMP_TO, drawn[drawn.length - 1]],
  ].map(([temp, percent]) => `${x(temp)},${y(percent)}`).join(" ");

  let now: { x: number; y: number | null; color: string } | null = null;
  if (reading != null) {
    zone.current = nextZone(reading, zone.current);
    const onScale = Math.min(TEMP_TO, Math.max(TEMP_FROM, reading));
    now = {
      x: x(onScale),
      y: hasCurve ? y(percentOn(temps, drawn, onScale)) : null,
      color: ZONE_COLORS[zone.current],
    };
  }
  const labelLeft = !!now && now.x > PLOT.left + PLOT.width - LABEL_WIDTH;

  return (
    <Focusable
      // Read-only graphs take focus too, so a controller can scroll to them.
      onActivate={editable ? onActivate : () => {}}
      onOKActionDescription={!editable ? undefined : editing ? "Done" : "Edit curve"}
      // Claimed only while editing, so that B and the D-pad keep working on
      // the menu the rest of the time.
      onCancel={editing ? (evt) => { evt.stopPropagation(); setEditing(false); } : undefined}
      onCancelActionDescription={editing ? "Done" : undefined}
      onGamepadDirection={editing ? onDirection : undefined}
      onGamepadBlur={() => setEditing(false)}
      style={{ width: "100%" }}
    >
      <svg
        data-fan-graph
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        width="100%"
        onPointerDown={editable ? onPointerDown : undefined}
        onPointerMove={editable ? onPointerMove : undefined}
        onPointerUp={editable ? onPointerUp : undefined}
        onPointerCancel={editable ? onPointerCancel : undefined}
        // Without this a drag scrolls the panel instead.
        style={{ display: "block", touchAction: editable ? "none" : "auto", userSelect: "none" }}
      >
        {[0, 25, 50, 75, 100].map((percent) => (
          <g key={percent}>
            <line x1={PLOT.left} x2={PLOT.left + PLOT.width} y1={y(percent)} y2={y(percent)} stroke="#2c3440" />
            {percent % 50 === 0 && (
              <text x={PLOT.left - 4} y={y(percent) + 3} fontSize={9} fill="#888" textAnchor="end">
                {percent}%
              </text>
            )}
          </g>
        ))}
        {temps.map((temp) => (
          <text key={temp} x={x(temp)} y={HEIGHT - 8} fontSize={9} fill="#888" textAnchor="middle">
            {temp}°
          </text>
        ))}
        {hasCurve && <polyline points={curve} fill="none" stroke={COLORS.accent} strokeWidth={2} />}
        {now && (
          <line
            data-temp-line
            x1={now.x} x2={now.x} y1={PLOT.top} y2={PLOT.top + PLOT.height}
            stroke={now.color} strokeWidth={2} pointerEvents="none"
          />
        )}
        {temps.map((temp, i) => {
          const selected = editing && i === picked;
          if (!editable) {
            return <circle key={temp} cx={x(temp)} cy={y(drawn[i])} r={3} fill={COLORS.accent} />;
          }
          return (
            <g key={temp}>
              <circle
                role="slider"
                aria-label={`${temp}°C`}
                aria-valuemin={floors[i] ?? 0}
                aria-valuemax={100}
                aria-valuenow={percents[i]}
                aria-selected={selected}
                cx={x(temp)}
                cy={y(percents[i])}
                r={selected ? 7 : 5}
                fill={COLORS.accent}
                stroke={selected ? "#fff" : "none"}
                strokeWidth={3}
              />
              <text
                x={x(temp)}
                y={y(percents[i]) - 10}
                fontSize={selected ? 11 : 9}
                fontWeight={selected ? 700 : 400}
                fill={selected ? "#fff" : "#bbb"}
                textAnchor="middle"
              >
                {percents[i]}
              </text>
            </g>
          );
        })}
        {now && now.y != null && (
          <circle data-temp-dot cx={now.x} cy={now.y} r={4} fill="#fff" stroke={now.color} strokeWidth={2} pointerEvents="none" />
        )}
        {now && rpm != null && (
          <text
            data-rpm
            x={now.x + (labelLeft ? -8 : 8)}
            // Under the dot, clear of the percent written above each point.
            y={now.y == null ? PLOT.top + 10 : Math.min(now.y + 16, PLOT.top + PLOT.height - 3)}
            textAnchor={labelLeft ? "end" : "start"}
            fontSize={11} fontWeight={700} fill="#fff" pointerEvents="none"
            stroke="#0e141b" strokeWidth={3} paintOrder="stroke"
          >
            {rpm} RPM
          </text>
        )}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10 }}>
        {[`<${WARM_FROM}°`, `${WARM_FROM}-${HOT_FROM - 1}°`, `≥${HOT_FROM}°`].map((range, i) => (
          <span key={range} style={{ color: ZONE_COLORS[i] }}>● {range}</span>
        ))}
      </div>
      {editable && (
        <div style={{ fontSize: 11, color: COLORS.textSecondary, textAlign: "right" }}>
          {editing
            ? "Left/right: point · up/down: speed · B: done"
            : "Drag a point, or press A to edit"}
        </div>
      )}
    </Focusable>
  );
}
