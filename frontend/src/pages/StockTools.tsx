import { useEffect, useState } from 'react';
import { formatPercent } from '../utils/formatters';
import { getMarket } from '../utils/research';
import { type Bar, isETF, marketSymbol, price, securityCodePattern } from '../utils/strategy';
import { rankValue, reviewClose, similarity, streak, valueScreen } from '../utils/stockTools';
import Trend from './Trend';
import potential from '../../../stock-skills/skills/a-share-value-screen/potential-stocks/index.html?url';
import growth from '../../../stock-skills/skills/a-share-value-screen/value-growth/index.html?url';

type Props = { onNavigate: (page: string) => void };
function inspect(code: string, navigate: Props['onNavigate']) {
  sessionStorage.setItem('astock:code', code);
  navigate('strategy');
}

export function ValueScreen({ onNavigate }: Props) {
  const [filters, setFilters] = useState({ date: '', cap: 300, pe: 25, roe: 10 });
  const [rows, setRows] = useState<ReturnType<typeof rankValue>>();
  const [failed, setFailed] = useState(false);
  const [report, setReport] = useState('');
  useEffect(() => {
    const ctrl = new AbortController();
    setFailed(false);
    setRows(undefined);
    async function load() {
      if (!filters.date) {
        const { bars } = await getMarket('sh000300', ctrl.signal);
        const closed = bars.filter((b) => !b.provisional);
        const date = closed[closed.length - 1].date;
        if (!ctrl.signal.aborted) setFilters({ ...filters, date });
        return;
      }
      const data = await valueScreen(filters.date, filters.cap, filters.pe, ctrl.signal);
      if (!ctrl.signal.aborted) setRows(rankValue(data, filters.roe));
    }
    load().catch(() => {
      if (!ctrl.signal.aborted) setFailed(true);
    });
    return () => ctrl.abort();
  }, [filters]);
  return (
    <article className="strategy">
      <div className="st-line">
        <h1>价值选股</h1>
        <div className="st-controls">
          {[
            ['', '条件筛选'],
            [growth, '价值成长报告'],
            [potential, '相似股报告'],
          ].map(([url, label]) => (
            <button key={label} aria-pressed={report === url} onClick={() => setReport(url)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {report ? (
        <>
          <p>历史研究快照，数据日期见报告。</p>
          <iframe
            title="历史研究报告"
            src={report}
            sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"
            className="w-full h-[70dvh] bg-white rounded-xl"
          />
        </>
      ) : (
        <section>
          <form
            className="st-filter"
            key={filters.date}
            onSubmit={(e) => {
              e.preventDefault();
              const d = new FormData(e.currentTarget);
              setFilters({
                date: String(d.get('date')),
                cap: Number(d.get('cap')),
                pe: Number(d.get('pe')),
                roe: Number(d.get('roe')),
              });
            }}
          >
            <label htmlFor="screenDate">
              交易日
              <input id="screenDate" type="date" name="date" required defaultValue={filters.date} />
            </label>
            <label htmlFor="cap">
              市值大于（亿）
              <input
                id="cap"
                name="cap"
                required
                type="number"
                min="0"
                defaultValue={filters.cap}
              />
            </label>
            <label htmlFor="pe">
              PE 低于
              <input
                id="pe"
                name="pe"
                required
                type="number"
                min="0.1"
                step="any"
                defaultValue={filters.pe}
              />
            </label>
            <label htmlFor="roe">
              隐含 ROE 高于 (%)
              <input
                id="roe"
                name="roe"
                required
                type="number"
                min="0"
                step="any"
                defaultValue={filters.roe}
              />
            </label>
            <button type="submit">筛选</button>
          </form>
          <p>
            沪深 A 股 · 东方财富。剔除 ST、退市标记和非正 PE / PB。沿用价值策略权重：隐含 ROE（PB ÷
            滚动 PE）越高占 40%，PE、PB 越低各占 30%。隐含 ROE 与财报 ROE 口径不同。
          </p>
          {failed ? (
            <p role="alert">行情不完整，请重新筛选。</p>
          ) : !rows ? (
            <p role="status">正在筛选…</p>
          ) : !rows.length ? (
            <p>该日没有符合条件的数据，休市日或未发布时请试前一交易日。</p>
          ) : (
            <>
              <h2>
                {filters.date} · {rows.length} 只入选
              </h2>
              <p>点击股票进入证券综合研判。排名仅反映所选样本内的相对位置。</p>
              <div className="st-table-wrap">
                <table className="st-matrix">
                  <thead>
                    <tr>
                      {[
                        '名称 / 代码',
                        '行业',
                        '收盘',
                        '市值（亿）',
                        'PE',
                        'PB',
                        '隐含 ROE',
                        '得分',
                      ].map((c) => (
                        <th scope="col" key={c}>
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.SECURITY_CODE}>
                        <th scope="row">
                          <button onClick={() => inspect(r.SECURITY_CODE, onNavigate)}>
                            {r.SECURITY_NAME_ABBR} {r.SECURITY_CODE}
                          </button>
                        </th>
                        <td>{r.BOARD_NAME}</td>
                        <td>{price(r.CLOSE_PRICE)}</td>
                        <td>{(r.TOTAL_MARKET_CAP / 1e8).toFixed(0)}</td>
                        <td>{r.PE_TTM.toFixed(2)}</td>
                        <td>{r.PB_MRQ.toFixed(2)}</td>
                        <td>{r.roe.toFixed(2)}%</td>
                        <td>{(r.score * 100).toFixed(1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      )}
    </article>
  );
}

type Watch = {
  code: string;
  name?: string;
  bars: Bar[];
  yield?: number;
  source?: string;
  asOf?: string;
};
const marketSources: Record<string, string> = {
  tencent: '腾讯行情',
  eastmoney: '东方财富',
  sina: '新浪财经',
  snapshot: '快照',
};
const watchListPattern = `${securityCodePattern}(?:[,， ]+${securityCodePattern}){0,9}`;

async function dividend(code: string, bar: Bar, signal: AbortSignal) {
  const params = new URLSearchParams({
    reportName: 'RPT_SHAREBONUS_DET',
    columns: 'SECURITY_CODE,PRETAX_BONUS_RMB,EX_DIVIDEND_DATE',
    filter: `(SECURITY_CODE="${code}")(EX_DIVIDEND_DATE<='${bar.date}')`,
    sortColumns: 'EX_DIVIDEND_DATE',
    sortTypes: '-1',
    pageSize: '30',
  });
  const res = await fetch(`https://datacenter-web.eastmoney.com/api/data/v1/get?${params}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    referrerPolicy: 'no-referrer',
  });
  const data = (await res.json()).result?.data;
  if (!Array.isArray(data) || !data.length) return;
  const since = Date.parse(bar.date) - 365 * 86400000;
  let cash = 0;
  for (const item of data) {
    if (item.SECURITY_CODE === code && Date.parse(item.EX_DIVIDEND_DATE.slice(0, 10)) > since)
      cash += Number(item.PRETAX_BONUS_RMB ?? 0) / 10;
  }
  return (100 * cash) / bar.close;
}

export function Watchlist({ onNavigate }: Props) {
  const [codes, setCodes] = useState(
    () => localStorage.getItem('astock:watch') || '600519,000858,000651'
  );
  const [{ rows, sessions }, setMarket] = useState<{ rows: Watch[]; sessions: string[] }>({
    rows: [],
    sessions: [],
  });
  const [minYield, setMinYield] = useState('');
  const [windowDays, setDays] = useState(30);
  useEffect(() => {
    const ctrl = new AbortController();
    const yields = new Map<string, number>();
    const refresh = async () => {
      const tradingDays = getMarket('sh000300', ctrl.signal)
        .then(({ bars }) =>
          bars
            .filter((bar) => !bar.provisional)
            .slice(-2)
            .map((bar) => bar.date)
        )
        .catch(() => []);
      const results = await Promise.all(
        codes.split(',').map(async (code): Promise<Watch> => {
          try {
            const etf = isETF(code);
            const { bars, quote, source, asOf } = await getMarket(marketSymbol(code), ctrl.signal);
            const last = bars[bars.length - 1];
            if (bars.length < 2) throw new Error();
            const key = code + last.date;
            if (!etf && !yields.has(key)) {
              const rate = await dividend(code, last, ctrl.signal).catch(() => undefined);
              if (rate != null) yields.set(key, rate * last.close);
            }
            return {
              code,
              name: quote?.[1],
              bars,
              source,
              asOf,
              yield: yields.has(key) ? yields.get(key)! / last.close : undefined,
            };
          } catch {
            return { code, bars: [] };
          }
        })
      );
      const sessions = await tradingDays;
      if (!ctrl.signal.aborted) setMarket({ rows: results, sessions });
    };
    setMarket({ rows: [], sessions: [] });
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 30000);
    return () => {
      ctrl.abort();
      clearInterval(timer);
    };
  }, [codes]);
  const visible = rows
    .filter((r) => !minYield || (r.yield != null && r.yield >= Number(minYield)))
    .map((r) => ({ row: r, review: reviewClose(r.bars, sessions, r.source, r.asOf) }))
    .sort((a, b) => Number(Boolean(b.review.reasons)) - Number(Boolean(a.review.reasons)));
  return (
    <article className="strategy">
      <h1>自选对比</h1>
      <section>
        <form
          className="st-filter"
          onSubmit={(e) => {
            e.preventDefault();
            const codes = [
              ...new Set(String(new FormData(e.currentTarget).get('codes')).split(/[,， ]+/)),
            ].join(',');
            localStorage.setItem('astock:watch', codes);
            setCodes(codes);
          }}
        >
          <label htmlFor="codes">
            沪深股票或 ETF 代码，逗号分隔，最多 10 只
            <input
              id="codes"
              name="codes"
              className="w-full"
              defaultValue={codes}
              required
              pattern={watchListPattern}
              title="请输入完整的六位股票或 ETF 代码，例如 600403,588060,159915，最多 10 只。"
            />
          </label>
          <button type="submit">保存并对比</button>
          <label htmlFor="days">
            相似窗口
            <select id="days" value={windowDays} onChange={(e) => setDays(Number(e.target.value))}>
              {[10, 20, 30, 60].map((n) => (
                <option key={n} value={n}>
                  {n} 日
                </option>
              ))}
            </select>
          </label>
          <label htmlFor="min-yield">
            最低股息率 (%)
            <input
              id="min-yield"
              type="number"
              min="0"
              step="any"
              value={minYield}
              onChange={(e) => setMinYield(e.target.value)}
            />
          </label>
        </form>
        <p>
          名单首只（{codes.split(',')[0]}）为相似度基准。在每只股票或 ETF 近 250
          根日线中，寻找与基准最近 {windowDays} 日涨跌幅相关性最高的窗口。连续涨跌含盘中估算，行情每
          30 秒刷新。
        </p>
        {rows.length > 0 && (
          <p role="status">
            {sessions.length === 2
              ? `收盘复盘 · ${sessions[0]} → ${sessions[1]}（沪深 300 交易日）。信号变化优先，盘中估算不参与。`
              : '无法核实沪深 300 最近两个收盘交易日，暂不判断信号变化。'}
          </p>
        )}
        {!rows.length ? (
          <p role="status">正在查询行情与分红…</p>
        ) : !visible.length ? (
          <p>暂无符合股息率要求的标的。</p>
        ) : (
          <div className="st-table-wrap">
            <table className="st-matrix">
              <thead>
                <tr>
                  {[
                    '名称 / 代码',
                    '收盘信号',
                    '行情日期 / 来源',
                    '价格',
                    '日涨跌',
                    '连涨跌',
                    '股息率',
                    '最高相关性',
                    '窗口末日',
                  ].map((c) => (
                    <th scope="col" key={c}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map(({ row: r, review }) => {
                  const etf = isETF(r.code);
                  const b = r.bars;
                  const last = b[b.length - 1];
                  const previous = b[b.length - 2];
                  const run = b.length > 1 ? streak(b) : undefined;
                  const change =
                    last && previous?.close ? (last.close / previous.close - 1) * 100 : undefined;
                  const base = rows[0] === r,
                    match = base ? undefined : similarity(rows[0].bars, b, windowDays);
                  return (
                    <tr key={r.code}>
                      <th scope="row">
                        <a
                          href={`?view=strategy&code=${encodeURIComponent(r.code)}`}
                          onClick={(event) => {
                            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
                              return;
                            event.preventDefault();
                            inspect(r.code, onNavigate);
                          }}
                        >
                          {r.name} {r.code}
                        </a>
                      </th>
                      {!last ? (
                        <td colSpan={8}>暂无有效行情</td>
                      ) : (
                        <>
                          <td className="st-watch-signal">
                            {review.reasons ? <strong>{review.label}</strong> : review.label}
                            {review.reasons?.map((reason) => (
                              <small key={reason}>{reason}</small>
                            ))}
                          </td>
                          <td>
                            {last.date}
                            {last.provisional ? ' 盘中预估' : ''}
                            <br />
                            <small>
                              {marketSources[r.source ?? ''] ?? '未知来源'}
                              {r.asOf && r.asOf !== last.date && ` · 截至 ${r.asOf}`}
                            </small>
                          </td>
                          <td>{etf ? last.close.toFixed(3) : price(last.close)}</td>
                          <td>
                            <Trend delta={change}>
                              {change == null ? '—' : formatPercent(change)}
                            </Trend>
                          </td>
                          <td>
                            <Trend delta={run}>
                              {run == null
                                ? '—'
                                : run
                                  ? `${run > 0 ? '涨' : '跌'} ${Math.abs(run)} 日`
                                  : '持平'}
                            </Trend>
                          </td>
                          <td>{r.yield == null ? '—' : `${r.yield.toFixed(2)}%`}</td>
                          <td>{base ? '基准' : (match?.score.toFixed(3) ?? '—')}</td>
                          <td>{match?.end ?? '—'}</td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <small>
          股票股息率按过去 365 天除息的税前现金分红合计除以最新价，未调整送转。ETF
          不计算股息率，设定最低股息率后不参与筛选。 分红来源：东方财富。自选名单保存在此浏览器。
        </small>
      </section>
    </article>
  );
}
