// Operations on the custom fan curve. The floor comes from the backend, which
// checks the curve again when it is saved.

export type Point = [number, number]; // [temperature, percent]

export const TEMP_MIN = 40;
export const TEMP_MAX = 90;
const MIN_POINTS = 2;
const MAX_POINTS = 10;

/** Percent at `temp`: straight between points, flat beyond. */
export function valueOn(points: Point[], temp: number): number {
  const after = points.findIndex(([t]) => t >= temp);
  if (after === 0) return points[0][1];
  if (after < 0) return points[points.length - 1][1];
  const [a, pa] = points[after - 1];
  const [b, pb] = points[after];
  return pa + ((pb - pa) * (temp - a)) / (b - a);
}

/**
 * `start` with one point moved. Always computed from the curve as it was when
 * the point was taken hold of, so moving back restores the pushed points.
 */
export function movePoint(
  start: Point[], index: number, temp: number, percent: number, floor: Point[],
): Point[] {
  const last = index === start.length - 1;
  const low = index > 0 ? start[index - 1][0] + 1 : TEMP_MIN;
  const high = last ? TEMP_MAX : start[index + 1][0] - 1;
  const t = last ? TEMP_MAX : Math.min(high, Math.max(low, Math.round(temp)));
  const previous = index > 0 ? start[index - 1][1] : 0;
  const p = Math.min(100, Math.max(Math.round(percent), previous, Math.round(valueOn(floor, t))));
  return start.map((point, i): Point => {
    if (i < index) return point;
    if (i === index) return [t, p];
    return [point[0], Math.max(point[1], p)];
  });
}

/** The left end of the segment a new point goes into. */
const gapAt = (points: Point[], index: number) =>
  index === points.length - 1 ? index - 1 : index;

export function canAdd(points: Point[], index: number): boolean {
  const left = gapAt(points, index);
  return points.length < MAX_POINTS && points[left + 1][0] - points[left][0] >= 2;
}

export function addPoint(points: Point[], index: number): { points: Point[]; selected: number } {
  if (!canAdd(points, index)) return { points, selected: index };
  const left = gapAt(points, index);
  const [a, pa] = points[left];
  const [b, pb] = points[left + 1];
  const temp = Math.floor((a + b) / 2);
  const percent = pa + Math.ceil(((pb - pa) * (temp - a)) / (b - a));
  const next = [...points];
  next.splice(left + 1, 0, [temp, percent]);
  return { points: next, selected: left + 1 };
}

export function canRemove(points: Point[], index: number): boolean {
  return points.length > MIN_POINTS && index < points.length - 1;
}

export function removePoint(points: Point[], index: number): { points: Point[]; selected: number } {
  if (!canRemove(points, index)) return { points, selected: index };
  return { points: points.filter((_, i) => i !== index), selected: Math.max(0, index - 1) };
}

export function sameCurve(a: Point[], b: Point[]): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}
