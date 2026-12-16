import { useEffect, useState } from 'react';
import { analyze, Bar, marketSymbol, price, securityCodePattern } from '../utils/strategy';
import { getMarket } from '../utils/research';
import { useResearch } from '../utils/useResearch';
import { indicators, streak } from '../utils/stockTools';
import './Strategy.css';
import Fundamentals from './Fundamentals';
import Volume from './Volume';
import TradingGuide from './TradingGuide';
import PriceChart from './PriceChart';
import { Notices, Risk, Summary, Valuations } from './Research';
import Trend from './Trend';
import { trendDirection } from '../utils/formatters';

type ReportData = { bars: Bar[]; name: string; code: string; quote?: string[] };
const stockSections = [
  ['overview', '行情概览'],
  ['signals', '交易信号'],
  ['risk', '收益与风险'],
  ['valuation', '估值对比'],
  ['fundamentals', '基本面'],
  ['volume', '量能与资金'],
  ['notices', '公司公告'],
];

const etfSections = stockSections
  .filter(([id]) => !['valuation', 'fundamentals', 'notices'].includes(id))
  .map(([id, label]) => [id, id === 'volume' ? '量能分析' : label]);

function Navigation({ title, etf }: { title: string; etf: boolean }) {
  const sections = etf ? etfSections : stockSections;
  const [active, setActive] = useState('overview');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(false);
  useEffect(() => {
    const nav = document.getElementById('report-nav')!;
    const targets = sections.map(([id]) => document.getElementById(id)!);
    function update() {
      const threshold = nav.getBoundingClientRect().bottom + 30;
      const passed = targets.filter((el) => el.getBoundingClientRect().top <= threshold);
      setActive(passed[passed.length - 1]?.id ?? 'overview');
    }
    update();
    document.addEventListener('scroll', update, true);
    return () => document.removeEventListener('scroll', update, true);
  }, [sections]);
  return (
    <>
      <nav className="st-line st-nav" id="report-nav" aria-label="研判报告目录">
        <div>
          {sections.map(([id, label]) => (
            <a key={id} href={`#${id}`} aria-current={active === id ? 'location' : undefined}>
              {label}
            </a>
          ))}
        </div>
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
              await downloadReport(article, title);
            } catch {
              setExportError(true);
            } finally {
              setExporting(false);
            }
          }}
        >
          <svg
            aria-hidden="true"
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5" />
          </svg>
          {exporting ? '生成中…' : '下载 PDF'}
        </button>
      </nav>
      {exportError && (
        <p role="alert" className="st-export-error">
          PDF 生成失败，请重试。
        </p>
      )}
    </>
  );
}

