import { Bar, parseBars } from './strategy';

export async function getMarket(symbol: string, signal: AbortSignal) {
  const response = await fetch(`/api/market/quote/${encodeURIComponent(symbol)}`, {
    signal:
      typeof AbortSignal.any === 'function'
        ? AbortSignal.any([signal, AbortSignal.timeout(15000)])
        : signal,
    referrerPolicy: 'no-referrer',
    cache: 'no-store',
  });
  if (!response.ok) throw new Error();
  const payload = await response.json();
  const data = payload.data?.[symbol];
  const quote: string[] | undefined = data?.qt?.[symbol];
  const bars = parseBars(data?.qfqday ?? data?.day, new Date(), quote);
  // The direct Tencent feed has no source field; the gateway tags alternate feeds.
  const source = typeof payload.source === 'string' ? payload.source : 'tencent';
  const asOf = typeof payload.as_of === 'string' ? payload.as_of : undefined;
  return { bars, quote, source, asOf };
}

export function performanceRows(bars: Bar[], i: number, index: Bar[]) {
  const benchmark = new Map(index.map((b) => [b.date, b.close]));
  return [5, 20, 60, 120].map((days) => {
    if (i < days) return { days };
    const window = bars.slice(i - days, i + 1);
    const start = benchmark.get(window[0].date);
    const end = benchmark.get(bars[i].date);
    const market = start && end ? (end / start - 1) * 100 : undefined;
    const gain = (bars[i].close / window[0].close - 1) * 100;
    let peak = window[0].close;
    let drawdown = 0;
    const returns = window.slice(1).map(({ close }, j) => {
      peak = Math.max(peak, close);
      drawdown = Math.min(drawdown, (close / peak - 1) * 100);
      return close / window[j].close - 1;
    });
    const mean = returns.reduce((sum, r) => sum + r, 0) / days;
    const variance = returns.reduce((sum, r) => sum + (r - mean) ** 2, 0) / (days - 1);
    return {
      days,
      gain,
      market,
      drawdown,
      excess: market === undefined ? undefined : gain - market,
      volatility: Math.sqrt(variance * 250) * 100,
    };
  });
}

export type PerformanceRow = ReturnType<typeof performanceRows>[number];

export const multiples = [
  ['PE_TTM', '市盈率 PE', 'TTM'],
  ['PB_MRQ', '市净率 PB', 'MRQ'],
  ['PS_TTM', '市销率 PS', 'TTM'],
  ['PCF_OCF_TTM', '市现率 PCF', 'TTM'],
] as const;

type Multiple = (typeof multiples)[number][0];
export type Valuation = {
  TRADE_DATE: string;
  SECURITY_CODE: string;
  BOARD_CODE: string;
  BOARD_NAME: string;
} & Partial<Record<Multiple, number | null>>;

async function valuations(filter: string, signal: AbortSignal): Promise<Valuation[]> {
  const params = new URLSearchParams({
    reportName: 'RPT_VALUEANALYSIS_DET',
    columns: [
      'SECURITY_CODE',
      'TRADE_DATE',
      'BOARD_CODE',
      'BOARD_NAME',
      ...multiples.map(([key]) => key),
    ].join(','),
    filter,
    sortColumns: 'TRADE_DATE',
    sortTypes: '-1',
    pageSize: '500',
  });
  const res = await fetch(`https://datacenter-web.eastmoney.com/api/data/v1/get?${params}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
    referrerPolicy: 'no-referrer',
  });
  if (!res.ok) throw new Error();
  const json = await res.json();
  if (!json.success || !Array.isArray(json.result?.data)) throw new Error();
  return json.result.data.map((r: Valuation) => ({ ...r, TRADE_DATE: r.TRADE_DATE.slice(0, 10) }));
}

export async function getHistory(code: string, signal: AbortSignal) {
  const rows = await valuations(`(SECURITY_CODE="${code}")`, signal);
  return rows.filter((r) => r.SECURITY_CODE === code);
}

export async function getPeers(board: string, date: string, signal: AbortSignal) {
  if (!/^\d+$/.test(board) || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return [];
  const rows = await valuations(`(BOARD_CODE="${board}")(TRADE_DATE='${date}')`, signal);
  return rows.filter((r) => r.BOARD_CODE === board && r.TRADE_DATE === date);
}

export function valuationRows(history: Valuation[], peers: Valuation[], date: string) {
  // Provider returns newest first. Never substitute a later valuation for a missing session.
  const current = history.find((r) => r.TRADE_DATE === date);
  const prior = history.filter((r) => r.TRADE_DATE < date).slice(0, 250);
  const sector = peers.filter(
    (r) =>
      r.TRADE_DATE === date &&
      r.BOARD_CODE === current?.BOARD_CODE &&
      r.SECURITY_CODE !== current?.SECURITY_CODE
  );
  const positive = (n: number | null | undefined): n is number =>
    n != null && Number.isFinite(n) && n > 0;
  const rows = multiples.map(([key, label, basis]) => {
    const value = current?.[key];
    const past = prior.map((r) => r[key]).filter(positive);
    const sample = sector
      .map((r) => r[key])
      .filter(positive)
      .sort((a, b) => a - b);
    const middle = Math.floor(sample.length / 2);
    const median =
      sample.length < 3
        ? undefined
        : sample.length % 2
          ? sample[middle]
          : (sample[middle - 1] + sample[middle]) / 2;
    const rank =
      positive(value) && past.length >= 20
        ? (100 * past.filter((n) => n <= value).length) / past.length
        : undefined;
    return { key, label, basis, value, rank, median, days: past.length, companies: sample.length };
  });
  return { current, rows };
}

type Notice = {
  art_code: string;
  notice_date: string;
  title: string;
  codes: { stock_code: string }[];
  columns?: { column_name: string }[];
};

export function filterNotices(list: Notice[], code: string, date: string) {
  return list
    .filter(
      (n) =>
        /^AN\d+$/.test(n.art_code) &&
        n.codes?.some((c) => c.stock_code === code) &&
        /^\d{4}-\d\d-\d\d/.test(n.notice_date) &&
        n.notice_date.slice(0, 10) <= date &&
        n.title
    )
    .map((n) => ({
      id: n.art_code,
      date: n.notice_date.slice(0, 10),
      title: n.title,
      category: n.columns?.[0]?.column_name || '公司公告',
      flagged: /减持|质押|解禁|限售股|立案|处罚|诉讼|违规|风险提示|问询|担保|预亏|退市|减值/.test(
        n.title
      ),
    }));
}

export async function getNotices(code: string, date: string, signal: AbortSignal) {
  const params = new URLSearchParams({
    sr: '-1',
    page_size: '10',
    page_index: '1',
    ann_type: 'A',
    stock_list: code,
    end_time: date,
  });
  const res = await fetch(`https://np-anotice-stock.eastmoney.com/api/security/ann?${params}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
    referrerPolicy: 'no-referrer',
  });
  if (!res.ok) throw new Error();
  const list = (await res.json()).data?.list;
  if (!Array.isArray(list)) throw new Error();
  return filterNotices(list, code, date);
}
