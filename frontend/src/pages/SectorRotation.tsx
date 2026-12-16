import { useEffect, useMemo, useRef, useState } from 'react';
import {
  fetchRotation,
  rotationPeriods,
  type Interval,
  type Metric,
  type Snapshot,
} from '../utils/rotation';
import RotationComparison from './RotationComparison';
import './Strategy.css';
import './SectorRotation.css';

const intervals = { day: '日', week: '周', month: '月' } as const;
const metrics = { change: '涨跌幅', net: '资金净流入' } as const;
const ranges = {
  day: [8, 20, 60, 120, 250],
  week: [8, 12, 26, 52, 104],
  month: [8, 12, 18, 24],
};
const rangeUnits = { day: '个交易日', week: '周', month: '个月' };
type Period = ReturnType<typeof rotationPeriods>[number];
const signed = (n: number) => `${n > 0 ? '+' : ''}${n.toFixed(2)}`;
const movement = (n: number | null) =>
  n === null ? '首期' : n === 0 ? '持平' : `${n > 0 ? '↑' : '↓'}${Math.abs(n)}`;

function periodLabel(p: Period, interval: Interval) {
  if (interval === 'month') return p.key;
  if (interval === 'week') return `${p.start.slice(5)} 至 ${p.end.slice(5)}`;
  return p.end.slice(5);
}

// Split the line at cell boundaries so every point stays aligned with its date
// while the table scrolls or changes width. Rank 1 is always at the top.
function RankLine({ ranks, i, total }: { ranks: number[]; i: number; total: number }) {
  const y = (rank: number) => 5 + (30 * (rank - 1)) / Math.max(1, total - 1);
  const point = y(ranks[i]);
  const left = i ? `0,${(point + y(ranks[i - 1])) / 2}` : '';
  const right = i + 1 < ranks.length ? `100,${(point + y(ranks[i + 1])) / 2}` : '';
  return (
    <div className="rot-line" aria-hidden="true">
      <svg viewBox="0 0 100 40" preserveAspectRatio="none">
        <polyline
          points={`${left} 50,${point} ${right}`}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <i style={{ top: point }} />
    </div>
  );
}

