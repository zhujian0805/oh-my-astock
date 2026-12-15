import { useEffect, useState } from 'react';
import { amount, fetchSeries, summarize, type DailyFlow, type FlowRow } from '../utils/marketFlow';
import Trend from './Trend';

function total(value?: number) {
  return value === undefined ? '—' : <Trend delta={value}>{amount(value)}</Trend>;
}

export default function FlowHistory({
  group,
  rows,
  close,
}: {
  group: number;
  rows: FlowRow[];
  close: () => void;
}) {
  const [history, setHistory] = useState<Record<string, DailyFlow[]>>({});
  const [period, setPeriod] = useState(rows.length === 1 ? 5 : 10);
  const [filter, setFilter] = useState('');
  const [matrix, setMatrix] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const queue = [{ group: 7, code: 'hs_a' }, ...rows.map(({ code }) => ({ group, code }))];
    async function worker() {
      while (!controller.signal.aborted) {
        const item = queue.shift();
        if (!item) return;
        const days = await fetchSeries(item.group, item.code, controller.signal).catch(() => []);
        if (!controller.signal.aborted) setHistory((prev) => ({ ...prev, [item.code]: days }));
      }
    }
    // Limit simultaneous upstream requests when comparing a whole industry classification.
    for (let i = 0; i < 4; i++) void worker();
    return () => controller.abort();
  }, [group, rows, attempt]);

  const dates = history.hs_a?.map((day) => day.date) ?? [];
  const loading = Object.keys(history).length < rows.length + 1;
  const compared = rows.map((row) => ({
    ...row,
    ...summarize(history[row.code] ?? [], dates, period),
  }));
  const visible = compared
    .filter((row) => !filter || row.status === filter)
    .sort((a, b) => (b.net ?? -Infinity) - (a.net ?? -Infinity));
  const missing = compared.filter((row) => row.net === undefined).length;
  const persistent = compared
    .filter((row) => row.status === '持续流入')
    .sort((a, b) => b.streak - a.streak);
  const recovered = compared.filter((row) => row.status === '资金回流');
  const columns = dates.slice(0, period).reverse();
  const maximum = Math.max(
    1,
    ...visible.flatMap((row) =>
      row.series.slice(0, period).map((day) => Math.abs(day?.net ?? 0))
    )
  );

  return (
    <div className="mf-history">
      <div className="st-line">
        <h2>{rows.length === 1 ? rows[0].name : `${rows.length} 个板块`} · 资金轮动</h2>
        <button type="button" onClick={close}>
          返回排行
        </button>
      </div>
      <div className="st-controls">
        {[3, 5, 10, 20, 60].map((n) => (
          <button type="button" key={n} aria-pressed={period === n} onClick={() => setPeriod(n)}>
            近{n}日
          </button>
        ))}
        {rows.length > 1 && (
          <select aria-label="资金状态" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">全部状态</option>
            <option>持续流入</option>
            <option>资金回流</option>
          </select>
        )}
      </div>
      {loading && (
        <p role="status">
          正在加载历史记录（{Object.keys(history).length}/{rows.length + 1}）…
        </p>
      )}
      {!loading && missing > 0 && (
        <p role="alert">
          {missing} 个板块记录不足或暂时不可用，缺失数据不计入区间合计。{' '}
          <button
            type="button"
            onClick={() => {
              setHistory({});
              setAttempt(attempt + 1);
            }}
          >
            重试
          </button>
        </p>
      )}
      {dates.length > 0 && (
        <>
          <p>
            截至 {dates[0]}，按已公布交易日统计。连续净流入至少 3 日标为持续流入；近 3 日净流入且近
            10 日净流出标为回流，持续流入优先。
          </p>
          {!loading && !visible.length && <p>没有符合当前状态的板块。</p>}
          {!loading && rows.length > 1 && (
            <p>
              本组持续流入 {persistent.length} 项
              {persistent.length > 0 &&
                `，其中${persistent[0].name}连续 ${persistent[0].streak} 日净流入`}
              ；资金回流 {recovered.length} 项
              {recovered.length > 0 &&
                `，包括${recovered
                  .slice(0, 3)
                  .map((row) => row.name)
                  .join('、')}`}
              。
            </p>
          )}
          {rows.length > 1 && (
            <div className="st-controls">
              <button aria-pressed={!matrix} onClick={() => setMatrix(false)}>
                区间排行
              </button>
              <button aria-pressed={matrix} onClick={() => setMatrix(true)}>
                轮动图
              </button>
            </div>
          )}
          {!matrix && visible.length > 0 && (
            <div className="mf-scroll">
              <table className="mf-ranking" aria-label="历史资金排名">
                <thead>
                  <tr>
                    <th>板块</th>
                    <th>近{period}日净额</th>
                    <th>同期主力净额</th>
                    {period !== 5 && <th>5日净额</th>}
                    {period !== 10 && <th>10日净额</th>}
                    <th>连续净流入</th>
                    <th>状态</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((row) => (
                    <tr key={row.code}>
                      <th scope="row">{row.name}</th>
                      <td>{total(row.net)}</td>
                      <td>{total(row.main)}</td>
                      {period !== 5 && <td>{total(row.five)}</td>}
                      {period !== 10 && <td>{total(row.ten)}</td>}
                      <td>{row.series[0] ? `${row.streak} 日` : '—'}</td>
                      <td>{row.status || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {rows.length === 1 ? (
            <table className="mf-ranking" aria-label="每日资金明细">
              <thead>
                <tr>
                  <th>交易日</th>
                  <th>资金净额</th>
                  <th>主力净额</th>
                </tr>
              </thead>
              <tbody>
                {dates.slice(0, period).map((date, i) => (
                  <tr key={date}>
                    <th>{date}</th>
                    <td>{total(visible[0].series[i]?.net)}</td>
                    <td>{total(visible[0].series[i]?.main)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            matrix &&
            visible.length > 0 && (
              <>
                <p>
                  近 {columns.length} 个交易日 ·
                  红色净流入，绿色净流出，颜色越深净额绝对值越大。悬停查看金额。
                </p>
                <div className="mf-scroll">
                  <table className="mf-ranking mf-rotation" aria-label="资金轮动图">
                    <thead>
                      <tr>
                        <th>板块</th>
                        {columns.map((date) => (
                          <th key={date}>{date.slice(5)}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {visible.map((row) => (
                        <tr key={row.code}>
                          <th scope="row">{row.name}</th>
                          {columns.map((date, i) => {
                            const value = row.series[columns.length - 1 - i]?.net;
                            if (value === undefined) return <td key={date}>—</td>;
                            const color = value > 0 ? 'var(--st-up)' : 'var(--st-down)';
                            const intensity = 12 + 65 * Math.sqrt(Math.abs(value) / maximum);
                            const label = `${row.name} ${date} ${amount(value)}`;
                            return (
                              <td
                                key={date}
                                title={label}
                                aria-label={label}
                                style={{
                                  background: value
                                    ? `color-mix(in srgb, ${color} ${intensity}%, transparent)`
                                    : undefined,
                                }}
                              >
                                {value > 0 ? '＋' : value < 0 ? '−' : '0'}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )
          )}
        </>
      )}
    </div>
  );
}
