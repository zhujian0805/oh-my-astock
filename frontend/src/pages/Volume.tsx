import { useEffect, useState } from 'react';
import Trend from './Trend';
import { type Bar, isETF, marketSymbol } from '../utils/strategy';
import { cmf, fetchFlows, Flows, flowSum, snapshotFlow, volumeStats } from '../utils/volume';

const signed = (n: number) => `${n > 0 ? '+' : ''}${n.toFixed(2)}`;
const hands = (n: number) => `${Math.round(n).toLocaleString('zh-CN')} 手`;
const cash = (n?: number) =>
  n === undefined ? '—' : Math.abs(n) >= 1e8 ? `${signed(n / 1e8)} 亿` : `${signed(n / 1e4)} 万`;
const color = (n: number) =>
  n > 0 ? 'var(--st-up)' : n < 0 ? 'var(--st-down)' : 'var(--st-average)';

type Props = { code: string; bars: Bar[]; i: number; quote?: string[] };

export default function Volume({ code, bars, i, quote }: Props) {
  const etf = isETF(code);
  const [flows, setFlows] = useState<Flows>(new Map());
  const [backup, setBackup] = useState<Record<string, unknown>>();
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading');
  const [attempt, retry] = useState(0);
  const [days, setDays] = useState(20);
  const [cursor, setCursor] = useState<string>();
  const [mode, setMode] = useState<'main' | 'cmf'>('main');
  const latest = i === bars.length - 1;
  const latestDate = bars[bars.length - 1].date;
  useEffect(() => {
    if (etf) return;
    const controller = new AbortController();
    async function refresh() {
      const data = await fetchFlows(code, controller.signal).catch(() => undefined);
      if (controller.signal.aborted) return;
      if (data) setFlows(data);
      setState(data ? 'ready' : 'failed');
      if (!latest || data?.has(latestDate)) {
        setBackup(undefined);
        return;
      }
      try {
        const symbol = marketSymbol(code);
        const res = await fetch(`/flow/${symbol}`, {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
          cache: 'no-store',
        });
        const snapshot = res.ok ? await res.json() : undefined;
        if (!controller.signal.aborted) setBackup(snapshot);
      } catch {
        if (!controller.signal.aborted) setBackup(undefined);
      }
    }
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden && latest) refresh();
    }, 60000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [code, attempt, latest, latestDate, etf]);
  const bar = bars[i];
  const snapshot =
    latest && quote?.[30]?.startsWith(bar.date.replace(/-/g, '')) ? quote : undefined;
  const { averages, change } = volumeStats(bars, i);
  const history = bars.slice(0, i + 1);
  const first = Math.max(1, i - days + 1);
  const series = history.slice(first).map((b, j) => ({
    ...b,
    delta: b.close - bars[first + j - 1].close,
    flow: flows.get(b.date),
    pressure: cmf(bars, first + j),
  }));
  const point = series.find((b) => b.date === cursor) ?? series[series.length - 1];
  const available = series.some((b) => b.flow);
  const main = available && mode === 'main';
  const values = series.map((b) => (main ? b.flow?.main : b.pressure));
  const peak = Math.max(...series.map((b) => b.volume));
  const limit = Math.max(...values.map((n) => Math.abs(n ?? 0))) || 1;
  const fallback =
    latest && backup && !flows.has(bar.date) ? snapshotFlow(backup, bar.volume) : undefined;
  const flow = flows.get(bar.date) ?? fallback;
  const buy = Number(snapshot?.[7]);
  const sell = Number(snapshot?.[8]);
  const selectedFlow = point.date === bar.date ? flow?.main : point.flow?.main;
  const title = etf ? '成交量与价量压力' : '成交量与资金走势';
  return (
    <section id="volume" aria-label={title}>
      <div className="st-line">
        <h2>{title}</h2>
        <select
          aria-label="量能区间"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
        >
          {[10, 20, 60].map((n) => (
            <option key={n} value={n}>
              近 {n} 日
            </option>
          ))}
        </select>
      </div>
      <div className="st-legend">
        <b>
          {bar.date} · {hands(bar.volume)}
        </b>
        <span>
          较昨日全天 <Trend delta={change}>{signed(change)}%</Trend>
        </span>
        {snapshot && (
          <>
            {Number(snapshot[37]) > 0 && (
              <span>成交额 {(Number(snapshot[37]) / 10000).toFixed(2)} 亿元</span>
            )}
            {snapshot[38] && Number.isFinite(Number(snapshot[38])) && (
              <span>换手率 {snapshot[38]}%</span>
            )}
            {Number(snapshot[49]) > 0 && (
              <span>
                量比 <Trend delta={Number(snapshot[49]) - 1}>{snapshot[49]}</Trend>
              </span>
            )}
          </>
        )}
      </div>
      <div className="st-legend">
        {averages.map(({ n, avg, ratio }) => (
          <span key={n}>
            前{n}日均量 {hands(avg)} ·{' '}
            <Trend delta={Number(ratio.toFixed(2)) - 1}>{ratio.toFixed(2)} 倍</Trend>
          </span>
        ))}
      </div>
      {bar.provisional && (
        <p>盘中累计量与前期全天均量比较，不能直接判定缩量。腾讯量比按交易时间折算。</p>
      )}
      {buy >= 0 && sell >= 0 && buy + sell > 0 && (
        <p>
          外盘（主动买）{hands(buy)} · 内盘（主动卖）{hands(sell)} · 外盘占内外盘合计{' '}
          {((100 * buy) / (buy + sell)).toFixed(1)}%。内外盘按成交方向划分，不区分订单规模。
        </p>
      )}
      <div className="st-line">
        <h3>每日成交量</h3>
        <small>红涨 · 绿跌 · 灰平盘</small>
      </div>
      <div className="vol-plot" onMouseLeave={() => setCursor(undefined)}>
        {series.map((b, j) => (
          <button
            key={b.date}
            aria-label={`${b.date} ${hands(b.volume)}`}
            aria-pressed={point.date === b.date}
            onMouseEnter={() => setCursor(b.date)}
            onFocus={() => setCursor(b.date)}
            onClick={() => setCursor(b.date)}
          >
            <span
              style={{
                bottom: '55%',
                height: `${(42 * b.volume) / peak}%`,
                background: color(b.delta),
              }}
            />
            {values[j] === undefined ? (
              <span className="vol-missing" />
            ) : (
              <span
                style={{
                  bottom: `${23 + Math.min(0, values[j]! / limit) * 20}%`,
                  height: `${Math.abs(values[j]! / limit) * 20}%`,
                  background: color(values[j]!),
                }}
              />
            )}
          </button>
        ))}
      </div>
      <div className="st-line">
        <small>{series[0].date}</small>
        <b>{main ? '主力净流入' : '价量压力 CMF20'} · 零线上正下负</b>
        <small>{bar.date}</small>
      </div>
      <div className="st-line">
        <p>
          {point.date} · {hands(point.volume)}
          {!etf && (
            <>
              {' '}
              · 主力 <Trend delta={selectedFlow}>{cash(selectedFlow)}</Trend>
            </>
          )}{' '}
          · CMF20 <Trend delta={point.pressure}>{point.pressure?.toFixed(3) ?? '—'}</Trend>
        </p>
        {available && (
          <button onClick={() => setMode(main ? 'cmf' : 'main')}>
            {main ? '查看 CMF20' : '查看主力走势'}
          </button>
        )}
      </div>
      <small>
        悬停或点选柱子查看当日数据。CMF20
        按近20日收盘在高低价区间的位置加权成交量，正值偏强、负值偏弱，不是实际资金金额。灰点表示缺数据。
      </small>
      {!etf && (
        <>
          <h3>主力资金 · {bar.date}</h3>
          {state === 'failed' && (
            <p role="alert">
              东方财富历史资金暂不可用。{flows.size > 0 ? '保留上次查询结果。' : ''}{' '}
              <button
                onClick={() => {
                  setState('loading');
                  retry((n) => n + 1);
                }}
              >
                重试资金
              </button>
            </p>
          )}
          {state === 'loading' && <p role="status">正在查询资金流向…</p>}
          {state === 'ready' && !flow && <p>所选交易日的资金数据尚未提供。</p>}
          {fallback && (
            <p>
              新浪财经最新快照 ·
              按超大单和大单的主动买入额减卖出额计算。仅展示最新净额，不与东方财富历史数据混算。
            </p>
          )}
          {(available || fallback) && (
            <>
              <div className="st-legend">
                {(fallback ? [1] : [1, 5, 10, 20]).map((n) => {
                  const sum = fallback?.main ?? flowSum(history, flows, n);
                  return (
                    <span key={n}>
                      {n === 1 ? '当日' : `近${n}日`}净流入 <Trend delta={sum}>{cash(sum)}</Trend>
                    </span>
                  );
                })}
              </div>
              {flow && (
                <>
                  <p>
                    主力净额占成交额 <Trend delta={flow.share}>{signed(flow.share)}%</Trend>
                  </p>
                  <div className="st-grid">
                    {(
                      [
                        ['超大单', flow.extra],
                        ['大单', flow.large],
                        ['中单', flow.medium],
                        ['小单', flow.small],
                      ] as const
                    ).map(([label, value]) => (
                      <div className="st-line" key={label}>
                        {label}净额 <Trend delta={value}>{cash(value)}</Trend>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </>
          )}
          <p>
            主力指大单和超大单合计，不代表特定机构。正数为净流入，负数为净流出。历史资金来自东方财富，缺日不累计。资金数据可能延迟。
          </p>
        </>
      )}
    </section>
  );
}