function Board({ data }: { data: Snapshot }) {
  const [interval, setInterval] = useState<Interval>('day');
  const [sizes, setSizes] = useState({ day: 8, week: 8, month: 8 });
  const [metric, setMetric] = useState<Metric>('change');
  const [until, setUntil] = useState('');
  const [sector, setSector] = useState('');
  const [all, setAll] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const periods = useMemo(() => rotationPeriods(data, interval, metric), [data, interval, metric]);
  const index = until ? periods.findIndex((p) => p.end >= until) : periods.length - 1;
  const latest = periods[index];
  const windowSize = sizes[interval] || periods.length;
  const first = Math.max(0, index + 1 - windowSize);
  const visible = periods.slice(first, index + 1);
  const crossesYear = visible[0].start.slice(0, 4) !== latest.end.slice(0, 4);
  const leader = latest.rows[0];
  const active = sector || leader.code;
  const track = visible.map((p) => p.rows.find((r) => r.code === active)!);
  const ranks = track.map((row) => row.rank);
  const current = track[track.length - 1];
  const positive = latest.rows.filter((row) => row[metric] > 0).length;
  const peak = Math.max(0.001, ...visible.flatMap((p) => p.rows.map((r) => Math.abs(r[metric]))));
  const value = (n: number) => signed(n) + (metric === 'change' ? '%' : '亿');
  const jump = (offset: number) =>
    setUntil(periods[Math.min(periods.length - 1, Math.max(0, index + offset))].end);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, [interval, latest.end, windowSize]);
  return (
    <>
      <div className="rot-view" role="group" aria-label="页面指标">
        <span>分析指标</span>
        <div className="st-controls rot-segment">
          {(Object.keys(metrics) as Metric[]).map((key) => (
            <button key={key} aria-pressed={metric === key} onClick={() => setMetric(key)}>
              {metrics[key]}
            </button>
          ))}
        </div>
      </div>
      <RotationComparison data={data} metric={metric} />
      <section className="rot-leaderboard">
        <div className="rot-section-heading">
          <div>
            <small className="rot-kicker">03 / 排名变化</small>
            <h2>行业轮动榜</h2>
          </div>
          <small>
            {visible[0].start} 至 {latest.end} · 共 {visible.length} {rangeUnits[interval]}
          </small>
        </div>
        <div className="st-line rot-tools">
          <div className="st-controls" role="group" aria-label="轮动周期">
            {(Object.keys(intervals) as Interval[]).map((unit) => (
              <button key={unit} aria-pressed={interval === unit} onClick={() => setInterval(unit)}>
                按{intervals[unit]}
              </button>
            ))}
          </div>
          <label htmlFor="rotation-size" className="st-controls">
            显示范围
            <select
              id="rotation-size"
              value={sizes[interval]}
              onChange={(e) => setSizes({ ...sizes, [interval]: Number(e.target.value) })}
            >
              {ranges[interval].map((size) => (
                <option key={size} value={size}>
                  {size} {rangeUnits[interval]}
                </option>
              ))}
              <option value={0}>全部历史</option>
            </select>
          </label>
          <div className="st-controls">
            <button aria-label="更早一期" disabled={!index} onClick={() => jump(-1)}>
              ‹
            </button>
            <select
              aria-label="截至交易日"
              value={latest.end}
              onChange={(e) => setUntil(e.target.value)}
            >
              {periods
                .map((p) => (
                  <option value={p.end} key={p.key}>
                    {p.end}
                  </option>
                ))
                .reverse()}
            </select>
            <button
              aria-label="更晚一期"
              disabled={index === periods.length - 1}
              onClick={() => jump(1)}
            >
              ›
            </button>
            <button disabled={!until} onClick={() => setUntil('')}>
              最新
            </button>
          </div>
        </div>
        <div className="rot-stats" aria-live="polite">
          <div>
            <small>本期{metric === 'change' ? '涨幅第一' : '净流入第一'}</small>
            <strong>
              {leader.name} {value(leader[metric])}
            </strong>
          </div>
          <div>
            <small>{metric === 'change' ? '上涨' : '净流入'}行业</small>
            <strong>
              {positive} / {data.codes.length}
            </strong>
          </div>
          <div>
            <small>较上期新进前五</small>
            <strong>
              {index
                ? latest.rows
                    .slice(0, 5)
                    .filter((r) => (r.move ?? 0) + r.rank > 5)
                    .map((r) => r.name)
                    .join('、') || '无'
                : '—'}
            </strong>
          </div>
        </div>
        <div className="st-line rot-track">
          <label>
            追踪行业{' '}
            <select value={sector} onChange={(e) => setSector(e.target.value)}>
              <option value="">跟随本期第一</option>
              {data.codes.map((code, i) => (
                <option key={code} value={code}>
                  {data.names[i]}
                </option>
              ))}
            </select>
          </label>
          <span>
            {current.name} · 第 {current.rank} 名（{movement(current.move)}）
          </span>
          <small>点击任意板块，查看它在各期的排名</small>
        </div>
        <div
          className="rot-scroll"
          tabIndex={0}
          ref={scroller}
          role="region"
          aria-label="板块轮动历史"
        >
          <table aria-label={`行业${metrics[metric]}排名`}>
            <thead>
              <tr>
                <th scope="col">排名</th>
                {visible.map((p) => (
                  <th key={p.key} scope="col" title={`${p.start} — ${p.end}`}>
                    {crossesYear && interval !== 'month' && <small>{p.end.slice(0, 4)} 年</small>}
                    {periodLabel(p, interval)}
                    {interval !== 'day' && <small>{p.count} 个交易日</small>}
                  </th>
                ))}
              </tr>
              <tr className="rot-rank">
                <th scope="row">{current.name}</th>
                {track.map((r, i) => (
                  <td key={visible[i].key}>
                    <RankLine ranks={ranks} i={i} total={data.codes.length} />
                    <b>#{r.rank}</b> {movement(r.move)}
                    <small>{value(r[metric])}</small>
                  </td>
                ))}
              </tr>
            </thead>
            <tbody>
              {latest.rows.slice(0, all ? undefined : 5).map((_, rank) => (
                <tr key={rank}>
                  <th scope="row">{rank + 1}</th>
                  {visible.map((p) => {
                    const row = p.rows[rank];
                    const n = row[metric];
                    const color = n > 0 ? 'var(--st-up)' : 'var(--st-down)';
                    const intensity = n === 0 ? 0 : 6 + 33 * Math.sqrt(Math.abs(n) / peak);
                    return (
                      <td key={p.key}>
                        <button
                          aria-pressed={row.code === active}
                          onClick={() => setSector(row.code)}
                          style={{
                            background: `color-mix(in srgb, ${color} ${intensity}%, var(--st-surface))`,
                          }}
                          title={`${p.end} · ${row.name} · ${signed(row.change)}% · 净流入 ${signed(row.net)} 亿元`}
                        >
                          <b>{row.name}</b>
                          {value(n)}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="st-line rot-bottom">
          <button disabled={!first} onClick={() => jump(-windowSize)}>
            上一组
          </button>
          <button aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? '仅看前五' : `展开全部 ${data.codes.length} 个行业`}
          </button>
          <button disabled={index === periods.length - 1} onClick={() => jump(windowSize)}>
            下一组
          </button>
        </div>
        <p>
          红色表示{metric === 'change' ? '上涨' : '净流入'}，绿色表示
          {metric === 'change' ? '下跌' : '净流出'}。颜色越深，绝对值越大。↑ ↓
          表示相对上一期的名次变化。
        </p>
      </section>
      <p className="rot-source">
        新浪财经 ·
        申万一级行业。按交易日、自然周（周一起）或自然月统计，首尾不足整期时按已有交易日计算。涨跌幅按板块日均涨跌幅复合计算，并非行业指数收益率；资金净流入按日加总，单位为亿元。
      </p>
    </>
  );
}

export default function SectorRotation() {
  const [data, setData] = useState<Snapshot>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    fetchRotation(controller.signal).then(
      (snapshot) => {
        if (!controller.signal.aborted) setData(snapshot);
      },
      () => {
        if (!controller.signal.aborted) setFailed(true);
      }
    );
    return () => controller.abort();
  }, [attempt]);
  const dates = data && Object.keys(data.days).sort();
  return (
    <article className="strategy rotation">
      <header className="rot-hero">
        <div>
          <small className="rot-kicker">A 股市场观察 / 申万一级</small>
          <h1>板块轮动</h1>
          <p>比较行业强弱与资金去向，回看市场热点如何交替。</p>
        </div>
        {dates && data && (
          <div className="rot-coverage">
            <small>数据截至</small>
            <strong>{dates[dates.length - 1]}</strong>
            <span>
              {data.codes.length} 个行业 · {dates.length} 个交易日
            </span>
          </div>
        )}
      </header>
      {data ? (
        <Board data={data} />
      ) : failed ? (
        <p role="alert">
          历史数据暂不可用。 <button onClick={() => setAttempt((n) => n + 1)}>重试</button>
        </p>
      ) : (
        <p role="status">正在读取板块历史行情…</p>
      )}
    </article>
  );
}
