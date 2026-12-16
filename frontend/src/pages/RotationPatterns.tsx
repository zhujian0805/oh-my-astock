import { useEffect, useMemo, useRef, useState } from 'react';
import type { Interval, Snapshot } from '../utils/rotation';
import { directionStats, patternPeriods, successors } from '../utils/rotationPatterns';

const units = { day: '日', week: '周', month: '月' };
const percent = (hits: number, total: number) =>
  total ? `${((100 * hits) / total).toFixed(1)}%` : '—';

function Frequency({ hits, total }: { hits: number; total: number }) {
  return (
    <td>
      <b>{percent(hits, total)}</b>
      <small>{total ? `${hits} / ${total} 次` : '无样本'}</small>
    </td>
  );
}

export default function RotationPatterns({
  data,
  dates,
  selected,
}: {
  data: Snapshot;
  dates: string[];
  selected: string[];
}) {
  const [interval, setInterval] = useState<Interval>('day');
  const [showAll, setShowAll] = useState(false);
  const [focus, setFocus] = useState('');
  const periods = useMemo(() => patternPeriods(data, dates, interval), [data, dates, interval]);
  const codes = showAll ? data.codes : selected;
  const active = codes.includes(focus) ? focus : codes[0];
  const name = (code: string) => data.names[data.codes.indexOf(code)];
  const unit = units[interval];
  const rows = useMemo(
    () =>
      codes.map((code) => {
        const changes = periods.map((p) => p.rows.find((r) => r.code === code)!.change);
        return { code, changes, ...directionStats(changes) };
      }),
    [codes, periods]
  );
  const relay = useMemo(() => successors(periods, active), [periods, active]);
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scroll.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, [periods, showAll]);
  const peak = Math.max(0.001, ...rows.flatMap((row) => row.changes.map(Math.abs)));
  return (
    <section className="rot-patterns" aria-labelledby="pattern-title">
      <div className="rot-section-heading">
        <div>
          <small className="rot-kicker">02 / 历史统计</small>
          <h2 id="pattern-title">板块涨跌规律</h2>
        </div>
        <div className="st-controls">
          <select
            aria-label="涨跌统计周期"
            value={interval}
            onChange={(e) => setInterval(e.target.value as Interval)}
          >
            <option value="day">按交易日</option>
            <option value="week">按自然周</option>
            <option value="month">按自然月</option>
          </select>
          <button aria-pressed={showAll} onClick={() => setShowAll(!showAll)}>
            {showAll ? '仅看已选行业' : '查看全部行业'}
          </button>
        </div>
      </div>
      <p>
        沿用上方日期范围，按每{unit}涨跌幅统计。
        {interval !== 'day' && '仅计完整覆盖且已确认结束的周期。'}
        {periods.length > 0 &&
          `${periods[0].start} 至 ${periods[periods.length - 1].end}，共 ${periods.length} 期。`}
      </p>
      {!codes.length || !periods.length ? (
        <p role="status" className="rot-empty">
          {!codes.length
            ? '请在上方选择行业，或查看全部行业。'
            : '区间内没有可统计的完整周期，请扩大日期范围或切换周期。'}
        </p>
      ) : (
        <>
          <div
            ref={scroll}
            className="rot-scroll pattern-grid"
            role="region"
            tabIndex={0}
            aria-label="逐期涨跌幅热力图"
          >
            <table aria-label="各行业逐期涨跌幅">
              <thead>
                <tr>
                  <th scope="col">行业</th>
                  {periods.map((p) => (
                    <th key={p.key} scope="col" title={`${p.start} 至 ${p.end}`}>
                      {interval === 'month' ? p.key : p.end.slice(5)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.code}>
                    <th scope="row">{name(row.code)}</th>
                    {row.changes.map((n, i) => {
                      const color = n > 0 ? 'var(--st-up)' : 'var(--st-down)';
                      const strength =
                        Math.abs(n) < 1e-10 ? 0 : 8 + 36 * Math.sqrt(Math.abs(n) / peak);
                      return (
                        <td
                          key={periods[i].key}
                          title={`${name(row.code)} · ${periods[i].start} 至 ${periods[i].end}`}
                          style={{
                            background: `color-mix(in srgb, ${color} ${strength}%, var(--st-surface))`,
                          }}
                        >
                          {n >= 0.005 ? '+' : ''}
                          {(Math.abs(n) < 0.005 ? 0 : n).toFixed(2)}%
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            每行固定一个行业，红涨绿跌，颜色越深幅度越大。左右滚动查看早期表现，列日期为期末交易日。
          </p>
          <div
            className="rot-scroll pattern-stats"
            role="region"
            tabIndex={0}
            aria-label="连续涨跌与次期表现"
          >
            <table aria-label="行业涨跌延续和反转频率">
              <thead>
                <tr>
                  {['行业', '期末状态', '最长连涨 / 连跌', '上涨占比', '涨后续涨', '跌后反弹'].map(
                    (title) => (
                      <th key={title} scope="col">
                        {title}
                      </th>
                    )
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.code}>
                    <th scope="row">{name(r.code)}</th>
                    <td
                      style={{
                        color:
                          r.run > 0 ? 'var(--st-up)' : r.run < 0 ? 'var(--st-down)' : undefined,
                      }}
                    >
                      {r.run
                        ? `${Math.abs(r.run) > 1 ? '连' : ''}${r.run > 0 ? '涨' : '跌'} ${Math.abs(r.run)} ${unit}`
                        : '平盘'}
                    </td>
                    <td>
                      {r.longestUp} {unit} / {r.longestDown} {unit}
                    </td>
                    <Frequency hits={r.up} total={periods.length} />
                    <Frequency {...r.afterUp} />
                    <Frequency {...r.afterDown} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            涨后续涨、跌后反弹均看下一期是否上涨。平盘会中断连续涨跌；区间最后一期没有后续结果，不计入这两项分母。
          </p>
          <div className="pattern-relay">
            <div className="st-line">
              <h3>领涨之后，谁接力？</h3>
              <select
                value={active}
                aria-label="领涨行业"
                onChange={(e) => setFocus(e.target.value)}
              >
                {codes.map((code) => (
                  <option key={code} value={code}>
                    {name(code)}
                  </option>
                ))}
              </select>
            </div>
            {!relay.total ? (
              <p>该区间内没有{name(active)}上涨、位居前五且能观察到下一期的样本。</p>
            ) : (
              <>
                <p>
                  {name(active)}上涨且位居前五的 {relay.total}{' '}
                  次可观察样本中，下一期仍上涨且留在前五的有{' '}
                  <b>
                    {relay.retained} 次（{percent(relay.retained, relay.total)}）
                  </b>
                  。
                </p>
                {relay.top.length ? (
                  <>
                    <small>下一期新进入上涨前五的行业 · 按出现次数排序</small>
                    <ol>
                      {relay.top.map(([code, count]) => (
                        <li key={code}>
                          <b>{name(code)}</b>
                          <span>
                            {count} / {relay.total} 次
                          </span>
                          <meter
                            min={0}
                            max={relay.total}
                            value={count}
                            aria-label={`${name(code)}接力次数`}
                          />
                          <strong>{percent(count, relay.total)}</strong>
                        </li>
                      ))}
                    </ol>
                  </>
                ) : (
                  <p>下一期未出现新进入上涨前五的行业。</p>
                )}
                <small>
                  {relay.total < 10 && '样本不足 10 次。'}
                  同一期可有多个行业新进前五，频率不相加。历史共现不代表因果或未来涨跌。
                </small>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}
