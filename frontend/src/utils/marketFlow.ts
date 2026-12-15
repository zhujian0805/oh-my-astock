export const dimensions = {
  industry: '行业',
  concept: '概念',
  region: '地域',
  style: '市值风格',
  index: '宽基指数',
  market: '市场板块',
  etf: 'ETF',
} as const;
export type Dimension = keyof typeof dimensions;
export type FlowRow = {
  code: string;
  name: string;
  net: number;
  share?: number;
  change?: number;
  main?: number;
  retail?: number;
  count?: number;
};
export type DailyFlow = { date: string; net: number; main?: number };

export function amount(value: number) {
  if (Math.abs(value) >= 1e8) return `${(value / 1e8).toFixed(2)} 亿元`;
  return `${(value / 1e4).toFixed(2)} 万元`;
}

function numeric(value: unknown) {
  if (typeof value !== 'number' && !(typeof value === 'string' && value.trim())) return;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

async function report(path: string, signal: AbortSignal): Promise<Record<string, unknown>[]> {
  const response = await fetch(`/api/market/${path}`, {
    signal:
      typeof AbortSignal.any === 'function'
        ? AbortSignal.any([signal, AbortSignal.timeout(15000)])
        : signal,
  });
  if (!response.ok) throw new Error('Flow report unavailable');
  const data = await response.json();
  if (!Array.isArray(data) || data.some((row) => !row || typeof row !== 'object')) {
    throw new Error('Invalid flow report');
  }
  return data;
}

export async function fetchBoards(group: number, signal: AbortSignal) {
  const data = await report(group === 0 ? 'industry-flow' : `flow/${group}`, signal);
  const rows = new Map<string, FlowRow>();
  for (const row of data) {
    const { category, name } = row;
    const net = numeric(row.netamount);
    if (
      typeof category !== 'string' ||
      !/^[a-zA-Z0-9_]{1,32}$/.test(category) ||
      typeof name !== 'string' ||
      !name.trim() ||
      net === undefined
    )
      continue;
    rows.set(category, {
      code: category,
      name: name.trim(),
      net,
      share: numeric(row.ratioamount),
      change: numeric(row.avg_changeratio),
    });
  }
  if (data.length && !rows.size) throw new Error('Invalid board data');
  return [...rows.values()];
}

const indices = new Set([
  'si000001',
  'si000016',
  'si000010',
  'si000300',
  'si000905',
  'si000906',
  'si000852',
  'si932000',
  'si000688',
  'si000680',
  'si000698',
  'si931643',
]);

export function selectBoards(rows: FlowRow[], dimension: Dimension) {
  if (dimension === 'index') return rows.filter((row) => indices.has(row.code));
  if (dimension === 'style')
    return rows.filter((row) => /^chgn_(99900[1-9]|98039[678]|701262)$/.test(row.code));
  return rows;
}

// Use current A-share prefixes only: Sina also returns B shares, funds and legacy BJ codes.
function exchange(symbol: string) {
  if (/^sh60\d{4}$/.test(symbol)) return '沪市主板';
  if (/^sh688\d{3}$/.test(symbol)) return '科创板';
  if (/^sz00\d{4}$/.test(symbol)) return '深市主板';
  if (/^sz30\d{4}$/.test(symbol)) return '创业板';
  if (/^bj92\d{4}$/.test(symbol)) return '北交所';
}

export function aggregateTrades(data: Record<string, unknown>[]) {
  const markets = new Map<
    string,
    { net: number; amount: number; change: number; main: number; retail: number; count: number }
  >();
  const etfs: FlowRow[] = [];
  const seen = new Set<string>();
  for (const row of data) {
    const code = row.symbol;
    if (typeof code !== 'string' || seen.has(code)) continue;
    const net = numeric(row.netamount),
      change = numeric(row.changeratio),
      volume = numeric(row.amount);
    if (net === undefined || change === undefined || !volume || volume < 0) continue;
    seen.add(code);
    const main = numeric(row.r0_net),
      retail = numeric(row.r3_net);
    if (/^sh5\d{5}$/.test(code) && typeof row.name === 'string' && row.name.includes('ETF')) {
      etfs.push({
        code,
        name: `${row.name} ${code.slice(2)}`,
        net,
        share: net / volume,
        change,
        main,
        retail,
      });
      continue;
    }
    const market = exchange(code);
    if (!market || main === undefined || retail === undefined) continue;
    const group = markets.get(market) ?? {
      net: 0,
      amount: 0,
      change: 0,
      main: 0,
      retail: 0,
      count: 0,
    };
    group.net += net;
    group.amount += volume;
    group.change += change;
    group.main += main;
    group.retail += retail;
    group.count++;
    markets.set(market, group);
  }
  return {
    market: [...markets].map(([name, row]) => ({
      ...row,
      code: name,
      name,
      share: row.net / row.amount,
      change: row.change / row.count,
    })),
    etf: etfs,
  };
}

export async function fetchTrades(signal: AbortSignal) {
  const rows = [];
  for (let page = 1; page <= 5; page++) {
    const batch = await report(`flow/trades/${page}`, signal);
    rows.push(...batch);
    if (batch.length < 3000) return aggregateTrades(rows);
  }
  throw new Error('Incomplete trade report');
}

export async function fetchSeries(group: number, code: string, signal: AbortSignal) {
  const data = await report(`flow/${group}/${code}`, signal);
  const days = new Map<string, DailyFlow>();
  for (const row of data) {
    const date = row.opendate,
      net = numeric(row.netamount);
    if (typeof date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(date) && net !== undefined) {
      days.set(date, { date, net, main: numeric(row.r0_net) });
    }
  }
  return [...days.values()].sort((a, b) => b.date.localeCompare(a.date));
}

export function summarize(days: DailyFlow[], dates: string[], period: number) {
  const byDate = new Map(days.map((day) => [day.date, day]));
  const series = dates.map((date) => byDate.get(date));
  function sum(n: number, metric: 'net' | 'main' = 'net') {
    const values = series.slice(0, n).map((day) => day?.[metric]);
    if (values.length !== n || values.some((v) => v === undefined)) return;
    return (values as number[]).reduce((total, v) => total + v, 0);
  }
  let streak = 0;
  for (const day of series) {
    if (!day || day.net <= 0) break;
    streak++;
  }
  const three = sum(3),
    ten = sum(10);
  const status =
    streak >= 3
      ? '持续流入'
      : three !== undefined && three > 0 && ten !== undefined && ten < 0
        ? '资金回流'
        : '';
  return { series, net: sum(period), main: sum(period, 'main'), five: sum(5), ten, streak, status };
}
