import { PointerEvent, useRef, useState } from "react";
import { DialogButton, Focusable, GamepadButton, GamepadEvent } from "@decky/ui";

import { ON_DESKTOP } from "../platform";
import { COLORS } from "./shared";
import {
  Point, addPoint, canAdd, canRemove, movePoint, removePoint, sameCurve, valueOn,
} from "./fanCurve";
import { loadDraft, storeDraft } from "./fanDraft";

// A fan curve, temperature across and fan percent up, with a line at the
// temperature right now. Only the custom curve can be edited, and the edit
// reaches the fan when it is saved.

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

// viewBox units.
const WIDTH = 300;
const HEIGHT = 190;
const PLOT = { left: 30, top: 16, width: 260, height: 150 };
const TEMP_FROM = 40;
const TEMP_TO = 95;
// How close a touch must land to take hold of a point. Anything further is a
// swipe meant for the panel and must not bend the curve.
const GRAB_RADIUS = 22;
// Room the RPM label needs; nearer the right edge than this it goes left.
const LABEL_WIDTH = 56;
// A tap on the graph also arrives as a press of A; ignore A for this long.
const TAP_CLICK_MS = 400;

const x = (temp: number) => PLOT.left + ((temp - TEMP_FROM) / (TEMP_TO - TEMP_FROM)) * PLOT.width;
const y = (percent: number) => PLOT.top + (1 - percent / 100) * PLOT.height;

// A press that moves less than this only selects the point.
const DRAG_SLACK = 3;

interface FanCurveEditorProps {
  /** The saved curve; empty when the device decides. */
  points: Point[];
  floor: Point[];
  /** What Reset puts back. */
  defaults: Point[];
  editable: boolean;
  temp: number | null;
  rpm: number | null;
  /** Resolves false when the backend did not take the curve. */
  onSave: (points: Point[]) => Promise<boolean>;
}

type Mode = "off" | "select" | "grab";

const BUTTON = { flex: 1, minWidth: 0, padding: "6px 0" };

