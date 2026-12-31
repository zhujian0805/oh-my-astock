import { analyze, type Bar } from './strategy';

export function reviewClose(
  bars: Bar[],
  sessions: string[],
  source?: string,
  asOf?: string
): { label: string; reasons?: string[] } {
  if (sessions.length !== 2) return { label: '交易日待核实' };
  const closed = bars.filter((bar) => !bar.provisional);
  const i = closed.length - 1;
  if (source === 'snapshot' && !asOf) return { label: '快照日期未知' };
  if (asOf && asOf !== bars[bars.length - 1]?.date) return { label: '行情日期不符' };
  if (!closed[i] || closed[i].date < sessions[1]) return { label: '收盘行情滞后' };
  if (closed[i].date > sessions[1]) return { label: '基准待更新' };
  if (i < 21) return { label: '不足 22 根收盘日线' };
  if (closed[i - 1].date !== sessions[0]) return { label: '缺少上一交易日行情' };

  const before = analyze(closed, i - 1);
  const after = analyze(closed, i);
  if (before.signal === after.signal) return { label: `维持${after.signal}` };

  const reasons: string[] = [];
  for (const side of ['left', 'right'] as const) {
    const candidate = side === 'left' ? '左侧候选' : '右侧候选';
    if (before.signal !== candidate && after.signal !== candidate) continue;
    const changed = after[side]
      .filter((check, j) => check.pass !== before[side][j].pass)
      .map(({ label, value }) => `${label}（${value}）`);
    const prefix = after.signal === candidate ? '新满足' : '不再满足';
    reasons.push(`${prefix}：${changed.join('、')}`);
  }
  return { label: `${before.signal} → ${after.signal}`, reasons };
}

export function changes(bars: Bar[]) {
  return bars.slice(1).map((b, j) => b.close / bars[j].close - 1);
}

export function streak(bars: Bar[]) {
  let count = 0;
  const moves = changes(bars).reverse();
  for (const move of moves) {
    if (move * moves[0] <= 0) break;
    count += Math.sign(move);
  }
  return count;
}

const mean = (a: number[]) => a.reduce((sum, n) => sum + n, 0) / a.length;

// Same sliding-window Pearson comparison as stock-skills/similar-stock-pattern.
export function similarity(base: Bar[], other: Bar[], days = 30) {
  const ref = changes(base.slice(-days - 1));
  const series = changes(other);
  if (ref.length < days || series.length < days) return;
  const centered = (items: number[]) => {
    const avg = mean(items);
    return items.map((n) => n - avg);
  };
  const x = centered(ref);
  let best: { score: number; end: string } | undefined;
  for (let end = days; end <= series.length; end++) {
    const y = centered(series.slice(end - days, end));
    const denominator = Math.hypot(...x) * Math.hypot(...y);
    if (!denominator) continue;
    const score = x.reduce((sum, n, j) => sum + n * y[j], 0) / denominator;
    if (!best || score > best.score) best = { score, end: other[end].date };
  }
  return best;
}

export function indicators(bars: Bar[], i: number) {
  const closes = bars.slice(0, i + 1).map((b) => b.close);
  const recent = closes.slice(-20);
  const avg = mean(recent);
  const band = 2 * Math.sqrt(mean(recent.map((n) => (n - avg) ** 2)));
  let fast = closes[0],
    slow = fast,
    dea = 0;
  for (const close of closes.slice(1)) {
    fast += ((close - fast) * 2) / 13;
    slow += ((close - slow) * 2) / 27;
    dea += ((fast - slow - dea) * 2) / 10;
  }
  const moves = closes.slice(-14).map((v, j) => v - closes[i - 14 + j]);
  const absolute = moves.reduce((sum, v) => sum + Math.abs(v), 0);
  const rsi = absolute
    ? (100 * moves.reduce((sum, v) => sum + Math.max(0, v), 0)) / absolute
    : undefined;
  return {
    macd: i >= 33 ? (fast - slow - dea) * 2 : undefined,
    rsi,
    lower: avg - band,
    upper: avg + band,
  };
}

type ValueRow = {
  SECURITY_CODE: string;
  SECURITY_NAME_ABBR: string;
  TRADE_DATE: string;
  TOTAL_MARKET_CAP: number;
  PE_TTM: number;
  PB_MRQ: number;
  CLOSE_PRICE: number;
  BOARD_NAME: string;
};

// Average tied ranks like pandas.rank(pct=True) in the original value screen.
export function rankValue(rows: ValueRow[], minRoe: number) {
  const candidates = rows
    .filter(
      (r) =>
        /^[036]\d{5}$/.test(r.SECURITY_CODE) &&
        !/ST|退/i.test(r.SECURITY_NAME_ABBR) &&
        r.PE_TTM > 0 &&
        r.PB_MRQ > 0
    )
    .map((r) => ({ ...r, roe: (100 * r.PB_MRQ) / r.PE_TTM }))
    .filter((r) => r.roe > minRoe);
  const rank = (value: number, key: 'roe' | 'PB_MRQ' | 'PE_TTM') => {
    const direction = key === 'roe' ? 1 : -1;
    return (
      candidates.reduce(
        (total, r) => total + (value === r[key] ? 0.5 : (value - r[key]) * direction > 0 ? 1 : 0),
        0.5
      ) / candidates.length
    );
  };
  return candidates
    .map((r) => ({
      ...r,
      score:
        0.4 * rank(r.roe, 'roe') + 0.3 * rank(r.PE_TTM, 'PE_TTM') + 0.3 * rank(r.PB_MRQ, 'PB_MRQ'),
    }))
    .sort((a, b) => b.score - a.score);
}

export async function valueScreen(date: string, cap: number, pe: number, signal: AbortSignal) {
  const rows: ValueRow[] = [];
  const params = new URLSearchParams({
    reportName: 'RPT_VALUEANALYSIS_DET',
    columns:
      'SECURITY_CODE,SECURITY_NAME_ABBR,TRADE_DATE,TOTAL_MARKET_CAP,PE_TTM,PB_MRQ,CLOSE_PRICE,BOARD_NAME',
    filter: `(TRADE_DATE='${date}')(TOTAL_MARKET_CAP>${cap * 1e8})(PE_TTM>0)(PE_TTM<${pe})(PB_MRQ>0)`,
    pageSize: '500',
    sortColumns: 'SECURITY_CODE',
    sortTypes: '1',
  });
  for (let page = 1; page <= 20; page++) {
    params.set('pageNumber', String(page));
    const res = await fetch(`https://datacenter-web.eastmoney.com/api/data/v1/get?${params}`, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
      referrerPolicy: 'no-referrer',
    });
    if (!res.ok) throw new Error();
    const { result, code } = await res.json();
    if (page === 1 && code === 9201) return [];
    if (!Array.isArray(result?.data)) throw new Error();
    rows.push(...result.data);
    if (page >= result.pages) {
      if (new Set(rows.map((r) => r.SECURITY_CODE)).size !== result.count) throw new Error();
      return rows;
    }
  }
  throw new Error();
}
