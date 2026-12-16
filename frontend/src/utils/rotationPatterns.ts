import { rotationPeriods, type Interval, type Snapshot } from './rotation';

type Period = ReturnType<typeof rotationPeriods>[number];

export function patternPeriods(data: Snapshot, dates: string[], interval: Interval) {
  if (!dates.length) return [];
  const periods = rotationPeriods(data, interval, 'change');
  // The first and last weekly/monthly buckets may be truncated by the archive.
  // Use the surrounding trading periods to confirm both boundaries.
  const complete = interval === 'day' ? periods : periods.slice(1, -1);
  return complete.filter((p) => p.start >= dates[0] && p.end <= dates[dates.length - 1]);
}

export function directionStats(changes: number[]) {
  let run = 0,
    longestUp = 0,
    longestDown = 0,
    up = 0,
    down = 0;
  const afterUp = { hits: 0, total: 0 };
  const afterDown = { hits: 0, total: 0 };
  changes.forEach((change, i) => {
    const direction = Math.abs(change) < 1e-10 ? 0 : Math.sign(change);
    if (direction > 0) up++;
    if (direction < 0) down++;
    run = direction === Math.sign(run) ? run + direction : direction;
    longestUp = Math.max(longestUp, run);
    longestDown = Math.max(longestDown, -run);
    if (!direction || i + 1 === changes.length) return;
    const next = direction > 0 ? afterUp : afterDown;
    next.total++;
    if (changes[i + 1] > 1e-10) next.hits++;
  });
  return { up, down, run, longestUp, longestDown, afterUp, afterDown };
}

export function successors(periods: Period[], code: string) {
  const leaders = periods.map(
    (p) =>
      new Set(
        p.rows
          .slice(0, 5)
          .filter((r) => r.change > 1e-10)
          .map((r) => r.code)
      )
  );
  const entries = new Map<string, number>();
  let total = 0,
    retained = 0;
  for (let i = 1; i < periods.length; i++) {
    const prior = leaders[i - 1];
    if (!prior.has(code)) continue;
    total++;
    if (leaders[i].has(code)) retained++;
    for (const next of leaders[i]) {
      if (!prior.has(next)) entries.set(next, (entries.get(next) ?? 0) + 1);
    }
  }
  const top = [...entries].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 3);
  return { total, retained, top };
}
