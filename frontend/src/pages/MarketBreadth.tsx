import { useEffect, useState } from 'react';
import { formatPercent, trendDirection } from '../utils/formatters';
import { getMarket } from '../utils/research';
import type { Bar } from '../utils/strategy';

type Side = 'up' | 'down';
type Performance = {
  total: number;
  sample: number;
  average: number | null;
  rising: number;
  falling: number;
};
type LimitOverview = {
  date: string;
  previous_date: string;
  counts: Record<Side, number>;
  previous: Record<Side, Performance>;
};

const sides = [
  ['up', '涨停'],
  ['down', '跌停'],
] as const;
const card = 'min-w-0 rounded-xl bg-white dark:bg-gray-800 p-4 sm:p-5 shadow-sm';
const muted = 'text-sm text-gray-600 dark:text-gray-400';

export function MarketMove({ value }: { value: number }) {
  return (
    <span className={`st-trend st-${trendDirection(value)} whitespace-nowrap`}>
      {formatPercent(value)}
    </span>
  );
}

export function useIndexBars(symbol: string) {
  const [bars, setBars] = useState<Bar[] | null>();
  useEffect(() => {
    const controller = new AbortController();
    getMarket(symbol, controller.signal)
      .then(({ bars }) => {
        if (!controller.signal.aborted) setBars(bars.length >= 2 ? bars : null);
      })
      .catch(() => {
        if (!controller.signal.aborted) setBars(null);
      });
    return () => controller.abort();
  }, [symbol]);
  return bars;
}

function useLimitOverview() {
  const [data, setData] = useState<LimitOverview | null>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/market/limit-overview', { signal: controller.signal, cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error('涨跌停数据暂不可用');
        return response.json() as Promise<LimitOverview>;
      })
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!controller.signal.aborted) setData(null);
      });
    return () => controller.abort();
  }, [attempt]);

  return {
    data,
    retry: () => {
      setData(undefined);
      setAttempt((current) => current + 1);
    },
  };
}

function LimitCounts({ data, retry }: ReturnType<typeof useLimitOverview>) {
  const total = data ? data.counts.up + data.counts.down : 0;
  return (
    <section className={card}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="font-semibold">涨停与跌停</h2>
        {data && (
          <time className={muted} dateTime={data.date}>
            {data.date}
          </time>
        )}
      </div>
      {data ? (
        <>
          <dl className="mt-4 flex items-end justify-between gap-3">
            {sides.map(([key, label]) => (
              <div key={key} className={key === 'down' ? 'text-right' : undefined}>
                <dt className={muted}>{label}</dt>
                <dd className={`mt-0.5 text-2xl font-semibold tabular-nums st-${key}`}>
                  {data.counts[key]}
                  <span className="ml-1 text-sm font-normal">家</span>
                </dd>
              </div>
            ))}
          </dl>
          <div
            aria-hidden="true"
            className="my-3 flex h-1.5 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-700"
          >
            {total > 0 &&
              sides.map(([key]) => (
                <span
                  key={key}
                  className="h-full"
                  style={{
                    width: `${(100 * data.counts[key]) / total}%`,
                    backgroundColor: `var(--market-${key})`,
                  }}
                />
              ))}
          </div>
          <p className={muted}>东方财富股池 · 盘中实时变化</p>
        </>
      ) : (
        <>
          <p className={`${muted} mt-3`} aria-live="polite">
            {data === null ? '涨跌停数据暂不可用。' : '正在查询涨跌停数据…'}
          </p>
          {data === null && (
            <button type="button" className="min-h-11 text-sm underline" onClick={retry}>
              重试涨跌停数据
            </button>
          )}
        </>
      )}
    </section>
  );
}

