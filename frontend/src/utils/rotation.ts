export type Interval = 'day' | 'week' | 'month';
export type Metric = 'change' | 'net';
export type Snapshot = {
  codes: string[];
  names: string[];
  days: Record<string, [number, number][]>;
};

function bucket(date: string, interval: Interval) {
  if (interval === 'day') return date;
  if (interval === 'month') return date.slice(0, 7);
  // Input is already a Shanghai trading date. Use UTC arithmetic to avoid local DST.
  const monday = new Date(date + 'T00:00:00Z');
  monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7));
  return monday.toISOString().slice(0, 10);
}

export function rotationPeriods(snapshot: Snapshot, interval: Interval, metric: Metric) {
  const groups = new Map<string, string[]>();
  for (const date of Object.keys(snapshot.days).sort()) {
    const key = bucket(date, interval);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(date);
  }
  const lastRank = new Map<string, number>();
  return Array.from(groups, ([key, dates]) => {
    const values = snapshot.codes.map((code, i) => {
      let growth = 1;
      let net = 0;
      for (const date of dates) {
        const [change, amount] = snapshot.days[date][i];
        growth *= 1 + change;
        net += amount;
      }
      return { code, name: snapshot.names[i], change: (growth - 1) * 100, net: net / 1e8 };
    });
    const rows = values
      .sort((a, b) => b[metric] - a[metric] || a.code.localeCompare(b.code))
      .map((row, i) => {
        const rank = i + 1;
        const prior = lastRank.get(row.code);
        lastRank.set(row.code, rank);
        return { ...row, rank, move: prior === undefined ? null : prior - rank };
      });
    return { key, start: dates[0], end: dates[dates.length - 1], count: dates.length, rows };
  });
}

export async function fetchRotation(signal: AbortSignal): Promise<Snapshot> {
  const response = await fetch('/api/market/rotation', { signal });
  if (!response.ok) throw new Error('Rotation unavailable');
  const data: Snapshot = await response.json();
  if (
    !data.codes?.length ||
    data.names?.length !== data.codes.length ||
    !Object.keys(data.days).length ||
    Object.values(data.days).some(
      (rows) =>
        rows.length !== data.codes.length ||
        rows.some(([change, net]) => !Number.isFinite(change) || !Number.isFinite(net))
    )
  ) {
    throw new Error('Invalid rotation snapshot');
  }
  return data;
}
