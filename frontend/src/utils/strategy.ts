export const securityCodePattern = '(?:[0356][0-9]{5}|15[0-9]{4})';
export const isETF = (code: string) => /^(5|15)/.test(code);
export const marketSymbol = (code: string) => (/^[56]/.test(code) ? 'sh' : 'sz') + code;

export type Bar = {
  date: string;
  close: number;
  high: number;
  low: number;
  volume: number;
  provisional?: boolean;
  time?: string;
};

export function parseBars(rows: unknown, now = new Date(), quote?: unknown): Bar[] {
  const clock = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai',
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(now);
  if (!Array.isArray(rows)) return [];
  const today = clock.slice(0, 10);
  const bars: Bar[] = [];
  for (const row of rows) {
    if (!Array.isArray(row)) return [];
    const [date, , c, h, l, v] = row;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date <= (bars[bars.length - 1]?.date ?? '')) return [];
    if (date > today) continue;
    const [close, high, low, volume] = [c, h, l, v].map(Number);
    if (
      ![close, high, low, volume].every((n) => Number.isFinite(n) && n > 0) ||
      low > close ||
      close > high
    ) {
      if (date === today) continue;
      return [];
    }
    bars.push({ date, close, high, low, volume, provisional: `${date} 15:05` > clock });
  }
  // Tencent's snapshot can arrive before the first daily candle.
  if (Array.isArray(quote) && /^\d{14}$/.test(quote[30])) {
    const stamp = String(quote[30]);
    const time = `${stamp.slice(8, 10)}:${stamp.slice(10, 12)}:${stamp.slice(12)}`;
    const [close, high, low, volume] = [quote[3], quote[33], quote[34], quote[6]].map(Number);
    const last = bars[bars.length - 1];
    if (
      stamp.slice(0, 8) === today.replace(/-/g, '') &&
      time >= '09:25:00' &&
      [close, high, low, volume].every((n) => Number.isFinite(n) && n > 0) &&
      low <= close &&
      close <= high &&
      (!last || last.date !== today || volume >= last.volume)
    ) {
      if (last?.date === today) bars.pop();
      bars.push({
        date: today,
        close,
        high,
        low,
        volume,
        time,
        provisional: time < '15:00:00' || clock < `${today} 15:05`,
      });
    }
  }
  return bars;
}

const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length;
export const ma = (bars: Bar[], i: number) => mean(bars.slice(i - 19, i + 1).map((b) => b.close));
export const price = (n: number) =>
  Number(n.toFixed(3)).toLocaleString('zh-CN', { minimumFractionDigits: 2 });

export function analyze(bars: Bar[], i: number) {
  if (i < 20 || i >= bars.length) throw new Error('至少需要 21 根日线');
  const prior = bars.slice(i - 20, i);
  const { close, volume, provisional } = bars[i];
  const basis = provisional ? '现价' : '收盘';
  const support = Math.min(...prior.map((b) => b.low));
  const resistance = Math.max(...prior.map((b) => b.high));
  const avg = ma(bars, i),
    prev = ma(bars, i - 1);
  const ratio = volume / mean(prior.map((b) => b.volume));
  const check = (label: string, value: string, pass: boolean | null) => ({ label, value, pass });
  const left = [
    check(`${basis}低于 MA20`, price(avg), close < avg),
    check(
      '守住前低，距离 ≤ 3%',
      `${((close / support - 1) * 100).toFixed(2)}%`,
      close >= support && close <= support * 1.03
    ),
    check(
      '成交量 ≤ 前20日均量的 0.8 倍',
      `${ratio.toFixed(3)} 倍`,
      provisional && ratio <= 0.8 ? null : ratio <= 0.8
    ),
    check(`${basis}高于昨日收盘`, price(prior[19].close), close > prior[19].close),
  ];
  const right = [
    check(`${basis}高于 MA20`, price(avg), close > avg),
    check(`${basis}突破前高`, price(resistance), close > resistance),
    check(
      '成交量 ≥ 前20日均量的 1.5 倍',
      `${ratio.toFixed(3)} 倍`,
      provisional && ratio < 1.5 ? null : ratio >= 1.5
    ),
    check('MA20 高于昨日均线', price(prev), avg > prev),
  ];
  const signal = left.every((c) => c.pass)
    ? '左侧候选'
    : right.every((c) => c.pass)
      ? '右侧候选'
      : '观望';
  return { left, right, signal, support, resistance, avg };
}
