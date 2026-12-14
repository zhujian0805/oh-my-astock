import { useEffect, useState } from 'react';
import { analyze, Bar, ma, parseBars, price } from '../utils/strategy';
import './Strategy.css';
import Fundamentals from './Fundamentals';
import Volume from './Volume';
import Trend from './Trend';
import TradingGuide from './TradingGuide';

type ReportData = { bars: Bar[]; name: string; code: string; quote?: string[] };

function Report({ bars, name, code, quote }: ReportData) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(false);
  const last = bars.length - 1;
  const [date, setDate] = useState('');
  const index = bars.findIndex((b) => b.date === date);
  const i = index >= 20 ? index : last;
  const setDay = (day: number) => setDate(day === last ? '' : bars[day].date);
  const bar = bars[i];
  const change = Number(((bar.close / bars[i - 1].close - 1) * 100).toFixed(2));
  const { left, right, support, resistance, signal, avg } = analyze(bars, i);
  const start = Math.max(19, i - 59);
  const series = bars.slice(start, i + 1);
  const closes = series.map((b) => b.close);
  const averages = series.map((_, j) => ma(bars, start + j));
  const min = Math.min(support, ...closes, ...averages);
  const max = Math.max(resistance, ...closes, ...averages);
  const y = (v: number) => 179 - (158 * (v - min)) / (max - min || 1);
  const points = (values: number[]) =>
    values.map((v, j) => `${(j * 1000) / (values.length - 1)},${y(v)}`).join(' ');
  return (
    <>
      <section aria-label="日线复盘">
        <div className="st-line">
          <h2>
            {name} ·{' '}
            <Trend delta={change}>
              ¥{price(bar.close)} ({change > 0 ? '+' : ''}
              {change.toFixed(2)}%)
            </Trend>{' '}
            <strong>
              {bar.provisional ? '盘中预估 · ' : ''}
              {signal}
            </strong>
          </h2>
          <div className="st-controls">
            <button
              type="button"
              disabled={exporting}
              onClick={async (event) => {
                const article = event.currentTarget.closest('article');
                if (!article) return;
                setExporting(true);
                setExportError(false);
                try {
                  const { downloadReport } = await import('../utils/strategy-pdf');
                  await downloadReport(article, `${code}-${bar.date}-股票分析报告`);
                } catch {
                  setExportError(true);
                } finally {
                  setExporting(false);
                }
              }}
            >
              {exporting ? '正在生成 PDF…' : '下载完整 PDF'}
            </button>
            <button onClick={() => document.getElementById('volume')?.scrollIntoView()}>
              量能与资金 ↓
            </button>
            <button onClick={() => document.getElementById('fundamentals')?.scrollIntoView()}>
              基本面 ↓
            </button>
            <button disabled={i === 20} onClick={() => setDay(i - 1)} aria-label="上一交易日">
              ‹
            </button>
            <select
              aria-label="复盘交易日"
              value={i}
              onChange={(e) => setDay(Number(e.target.value))}
            >
              {bars
                .slice(20)
                .map((b, j) => (
                  <option key={b.date} value={j + 20}>
                    {b.date}
                  </option>
                ))
                .reverse()}
            </select>
            <button disabled={i === last} onClick={() => setDay(i + 1)} aria-label="下一交易日">
              ›
            </button>
            <button disabled={i === last} onClick={() => setDay(last)}>
              最新
            </button>
          </div>
        </div>
        {exportError && (
          <p role="alert" className="st-export-error">
            PDF 生成失败，请重试。
          </p>
        )}
        <p>
          行情截至 {bar.date} {bar.time ?? (bar.provisional ? '盘中' : '收盘')}（北京时间） · 成交量{' '}
          {bar.volume.toLocaleString('zh-CN')} 手
        </p>
        {bar.provisional && (
          <p>
            当日按最新价和累计成交量计算。成交量与过去完整交易日比较，…
            表示待确认，最终信号以收盘为准。
          </p>
        )}
        <div className="st-legend">
          <b>━ {bar.provisional ? '收盘价 / 最新价' : '收盘价'}</b>
          <span>━ MA20 {price(avg)}</span>
          <span className="st-left">┄ 前低 {price(support)}</span>
          <span className="st-right">┄ 前高 {price(resistance)}</span>
        </div>
        <svg
          viewBox="0 0 1000 200"
          preserveAspectRatio="none"
          role="img"
          aria-label={`截至 ${bars[i].date} 的 ${series.length} 日价格与均线`}
        >
          {[support, resistance].map((v, k) => (
            <line
              key={k}
              x2="1000"
              y1={y(v)}
              y2={y(v)}
              stroke={k ? '#ae5013' : '#08796b'}
              strokeDasharray="6 5"
            />
          ))}
          <polyline points={points(averages)} stroke="#798998" />
          <polyline points={points(closes)} stroke="#2455a5" />
        </svg>
        <div className="st-line">
          <small>{series[0].date}</small>
          <small>{series.length} 个交易日</small>
          <small>{bars[i].date}</small>
        </div>
      </section>
      <p aria-live="polite">
        {signal === '观望'
          ? '两侧都未确认全部条件，先观望。'
          : `${signal}：四项均满足，继续跟踪是否失效。`}{' '}
        逐项对照下方数值，✓ 表示满足，× 表示未满足。
      </p>
      <div className="st-grid">
        {[left, right].map((checks, k) => (
          <section key={k} className={k ? 'st-right' : 'st-left'}>
            <div className="st-line">
              <h2>{k ? '右侧 · 放量突破' : '左侧 · 缩量企稳'}</h2>
              <b>{checks.filter((c) => c.pass).length} / 4</b>
            </div>
            <p>
              {k
                ? '等趋势转强再跟随，代价是入场较晚，也可能遇到假突破。'
                : '在趋势反转前找止跌迹象。价格较低，但仍可能继续下跌。'}
            </p>
            {checks.map((c) => (
              <div className="st-row" key={c.label}>
                <b aria-label={c.pass === null ? '待确认' : c.pass ? '满足' : '未满足'}>
                  {c.pass === null ? '…' : c.pass ? '✓' : '×'}
                </b>
                <span>{c.label}</span>
                <b>{c.value}</b>
              </div>
            ))}
            <p>
              失效参考：后续收盘
              {k ? `跌回突破位 ${price(resistance)} 或以下` : `跌破支撑 ${price(support)}`}
              ，重新评估。
            </p>
          </section>
        ))}
      </div>
      <Volume key={`volume-${code}`} code={code} bars={bars} i={i} quote={quote} />
      <Fundamentals
        key={code}
        code={code}
        quote={quote}
        historyDate={i === last ? undefined : bar.date}
      />
      <p>
        腾讯行情 · 前复权日线，页面可见时每 30
        秒查询一次，行情可能有延迟。前高、前低和均量取所选日期之前 20 个交易日；MA20 为含当日的 20
        日平均收盘价。
      </p>
      <p>
        这是两种入场示例，满足项数不是胜率。复盘使用当前复权口径；实盘前还需核对公告、基本面和可承受损失。
      </p>
    </>
  );
}

