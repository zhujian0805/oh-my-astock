import type { Bar } from './strategy';

export type Flow = {
  main: number;
  small: number;
  medium: number;
  large: number;
  extra: number;
  share: number;
};
export type Flows = Map<string, Flow>;

// Sina snapshots have no trade date. Only use when volume matches the latest session.
export function snapshotFlow(data: Record<string, unknown>, volume: number): Flow | undefined {
  const num = (key: string) => {
    const raw = data?.[key];
    if (raw == null || !String(raw).trim()) return NaN;
    return Number(raw) >= 0 ? Number(raw) : NaN;
  };
  if (!(Math.abs(num('volume') / 100 - volume) <= Math.max(1, volume * 0.03))) return;
  const buckets = ['r0', 'r1', 'r2', 'r3'];
  const [extra, large, medium, small] = buckets.map((k) => num(k + '_in') - num(k + '_out'));
  const total = buckets.reduce((sum, k) => sum + num(k), 0);
  const main = extra + large;
  if (!(total > 0) || ![total, main, medium, small].every(Number.isFinite)) return;
  return { extra, large, medium, small, main, share: (main / total) * 100 };
}

export function parseFlows(lines: unknown): Flows {
  const result: Flows = new Map();
  if (!Array.isArray(lines)) return result;
  for (const line of lines) {
    if (typeof line !== 'string') continue;
    // Eastmoney f51–f57: date, main, small, medium, large, extra large, main share.
    const [date, ...fields] = line.split(',');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || fields.length < 6) continue;
    const values = fields.slice(0, 6).map((v) => (v.trim() ? Number(v) : NaN));
    if (!values.every(Number.isFinite)) continue;
    const [main, small, medium, large, extra, share] = values;
    result.set(date, { main, small, medium, large, extra, share });
  }
  return result;
}

export async function fetchFlows(code: string, signal: AbortSignal) {
  const params = new URLSearchParams({
    secid: `${code.startsWith('6') ? 1 : 0}.${code}`,
    klt: '101',
    lmt: '250',
    fields1: 'f1,f2,f3,f7',
    fields2: 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63',
  });
  const response = await fetch(
    import.meta.env.VITE_LAB || import.meta.env.VITE_API_PROXY === 'true'
      ? `/api/stock-flow/${code}`
      : `https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?${params}`,
    {
      signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
      referrerPolicy: 'no-referrer',
    }
  );
  if (!response.ok) throw new Error();
  const data = (await response.json()).data;
  const flows = parseFlows(data?.klines);
  if (data?.code !== code || !flows.size) throw new Error();
  return flows;
}

export function flowSum(bars: Bar[], flows: Flows, n: number) {
  if (bars.length < n) return undefined;
  let sum = 0;
  for (const bar of bars.slice(-n)) {
    const flow = flows.get(bar.date);
    if (!flow) return undefined;
    sum += flow.main;
  }
  return sum;
}

// Chaikin money flow measures volume-weighted close location, not an amount in yuan.
export function cmf(bars: Bar[], i: number, n = 20) {
  if (i + 1 < n) return undefined;
  let weighted = 0,
    volume = 0;
  for (const b of bars.slice(i + 1 - n, i + 1)) {
    volume += b.volume;
    if (b.high > b.low) weighted += (b.volume * (2 * b.close - b.high - b.low)) / (b.high - b.low);
  }
  return volume ? weighted / volume : undefined;
}

export function volumeStats(bars: Bar[], i: number) {
  const current = bars[i];
  const averages = [5, 10, 20].map((n) => {
    const avg = bars.slice(i - n, i).reduce((s, b) => s + b.volume, 0) / n;
    return { n, avg, ratio: current.volume / avg };
  });
  return { averages, change: (current.volume / bars[i - 1].volume - 1) * 100 };
}