function Report({ bars, name, code, quote }: ReportData) {
  const last = bars.length - 1;
  const [date, setDate] = useState('');
  const index = bars.findIndex((b) => b.date === date);
  const i = index >= 20 ? index : last;
  const setDay = (day: number) => setDate(day === last ? '' : bars[day].date);
  const bar = bars[i];
  const change = Number(((bar.close / bars[i - 1].close - 1) * 100).toFixed(2));
  const { left, right, support, resistance, signal, avg } = analyze(bars, i);
  const research = useResearch(code, bars, i);
  const { etf } = research;
  const quotePrice = (value: number) => (etf ? value.toFixed(3) : price(value));
  const { macd, rsi, lower, upper } = indicators(bars, i);
  const run = streak(bars.slice(0, i + 1));
  const snapshot =
    i === last && quote?.[30]?.startsWith(bar.date.replace(/-/g, '')) ? quote : undefined;
  return (
    <>
      <Navigation title={`${code}-${bar.date}-证券综合研判`} etf={etf} />
      <section id="overview" aria-label="日线复盘">
        <div className="st-line st-quote">
          <div>
            <div className="st-controls">
              <h2>{name || code}</h2>
              <span>
                {marketSymbol(code).slice(0, 2).toUpperCase()} {code}
              </span>
              {etf && <span>ETF</span>}
              {research.multiples.current?.BOARD_NAME && (
                <span>{research.multiples.current.BOARD_NAME}</span>
              )}
            </div>
            <div className={`st-${trendDirection(change)}`}>
              <b>¥{quotePrice(bar.close)}</b>{' '}
              <Trend delta={change}>
                {change > 0 ? '+' : ''}
                {change.toFixed(2)}%
              </Trend>
            </div>
          </div>
          <dl className="st-facts">
            <div>
              <dt>最高</dt>
              <dd>{quotePrice(bar.high)}</dd>
            </div>
            <div>
              <dt>最低</dt>
              <dd>{quotePrice(bar.low)}</dd>
            </div>
            <div>
              <dt>成交量（手）</dt>
              <dd>{bar.volume.toLocaleString('zh-CN')}</dd>
            </div>
          </dl>
          <div className="st-date">
            <div className="st-controls">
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
            <small>
              {i !== last && '历史复盘 · '}
              {bar.date} {bar.time ?? ''} {bar.provisional ? '盘中预估' : '收盘'} · 北京时间
            </small>
          </div>
        </div>
        <div className="st-overview">
          <PriceChart
            key={bar.date}
            bars={bars}
            i={i}
            support={support}
            resistance={resistance}
            avg={avg}
          />
          <Summary research={research} signal={signal} provisional={bar.provisional} />
        </div>
        {bar.provisional && (
          <p>盘中按最新价和累计成交量估算，成交量与过去完整交易日比较，最终信号以收盘为准。</p>
        )}
      </section>
      <div id="signals">
        <div className="st-line st-caption">
          <h2>左右侧交易信号</h2>
          <small aria-live="polite">
            {signal === '观望'
              ? '两侧均未满足全部条件，当前观望。'
              : `${signal}：四项均满足，继续跟踪是否失效。`}{' '}
            ✓ 满足 · × 未满足 · … 待确认
          </small>
        </div>
        <div className="st-grid">
          {[left, right].map((checks, k) => (
            <section key={k} className={k ? 'st-right' : 'st-left'}>
              <div className="st-line">
                <h3>{k ? '右侧 · 放量突破' : '左侧 · 缩量企稳'}</h3>
                <b className="st-score">
                  {checks.map((c) => (
                    <i key={c.label} className={c.pass ? 'pass' : ''} />
                  ))}{' '}
                  {checks.filter((c) => c.pass).length} / 4
                </b>
              </div>
              <p>
                {k
                  ? '等趋势转强再跟随，入场较晚，也可能遇到假突破。'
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
      </div>
      <section>
        <h2>多策略交叉验证</h2>
        <div className="st-legend">
          <Trend delta={run}>
            {run ? `连续 ${Math.abs(run)} 日${run > 0 ? '上涨' : '下跌'}` : '当日持平'}
          </Trend>
          <span>
            MACD 柱 <Trend delta={macd}>{macd?.toFixed(3) ?? '—'}</Trend>
          </span>
          <span>RSI14 {rsi?.toFixed(1) ?? '—'}</span>
          <span>
            布林通道 {price(lower)} ～ {price(upper)}
          </span>
        </div>
        <p>
          MACD 柱为 2 × (DIF − DEA)，参数 12 / 26 / 9；RSI 按 14 日涨幅占绝对价格变动之比，布林带为
          20 日均值 ± 2 个标准差。指标共享价格数据，不能当作独立投票。
        </p>
      </section>
      <Risk research={research} close={bar.close} />
      {!etf && (
        <>
          <Valuations research={research} date={bar.date} />
          <Fundamentals
            research={research}
            quote={snapshot}
            historyDate={i === last ? undefined : bar.date}
          />
        </>
      )}
      <Volume code={code} bars={bars} i={i} quote={quote} />
      {!etf && <Notices research={research} code={code} />}
      <footer>
        <p>
          腾讯行情 · 前复权日线，页面可见时每 30
          秒查询一次，行情可能有延迟。前高、前低和均量取所选日期之前 20 个交易日；MA20 为含当日的 20
          日平均收盘价。
        </p>
        <p>
          左右侧仅为入场示例，满足项数不是胜率。复盘使用当前复权口径。
          {!etf && '估值与财报可能追溯调整。'}
        </p>
        <a href="#overview">返回行情概览 ↑</a>
      </footer>
    </>
  );
}

export default function Strategy() {
  const [input, setInput] = useState(() => {
    const code = new URLSearchParams(window.location.search).get('code');
    return code && new RegExp(`^${securityCodePattern}$`).test(code)
      ? code
      : sessionStorage.getItem('astock:code') || '600519';
  });
  const [query, setQuery] = useState({ code: input });
  const [result, setResult] = useState<ReportData>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const symbol = marketSymbol(query.code);
      const { bars, quote } = await getMarket(symbol, controller.signal);
      if (controller.signal.aborted) return;
      if (bars.length < 21)
        setError('没有足够的有效日线（至少 21 日），请核对证券代码或更换标的。');
      else {
        setError('');
        sessionStorage.setItem('astock:code', query.code);
        setResult({ name: quote?.[1] ?? '', bars, code: query.code, quote });
      }
    }
    const refresh = () =>
      load().catch(() => {
        if (!controller.signal.aborted) setError('行情获取失败，请稍后重新查询。');
      });
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 30000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [query]);
  return (
    <article className="strategy">
      <header className="st-line st-heading">
        <h1>
          <svg aria-hidden="true" width="38" height="38" viewBox="0 0 38 38" fill="none">
            <rect width="38" height="38" rx="10" fill="#215ed5" />
            <path d="M9 28v-5m7 5V17m7 11v-8m6 8V13" stroke="#94c7ff" strokeWidth="3" />
            <path d="m7 20 9-9 6 4 9-9" stroke="white" strokeWidth="2.6" strokeLinejoin="round" />
          </svg>
          证券综合研判
        </h1>
        <form
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            const url = new URL(window.location.href);
            url.searchParams.set('code', input);
            window.history.replaceState(null, '', url);
            setResult(undefined);
            setError('');
            setQuery({ code: input });
          }}
        >
          <label htmlFor="stock-code">沪深股票或 ETF 代码</label>
          <input
            id="stock-code"
            name="code"
            pattern={securityCodePattern}
            title="请输入六位沪深股票或 ETF 代码，例如 600519、588060、159915"
            required
            inputMode="numeric"
            enterKeyHint="search"
            autoCorrect="off"
            spellCheck={false}
            maxLength={6}
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button type="submit">查询最新</button>
        </form>
        <TradingGuide />
      </header>
      {error && (
        <p role="alert">
          {error}
          {result && ' 以下为上次成功获取的数据。'}
        </p>
      )}
      {result ? (
        <Report key={result.code} {...result} />
      ) : (
        !error && <p role="status">正在获取行情…</p>
      )}
    </article>
  );
}