export default function Strategy() {
  const [input, setInput] = useState('600519');
  const [query, setQuery] = useState({ code: input });
  const [result, setResult] = useState<ReportData>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    async function load() {
      const symbol = (query.code.startsWith('6') ? 'sh' : 'sz') + query.code;
      const res = await fetch(
        `https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=${symbol},day,,,120,qfq`,
        {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
          referrerPolicy: 'no-referrer',
          cache: 'no-store',
        }
      );
      if (!res.ok) throw new Error();
      const data = (await res.json()).data?.[symbol];
      const bars = parseBars(data?.qfqday ?? data?.day, new Date(), data?.qt?.[symbol]);
      if (!active) return;
      if (bars.length < 21)
        setError('没有足够的有效日线（至少 21 日），请核对股票代码或更换标的。');
      else {
        setError('');
        setResult({
          name: `${data.qt?.[symbol]?.[1] ?? ''} ${query.code}`,
          bars,
          code: query.code,
          quote: data.qt?.[symbol],
        });
      }
    }
    const refresh = () =>
      load().catch(() => {
        if (active) setError('行情获取失败，请稍后重新查询。');
      });
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 30000);
    return () => {
      active = false;
      clearInterval(timer);
      controller.abort();
    };
  }, [query]);
  return (
    <article className="strategy">
      <div className="st-line st-heading">
        <div className="st-controls">
          <h1>左右侧交易研判</h1>
          <TradingGuide />
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setResult(undefined);
            setError('');
            setQuery({ code: input });
          }}
        >
          <input
            aria-label="沪深 A 股代码"
            pattern="[036][0-9]{5}"
            title="请输入以 0、3 或 6 开头的六位沪深 A 股代码"
            required
            inputMode="numeric"
            maxLength={6}
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button>查询最新</button>
        </form>
      </div>
      <div className="st-intro">
        <p>
          左侧和右侧都可以买，也都可以卖。区别在于转势信号出现前就行动，还是等信号确认后再行动。下方策略以买入为例。
        </p>
        <div className="st-grid">
          <div>
            <b className="st-left">左侧交易 · 预判反转</b>
            <p>
              股价跌到前低附近，成交量萎缩、跌势放缓，就在反转确认前尝试买入。买价可能更低，但股价也可能继续下跌。
            </p>
          </div>
          <div>
            <b className="st-right">右侧交易 · 等待确认</b>
            <p>等股价走强，例如放量突破前高后再买入。通常会错过最低价，也可能遇到假突破。</p>
          </div>
        </div>
      </div>
      {error && (
        <p role="alert">
          {error}
          {result && ' 以下为上次成功获取的数据。'}
        </p>
      )}
      {result ? <Report {...result} /> : !error && <p role="status">正在获取行情…</p>}
    </article>
  );
}