function PreviousSession({ data }: { data: LimitOverview }) {
  return (
    <section className={`${card} lg:col-span-2`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="font-semibold">上一交易日涨跌停股表现</h2>
        <p className={`${muted} tabular-nums`}>
          <time dateTime={data.previous_date}>{data.previous_date}</time> →{' '}
          <time dateTime={data.date}>{data.date}</time>
        </p>
      </div>
      <table className="mt-3 w-full tabular-nums text-sm">
        <caption className="sr-only">上一交易日涨跌停股次日表现</caption>
        <thead className="bg-gray-50 dark:bg-gray-900/50">
          <tr className="text-right">
            <th scope="col" className="rounded-l-md py-2 pl-2 text-left">
              指标
            </th>
            <th scope="col" className="px-2">
              昨日涨停
            </th>
            <th scope="col" className="rounded-r-md px-2">
              昨日跌停
            </th>
          </tr>
        </thead>
        <tbody>
          <tr className="border-b border-gray-100 dark:border-gray-700 text-right">
            <th scope="row" className="py-2 pl-2 text-left font-medium">
              平均涨跌幅
            </th>
            {sides.map(([key]) => {
              const average = data.previous[key].average;
              return (
                <td key={key} className="px-2">
                  {average === null ? '—' : <MarketMove value={average} />}
                </td>
              );
            })}
          </tr>
          <tr className="border-b border-gray-100 dark:border-gray-700 text-right">
            <th scope="row" className="py-2 pl-2 text-left font-medium">
              上涨 / 下跌
            </th>
            {sides.map(([key]) => {
              const { rising, falling, sample } = data.previous[key];
              return (
                <td key={key} className="px-2">
                  {sample ? `${rising} / ${falling}` : '—'}
                </td>
              );
            })}
          </tr>
          <tr className="text-right">
            <th scope="row" className="py-2 pl-2 text-left font-medium">
              有效 / 总数
            </th>
            {sides.map(([key]) => (
              <td key={key} className="px-2">
                {data.previous[key].sample} / {data.previous[key].total}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
      <p className="mt-3 text-xs text-gray-600 dark:text-gray-400">
        个股涨跌幅来自腾讯行情，按有效样本等权平均；无当日成交的股票不计入。
      </p>
    </section>
  );
}

function SizeComparison({ large }: { large: Bar[] | null | undefined }) {
  const small = useIndexBars('sh000852');
  const current = large?.[large.length - 1];
  const prior = large?.[large.length - 2];
  const smallCurrent = small?.[small.length - 1];
  const smallPrior = small?.[small.length - 2];
  const moves =
    current &&
    prior &&
    smallCurrent &&
    smallPrior &&
    current.date === smallCurrent.date &&
    prior.date === smallPrior.date
      ? {
          date: current.date,
          provisional: current.provisional || smallCurrent.provisional,
          large: 100 * (current.close / prior.close - 1),
          small: 100 * (smallCurrent.close / smallPrior.close - 1),
        }
      : null;
  const spread = moves ? Number((moves.small - moves.large).toFixed(2)) : 0;

  return (
    <section className={card}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="font-semibold">大小盘对比</h2>
        {moves && (
          <p className={muted}>
            <time dateTime={moves.date}>{moves.date}</time> · {moves.provisional ? '盘中' : '收盘'}
          </p>
        )}
      </div>
      {moves ? (
        <>
          <dl className="mt-4 flex items-end justify-between gap-3">
            <div>
              <dt className={muted}>大盘 · 沪深 300</dt>
              <dd className="mt-0.5 text-2xl tabular-nums">
                <MarketMove value={moves.large} />
              </dd>
            </div>
            <div className="text-right">
              <dt className={muted}>小盘 · 中证 1000</dt>
              <dd className="mt-0.5 text-2xl tabular-nums">
                <MarketMove value={moves.small} />
              </dd>
            </div>
          </dl>
          <p className={`${muted} mt-3 border-t border-gray-100 pt-3 dark:border-gray-700`}>
            {spread === 0 ? (
              '两者涨跌幅持平'
            ) : (
              <>
                {spread > 0 ? '小盘领先大盘' : '大盘领先小盘'}{' '}
                <strong className="tabular-nums">{Math.abs(spread).toFixed(2)}</strong> 个百分点
              </>
            )}
          </p>
        </>
      ) : (
        <p className="mt-4 text-sm">
          {large === undefined || small === undefined
            ? '正在查询指数行情…'
            : '暂无同一交易日的可比指数行情。'}
        </p>
      )}
    </section>
  );
}

export default function MarketBreadth({ large }: { large: Bar[] | null | undefined }) {
  const limits = useLimitOverview();
  return (
    <div className="mt-4 grid gap-4 lg:grid-cols-2">
      <LimitCounts {...limits} />
      <SizeComparison large={large} />
      {limits.data && <PreviousSession data={limits.data} />}
    </div>
  );
}
