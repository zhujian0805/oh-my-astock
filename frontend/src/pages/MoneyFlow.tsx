import { useEffect, useState } from 'react';
import {
  amount,
  dimensions,
  fetchBoards,
  fetchTrades,
  selectBoards,
  type Dimension,
  type FlowRow,
} from '../utils/marketFlow';
import FlowHistory from './FlowHistory';
import Trend from './Trend';
import './Strategy.css';
import './MoneyFlow.css';

const groups = { industry: 0, concept: 10, region: 8, style: 10, index: 13, market: -1, etf: -1 };
const columns = {
  net: '资金净额',
  share: '净流入率',
  change: '涨跌幅',
  main: '主力净额',
  retail: '散户净额',
};
type Metric = keyof typeof columns;

function metric(value?: number, percent = false) {
  if (value === undefined) return '—';
  return <Trend delta={value}>{percent ? `${(value * 100).toFixed(2)}%` : amount(value)}</Trend>;
}

function signal(row: FlowRow) {
  if (!row.change || !row.net || row.change * row.net > 0) return '';
  return row.net > 0 ? '下跌流入' : '上涨流出';
}

function MarketOverview() {
  const [market, setMarket] = useState<FlowRow | null>();
  useEffect(() => {
    const controller = new AbortController();
    fetchBoards(7, controller.signal).then(
      (rows) => setMarket(rows.find((row) => row.code === 'hs_a') ?? null),
      () => {
        if (!controller.signal.aborted) setMarket(null);
      }
    );
    return () => controller.abort();
  }, []);
  return (
    <div className="mf-market">
      沪深 A 股净额{' '}
      {market ? (
        <>
          <strong>{metric(market.net)}</strong> · 净流入率 {metric(market.share, true)}
        </>
      ) : market === null ? (
        '暂不可用'
      ) : (
        '加载中…'
      )}
    </div>
  );
}

function Heatmap({ ranked, open }: { ranked: FlowRow[]; open?: (row: FlowRow) => void }) {
  const maxShare = Math.max(0.0001, ...ranked.map((row) => Math.abs(row.share ?? 0)));
  const maxNet = Math.abs(ranked[0].net) || 1;
  return (
    <>
      <p>
        按净额绝对值取前 {ranked.length}{' '}
        项。面积随金额增大，颜色深浅表示净流入率强弱。红色为流入，绿色为流出。
      </p>
      <div className="mf-heat">
        {ranked.map((row) => {
          const color = row.net > 0 ? 'var(--st-up)' : 'var(--st-down)';
          const weight = (100 * Math.abs(row.net)) / maxNet;
          const intensity = 10 + (30 * Math.abs(row.share ?? 0)) / maxShare;
          const style = {
            flexGrow: weight,
            maxWidth: `min(100%, ${150 + 3 * weight}px)`,
            flexBasis: `${120 + 2 * weight}px`,
            background: row.net
              ? `color-mix(in srgb, ${color} ${intensity}%, var(--st-surface))`
              : 'var(--st-muted-surface)',
          };
          const label = (
            <>
              <b>{row.name}</b>
              <span>{amount(row.net)}</span>
              <small>{row.share === undefined ? '—' : `${(row.share * 100).toFixed(2)}%`}</small>
            </>
          );
          return open ? (
            <button key={row.code} style={style} onClick={() => open(row)}>
              {label}
            </button>
          ) : (
            <div key={row.code} style={style}>
              {label}
            </div>
          );
        })}
      </div>
    </>
  );
}