export function FanCurveEditor({
  points, floor, defaults, editable, temp: reading, rpm, onSave,
}: FanCurveEditorProps) {
  const [draft, setDraft] = useState<Point[] | null>(editable ? loadDraft() : null);
  const [mode, setMode] = useState<Mode>("off");
  const [selected, setSelected] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);
  // Read by the event handlers, which can run again before React re-renders.
  const current = useRef<Point[]>(points);
  current.current = (editable && loadDraft()) || points;
  // The curve when the controller took hold, and the percent the user asked
  // for, which the floor may be holding the point above.
  const grab = useRef<{ start: Point[]; wanted: number } | null>(null);
  const drag = useRef<{ index: number; start: Point[]; px: number; py: number; moved: boolean } | null>(null);
  const touchedAt = useRef(0);
  const zone = useRef(0);

  const shown = (editable && draft) || points;
  const dirty = editable && !!draft;
  const picked = selected == null || !shown.length ? null : Math.min(selected, shown.length - 1);

  const change = (next: Point[]) => {
    const value = sameCurve(next, points) ? null : next;
    current.current = next;
    storeDraft(value);
    setDraft(value);
    setFailed(false);
  };

  const add = () => {
    if (picked == null) return;
    const out = addPoint(current.current, picked);
    change(out.points);
    setSelected(out.selected);
  };

  const remove = () => {
    if (picked == null) return;
    const out = removePoint(current.current, picked);
    change(out.points);
    setSelected(out.selected);
  };

  const discard = () => {
    change(points);
    setSelected(null);
  };

  const reset = () => {
    change(defaults);
    setSelected(null);
  };

  const save = () => {
    const sent = current.current;
    setFailed(false);
    onSave(sent).then((ok) => {
      if (!ok) return setFailed(true);
      // Anything changed since Save was pressed is still unsaved.
      const now = loadDraft();
      if (now && sameCurve(now, sent)) {
        storeDraft(null);
        setDraft(null);
      }
    });
  };

  const leave = () => {
    grab.current = null;
    setMode("off");
    setSelected(null);
  };

  const onActivate = () => {
    if (Date.now() - touchedAt.current < TAP_CLICK_MS) return;
    if (mode === "off") {
      setSelected(picked ?? 0);
      setMode("select");
    } else if (mode === "select" && picked != null) {
      grab.current = { start: current.current, wanted: current.current[picked][1] };
      setMode("grab");
    }
  };

  const onCancel = (evt: GamepadEvent) => {
    evt.stopPropagation();
    if (mode === "grab") {
      grab.current = null;
      setMode("select");
    } else {
      leave();
    }
  };

  const onDirection = (evt: GamepadEvent) => {
    const button = evt.detail.button;
    const across = button === GamepadButton.DIR_LEFT ? -1 : button === GamepadButton.DIR_RIGHT ? 1 : 0;
    const up = button === GamepadButton.DIR_UP ? 1 : button === GamepadButton.DIR_DOWN ? -1 : 0;
    // Returning false lets Steam move the focus, down to the buttons.
    if (picked == null || (mode === "select" && !across)) return false;
    evt.preventDefault();
    evt.stopPropagation();
    if (mode === "select") {
      setSelected(Math.min(shown.length - 1, Math.max(0, picked + across)));
    } else if (grab.current) {
      const [t, p] = current.current[picked];
      if (up) grab.current.wanted = p + up;
      change(movePoint(grab.current.start, picked, t + across, grab.current.wanted, floor));
    }
    return true;
  };

  const at = (evt: PointerEvent<SVGSVGElement>) => {
    const box = evt.currentTarget.getBoundingClientRect();
    return {
      px: ((evt.clientX - box.left) / box.width) * WIDTH,
      py: ((evt.clientY - box.top) / box.height) * HEIGHT,
    };
  };

  const onPointerDown = (evt: PointerEvent<SVGSVGElement>) => {
    touchedAt.current = Date.now();
    const { px, py } = at(evt);
    const distances = current.current.map(([t, p]) => Math.hypot(px - x(t), py - y(p)));
    const index = distances.indexOf(Math.min(...distances));
    if (distances[index] > GRAB_RADIUS) return;
    evt.currentTarget.setPointerCapture?.(evt.pointerId);
    drag.current = { index, start: current.current, px, py, moved: false };
    setSelected(index);
  };

  const onPointerMove = (evt: PointerEvent<SVGSVGElement>) => {
    const held = drag.current;
    if (!held) return;
    const { px, py } = at(evt);
    if (!held.moved && Math.hypot(px - held.px, py - held.py) < DRAG_SLACK) return;
    held.moved = true;
    const [t, p] = held.start[held.index];
    change(movePoint(
      held.start, held.index,
      t + ((px - held.px) / PLOT.width) * (TEMP_TO - TEMP_FROM),
      p - ((py - held.py) / PLOT.height) * 100,
      floor,
    ));
  };

  const onPointerUp = () => {
    touchedAt.current = Date.now();
    drag.current = null;
  };

  // The system took the touch away (e.g. a gesture): put the curve back.
  const onPointerCancel = () => {
    if (drag.current) change(drag.current.start);
    drag.current = null;
  };

  const hasCurve = shown.length > 0;
  // Flat beyond the first and last points, as the backend reads it.
  const line = (curve: Point[]) => [
    [TEMP_FROM, curve[0][1]],
    ...curve,
    [TEMP_TO, curve[curve.length - 1][1]],
  ].map(([t, p]) => `${x(t)},${y(p)}`).join(" ");

  let now: { x: number; y: number | null; color: string } | null = null;
  if (reading != null) {
    zone.current = nextZone(reading, zone.current);
    const onScale = Math.min(TEMP_TO, Math.max(TEMP_FROM, reading));
    now = {
      x: x(onScale),
      // The dot sits on the curve the fan is running, not on the draft.
      y: points.length ? y(valueOn(points, onScale)) : null,
      color: ZONE_COLORS[zone.current],
    };
  }
  const labelLeft = !!now && now.x > PLOT.left + PLOT.width - LABEL_WIDTH;
  const held = picked == null ? null : shown[picked];

  return (
    <div style={{ width: "100%" }}>
      {dirty && (
        <div style={{ fontSize: 11, color: COLORS.statusWarn, textAlign: "right" }}>● Unsaved</div>
      )}
      <Focusable
        // Read-only graphs take focus too, so a controller can scroll to them.
        onActivate={editable ? onActivate : () => {}}
        onOKActionDescription={
          !editable ? undefined : mode === "off" ? "Edit curve" : mode === "select" ? "Grab" : ""
        }
        // Claimed only while editing, so B, X, Y and the D-pad stay with the menu.
        onCancel={mode === "off" ? undefined : onCancel}
        onCancelActionDescription={mode === "off" ? undefined : mode === "grab" ? "Release" : "Done"}
        onSecondaryButton={mode === "select" && picked != null && canAdd(shown, picked) ? add : undefined}
        onSecondaryActionDescription={mode === "select" && picked != null && canAdd(shown, picked) ? "Add" : undefined}
        onOptionsButton={mode === "select" && picked != null && canRemove(shown, picked) ? remove : undefined}
        onOptionsActionDescription={mode === "select" && picked != null && canRemove(shown, picked) ? "Delete" : undefined}
        onGamepadDirection={mode === "off" ? undefined : onDirection}
        onGamepadBlur={leave}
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
          {editable && floor.length > 0 && (
            <polygon
              data-floor
              fill={COLORS.statusError}
              fillOpacity={0.22}
              points={[
                [TEMP_FROM, 0],
                ...floor,
                [TEMP_TO, floor[floor.length - 1][1]],
                [TEMP_TO, 0],
              ].map(([t, p]) => `${x(t)},${y(p)}`).join(" ")}
            />
          )}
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
          {[40, 50, 60, 70, 80, 90].map((t) => (
            <text key={t} x={x(t)} y={HEIGHT - 8} fontSize={9} fill="#888" textAnchor="middle">
              {t}°
            </text>
          ))}
          {dirty && (
            <polyline data-saved points={line(points)} fill="none" stroke="#888" strokeDasharray="4 3" />
          )}
          {hasCurve && <polyline points={line(shown)} fill="none" stroke={COLORS.accent} strokeWidth={2} />}
          {now && (
            <line
              data-temp-line
              x1={now.x} x2={now.x} y1={PLOT.top} y2={PLOT.top + PLOT.height}
              stroke={now.color} strokeWidth={2} pointerEvents="none"
            />
          )}
          {shown.map(([t, p], i) => {
            if (!editable) return <circle key={i} cx={x(t)} cy={y(p)} r={3} fill={COLORS.accent} />;
            const on = i === picked;
            return (
              <circle
                key={i}
                role="slider"
                aria-label={`Point ${i + 1}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={p}
                aria-valuetext={`${t}° · ${p}%`}
                aria-selected={on}
                cx={x(t)}
                cy={y(p)}
                r={on ? 7 : 4.5}
                fill={on && mode === "grab" ? COLORS.statusWarn : COLORS.accent}
                stroke={on ? "#fff" : "none"}
                strokeWidth={3}
              />
            );
          })}
          {now && now.y != null && (
            <circle data-temp-dot cx={now.x} cy={now.y} r={4} fill="#fff" stroke={now.color} strokeWidth={2} pointerEvents="none" />
          )}
          {now && rpm != null && (
            <text
              data-rpm
              x={now.x + (labelLeft ? -8 : 8)}
              y={now.y == null ? PLOT.top + 10 : Math.min(now.y + 16, PLOT.top + PLOT.height - 3)}
              textAnchor={labelLeft ? "end" : "start"}
              fontSize={11} fontWeight={700} fill="#fff" pointerEvents="none"
              stroke="#0e141b" strokeWidth={3} paintOrder="stroke"
            >
              {rpm} RPM
            </text>
          )}
          {editable && held && (() => {
            const cx = Math.min(WIDTH - 32, Math.max(32, x(held[0])));
            const above = y(held[1]) - 30;
            const top = above < 0 ? y(held[1]) + 12 : above;
            return (
              <g pointerEvents="none">
                <rect x={cx - 32} y={top} width={64} height={17} rx={4} fill="#fff" />
                <text x={cx} y={top + 12} fontSize={11} fontWeight={700} fill="#000" textAnchor="middle">
                  {held[0]}° · {held[1]}%
                </text>
              </g>
            );
          })()}
        </svg>
      </Focusable>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10 }}>
        {[`<${WARM_FROM}°`, `${WARM_FROM}-${HOT_FROM - 1}°`, `≥${HOT_FROM}°`].map((range, i) => (
          <span key={range} style={{ color: ZONE_COLORS[i] }}>● {range}</span>
        ))}
      </div>
      {editable && mode === "off" && (
        <div style={{ fontSize: 11, color: COLORS.textSecondary, textAlign: "right" }}>
          {ON_DESKTOP ? "Drag a point to move it" : "Drag a point, or press A to edit"}
        </div>
      )}
      {editable && ON_DESKTOP && (
        <Focusable flow-children="horizontal" style={{ display: "flex", gap: 6, marginTop: 6 }}>
          <DialogButton style={BUTTON} disabled={picked == null || !canAdd(shown, picked)} onClick={add}>
            Add
          </DialogButton>
          <DialogButton style={BUTTON} disabled={picked == null || !canRemove(shown, picked)} onClick={remove}>
            Delete
          </DialogButton>
        </Focusable>
      )}
      {editable && (
        <Focusable flow-children="horizontal" style={{ display: "flex", gap: 6, marginTop: 6 }}>
          <DialogButton style={BUTTON} disabled={!dirty} onClick={save}>Save</DialogButton>
          <DialogButton style={BUTTON} disabled={!dirty} onClick={discard}>Discard</DialogButton>
          <DialogButton style={BUTTON} disabled={sameCurve(shown, defaults)} onClick={reset}>Reset</DialogButton>
        </Focusable>
      )}
      {failed && <div style={{ color: COLORS.statusError, fontSize: 11 }}>Save failed</div>}
    </div>
  );
}
