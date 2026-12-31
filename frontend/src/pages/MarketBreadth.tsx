import { useEffect, useState } from 'react';
import { formatPercent } from '../utils/formatters';
import { getMarket } from '../utils/research';
import type { Bar } from '../utils/strategy';
import Trend from './Trend';

type Side = 'up' | 'down';
type Performance = { total: number; sample: number; average: number | null; rising: number; falling: number };
type LimitOverview = {
  date: string;
  previous_date: string;
  counts: Record<Side, number>;
  previous: Record<Side, Performance>;
};

const sides = [['up', '涨停', 'text-red-700 dark:text-red-300'], ['down', '跌停', 'text-green-700 dark:text-green-300']] as const;
const card = 'rounded-xl bg-white dark:bg-gray-800 p-5 shadow-sm';

export function useIndexBars(symbol: string) {
  const [bars, setBars] = useState<Bar[] | null>();
  useEffect(() => {
    const controller = new AbortController();
    getMarket(symbol, controller.signal)
      .then(({ bars }) => { if (!controller.signal.aborted) setBars(bars.length >= 2 ? bars : null); })
      .catch(() => { if (!controller.signal.aborted) setBars(null); });
    return () => controller.abort();
  }, [symbol]);
  return bars;
}

function LimitComparison() {
  const [data, setData] = useState<LimitOverview | null>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/market/limit-overview', { signal: controller.signal, cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error('涨跌停数据暂不可用');
        return response.json() as Promise<LimitOverview>;
      })
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch(() => { if (!controller.signal.aborted) setData(null); });
    return () => controller.abort();
  }, [attempt]);

  if (!data) return (
    <section className={card}>
      <h2 className="font-semibold">涨停与跌停</h2>
      <p className="mt-2 text-sm" aria-live="polite">
        {data === null ? '涨跌停数据暂不可用。' : '正在查询涨跌停数据…'}
      </p>
      {data === null && <button type="button" className="min-h-11 text-sm underline" onClick={() => {
        setData(undefined);
        setAttempt(attempt + 1);
      }}>重试涨跌停数据</button>}
    </section>
  );

  return (
    <section className={card}>
      <h2 className="font-semibold">涨停与跌停</h2>
      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">行情日 <time dateTime={data.date}>{data.date}</time> · 东方财富股池</p>
      <dl className="my-4 grid grid-cols-2 gap-3">
        {sides.map(([key, label, color]) => (
          <div key={key} className="rounded-lg bg-gray-50 dark:bg-gray-900/50 p-3">
            <dt className="text-sm">{label}家数</dt>
            <dd className={`text-2xl font-semibold tabular-nums ${color}`}>{data.counts[key]}</dd>
          </div>
        ))}
      </dl>
      <h3 className="font-medium">上一交易日涨跌停股表现</h3>
      <table className="mt-2 w-full tabular-nums text-sm">
        <caption className="pb-2 text-left text-gray-600 dark:text-gray-400">{data.previous_date} 股池 → {data.date} 行情</caption>
        <thead><tr className="border-b dark:border-gray-700 text-right">
          <th scope="col" className="py-2 text-left">股池</th>
          <th scope="col">平均涨跌</th>
          <th scope="col">上涨 / 下跌</th>
          <th scope="col">有效 / 总数</th>
        </tr></thead>
        <tbody>{sides.map(([key, label]) => {
          const row = data.previous[key];
          return <tr key={key} className="border-b dark:border-gray-700 text-right">
            <th scope="row" className="py-2 text-left font-medium">{label}</th>
            <td>{row.average === null ? '—' : <Trend delta={row.average}>{formatPercent(row.average)}</Trend>}</td>
            <td>{row.sample ? `${row.rising} / ${row.falling}` : '—'}</td>
            <td>{row.sample} / {row.total}</td>
          </tr>;
        })}</tbody>
      </table>
      <p className="mt-3 text-xs text-gray-600 dark:text-gray-400">个股涨跌幅来自腾讯行情，按有效样本等权平均；无当日成交的股票不计入。</p>
    </section>
  );
}

function SizeComparison({ large }: { large: Bar[] | null | undefined }) {
  const small = useIndexBars('sh000852');
  const current = large?.[large.length - 1];
  const prior = large?.[large.length - 2];
  const smallCurrent = small?.[small.length - 1];
  const smallPrior = small?.[small.length - 2];
  const moves = current && prior && smallCurrent && smallPrior &&
    current.date === smallCurrent.date && prior.date === smallPrior.date
    ? {
        date: current.date,
        provisional: current.provisional || smallCurrent.provisional,
        large: 100 * (current.close / prior.close - 1),
        small: 100 * (smallCurrent.close / smallPrior.close - 1),
      }
    : null;
  const spread = moves ? moves.small - moves.large : 0;

  return (
    <section className={card}>
      <h2 className="font-semibold">大小盘对比</h2>
      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">沪深 300（大盘）与中证 1000（小盘）</p>
      {moves ? (
        <>
          <dl className="my-4 grid grid-cols-2 gap-3">
            {([['大盘 · 沪深 300', moves.large], ['小盘 · 中证 1000', moves.small]] as const).map(([label, move]) => (
              <div key={label} className="rounded-lg bg-gray-50 dark:bg-gray-900/50 p-3">
                <dt className="text-sm">{label}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums"><Trend delta={move}>{formatPercent(move)}</Trend></dd>
              </div>
            ))}
          </dl>
          <p className="text-sm">小盘 − 大盘：<b className="tabular-nums">{spread > 0 ? '+' : ''}{spread.toFixed(2)} 个百分点</b></p>
          <p className="mt-2 text-xs text-gray-600 dark:text-gray-400"><time dateTime={moves.date}>{moves.date}</time> · {moves.provisional ? '盘中' : '收盘'}</p>
        </>
      ) : <p className="mt-4 text-sm">{large === undefined || small === undefined ? '正在查询指数行情…' : '暂无同一交易日的可比指数行情。'}</p>}
    </section>
  );
}

export default function MarketBreadth({ large }: { large: Bar[] | null | undefined }) {
  return <div className="mt-5 grid items-start gap-4 lg:grid-cols-2">
    <LimitComparison />
    <SizeComparison large={large} />
  </div>;
}