function Ranking({
  dimension,
  group,
  refresh,
}: {
  dimension: Dimension;
  group: number;
  refresh: () => void;
}) {
  const label = dimensions[dimension];
  const [rows, setRows] = useState<FlowRow[] | null>();
  const [direction, setDirection] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: Metric; ascending: boolean }>({
    key: 'net',
    ascending: false,
  });
  const [heat, setHeat] = useState(false);
  const [page, setPage] = useState(0);
  const [comparison, setComparison] = useState<FlowRow[]>();

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => {
      controller.abort();
      setRows(null);
    }, 30000);
    const request =
      dimension === 'market' || dimension === 'etf'
        ? fetchTrades(controller.signal).then((data) => data[dimension])
        : fetchBoards(group, controller.signal).then((data) => selectBoards(data, dimension));
    request
      .then(
        (data) => {
          if (!controller.signal.aborted) setRows(data.sort((a, b) => b.net - a.net));
        },
        () => {
          if (!controller.signal.aborted) setRows(null);
        }
      )
      .finally(() => window.clearTimeout(timeout));
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [dimension, group]);

  if (rows === undefined) return <p role="status">正在加载{label}资金流向…</p>;
  if (rows === null)
    return (
      <div>
        <p role="alert">暂时无法获取{label}资金流向，请重试。</p>
        <button onClick={refresh}>重试</button>
      </div>
    );
  if (!rows.length) return <p>暂无{label}资金数据，请稍后刷新。</p>;
  if (comparison)
    return <FlowHistory group={group} rows={comparison} close={() => setComparison(undefined)} />;

  const inflows = rows.filter((row) => row.net > 0);
  const outflows = rows.filter((row) => row.net < 0).reverse();
  const visible = rows.filter(
    (row) =>
      row.name.toLowerCase().includes(query.trim().toLowerCase()) &&
      (!direction ||
        (direction === 'in' && row.net > 0) ||
        (direction === 'out' && row.net < 0) ||
        (direction === 'divergence' && signal(row)))
  );
  visible.sort((a, b) => {
    const left = a[sort.key],
      right = b[sort.key];
    if (left === undefined || right === undefined)
      return Number(left === undefined) - Number(right === undefined);
    return (sort.ascending ? 1 : -1) * (left - right);
  });
  const scale = Math.max(inflows[0]?.net ?? 0, Math.abs(outflows[0]?.net ?? 0)) || 1;
  const pageSize = 50;
  const current = visible.slice(page * pageSize, (page + 1) * pageSize);
  const metrics: Metric[] = ['net', 'share', 'change'];
  if (group === -1) metrics.push('main', 'retail');
  const open = group === -1 ? undefined : (row: FlowRow) => setComparison([row]);
  const compare = heat
    ? [...visible].sort((a, b) => Math.abs(b.net) - Math.abs(a.net)).slice(0, 20)
    : current;
  const divergences = rows
    .filter(signal)
    .sort((a, b) => Math.abs(b.net) - Math.abs(a.net))
    .slice(0, 3);

  return (
    <>
      <div className="st-line mf-summary">
        <div>
          <h2>{label}资金流向</h2>
          <p>
            共 {rows.length} 个{label}：{inflows.length} 个净流入，{outflows.length} 个净流出
          </p>
        </div>
        <div className="mf-leaders">
          {inflows.length > 0 && (
            <div>
              <small>净流入最多</small>
              <strong>{inflows[0].name}</strong>
              {amount(inflows[0].net)}
            </div>
          )}
          {outflows.length > 0 && (
            <div>
              <small>净流出最多</small>
              <strong>{outflows[0].name}</strong>
              {amount(outflows[0].net)}
            </div>
          )}
        </div>
      </div>
      <div className="mf-breadth" aria-hidden="true">
        <span style={{ width: `${(100 * inflows.length) / rows.length}%` }} />
        <span style={{ width: `${(100 * outflows.length) / rows.length}%` }} />
      </div>
      {dimension === 'market' ? (
        <p>
          沪深京样本合计（{rows.reduce((sum, row) => sum + (row.count ?? 0), 0)} 只）： 净额{' '}
          {metric(rows.reduce((sum, row) => sum + row.net, 0))} · 主力{' '}
          {metric(rows.reduce((sum, row) => sum + (row.main ?? 0), 0))} · 散户{' '}
          {metric(rows.reduce((sum, row) => sum + (row.retail ?? 0), 0))}
        </p>
      ) : (
        divergences.length > 0 && (
          <p>
            涨跌背离金额居前：{divergences.map((row) => `${row.name}（${signal(row)}）`).join('、')}
          </p>
        )
      )}
      <div className="st-line">
        <div className="st-controls">
          <button aria-pressed={!heat} onClick={() => setHeat(false)}>
            排行
          </button>
          <button aria-pressed={heat} onClick={() => setHeat(true)}>
            热力图
          </button>
          {open && (
            <button disabled={!compare.length} onClick={() => setComparison(compare)}>
              {heat ? '图中' : visible.length > pageSize ? '本页' : ''}资金轮动（{compare.length}）
            </button>
          )}
        </div>
        <div className="st-controls">
          <input
            type="search"
            aria-label={`搜索${label}`}
            placeholder={`搜索${label}`}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
          />
          <select
            aria-label="资金方向"
            value={direction}
            onChange={(e) => {
              setDirection(e.target.value);
              setPage(0);
              setSort({ key: 'net', ascending: e.target.value === 'out' });
            }}
          >
            <option value="">全部{label}</option>
            <option value="in">净流入</option>
            <option value="out">净流出</option>
            <option value="divergence">涨跌背离</option>
          </select>
        </div>
      </div>
      <p>
        {open && '点击名称查看近 60 个交易日的资金明细。'}
        {dimension === 'concept' && '概念间存在成分股重叠，净额不能相加。'}
        {dimension === 'style' && '按新浪市值及成长、价值、均衡风格分类，分组有重叠。'}
        {dimension === 'index' && '涨跌幅为指数成分股平均涨跌幅。'}
        {dimension === 'market' &&
          '按有成交及完整资金数据的 A 股汇总，涨跌幅为等权平均，括号内为样本数。'}
        {dimension === 'etf' && '仅含新浪可识别的沪市 ETF 场内交易净额，不代表基金申购赎回。'}
      </p>
      {!visible.length ? (
        <p>没有符合条件的{label}。</p>
      ) : heat ? (
        <Heatmap ranked={compare} open={open} />
      ) : (
        <>
          {visible.length > pageSize && (
            <div className="st-controls mf-pager">
              <button disabled={!page} onClick={() => setPage(page - 1)}>
                上一页
              </button>
              {page + 1} / {Math.ceil(visible.length / pageSize)} 页 · {visible.length} 项
              <button
                disabled={(page + 1) * pageSize >= visible.length}
                onClick={() => setPage(page + 1)}
              >
                下一页
              </button>
            </div>
          )}
          <div className="mf-scroll">
            <table className="mf-ranking" aria-label={`${label}资金排名`}>
              <thead>
                <tr>
                  <th scope="col">{label}</th>
                  {metrics.map((key) => (
                    <th
                      key={key}
                      scope="col"
                      aria-sort={
                        key !== sort.key ? undefined : sort.ascending ? 'ascending' : 'descending'
                      }
                    >
                      <button
                        onClick={() => {
                          setSort({ key, ascending: sort.key === key && !sort.ascending });
                          setPage(0);
                        }}
                      >
                        {columns[key]}
                        {sort.key === key ? (sort.ascending ? ' ↑' : ' ↓') : ''}
                      </button>
                    </th>
                  ))}
                  <th scope="col">背离</th>
                </tr>
              </thead>
              <tbody>
                {current.map((row) => (
                  <tr key={row.code}>
                    <th scope="row">
                      {open ? <button onClick={() => open(row)}>{row.name}</button> : row.name}
                      {row.count && `（${row.count}）`}
                    </th>
                    <td>
                      <div className="mf-net">
                        <span className="mf-track" aria-hidden="true">
                          <span
                            className={row.net < 0 ? 'mf-out' : 'mf-in'}
                            style={{ width: `${(50 * Math.abs(row.net)) / scale}%` }}
                          />
                        </span>
                        {metric(row.net)}
                      </div>
                    </td>
                    <td>{metric(row.share, true)}</td>
                    <td>{metric(row.change, true)}</td>
                    {group === -1 && (
                      <>
                        <td>{metric(row.main)}</td>
                        <td>{metric(row.retail)}</td>
                      </>
                    )}
                    <td>{signal(row)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

export default function MoneyFlow() {
  const [dimension, setDimension] = useState<Dimension>('industry');
  const [industry, setIndustry] = useState(0);
  const [request, setRequest] = useState(0);
  const group = dimension === 'industry' ? industry : groups[dimension];
  const refresh = () => setRequest((previous) => previous + 1);
  return (
    <article className="strategy money-flow">
      <header className="st-line">
        <h1>资金流向</h1>
        <MarketOverview key={request} />
        <button onClick={refresh}>刷新数据</button>
      </header>
      <section aria-label="板块分析">
        <div className="st-line mf-tabs">
          <div className="st-controls" role="group" aria-label="分析维度">
            {(Object.keys(dimensions) as Dimension[]).map((key) => (
              <button key={key} aria-pressed={dimension === key} onClick={() => setDimension(key)}>
                {dimensions[key]}
              </button>
            ))}
          </div>
          {dimension === 'industry' && (
            <select
              aria-label="行业分类"
              value={industry}
              onChange={(e) => setIndustry(Number(e.target.value))}
            >
              <option value={0}>新浪行业</option>
              <option value={11}>申万一级</option>
              <option value={9}>申万二级</option>
            </select>
          )}
        </div>
        <Ranking
          key={`${request}-${dimension}-${group}`}
          dimension={dimension}
          group={group}
          refresh={refresh}
        />
      </section>
      <p>
        来源：新浪财经。排行为最新快照，盘中可能延迟。资金净额为主动买入额减主动卖出额，净流入率为净额占成交额的比例。沪深
        A 股净额单独取自市场数据，不含北交所。
      </p>
    </article>
  );
}
