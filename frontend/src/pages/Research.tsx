import { useState } from 'react';
import { amount } from '../utils/fundamentals';
import { price } from '../utils/strategy';
import type { Research } from '../utils/useResearch';
import Trend from './Trend';

const signed = (value?: number, unit = '%') =>
  value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(2)}${unit}`;

export function Summary({
  research,
  signal,
  provisional,
}: {
  research: Research;
  signal: string;
  provisional?: boolean;
}) {
  const {
    financials: { current },
    performance,
    multiples,
    notices,
  } = research;
  const { excess, drawdown } = performance[1];
  const ratio =
    multiples.rows[current?.ORG_TYPE === '银行' || !((multiples.rows[0].value ?? 0) > 0) ? 1 : 0];
  const flagged = notices.data?.filter((n) => n.flagged).length;
  return (
    <aside className="st-summary">
      <div className="st-line">
        <h2>研判摘要</h2>
        <a href="#signals">
          技术信号 · {provisional && '预估'}
          {signal}
        </a>
      </div>
      <dl>
        <div>
          <dt>相对强弱</dt>
          <dd>
            {excess == null ? (
              '沪深 300 同期数据待补'
            ) : (
              <>
                近 20 日{' '}
                <Trend delta={excess}>
                  {excess === 0
                    ? '与沪深 300 持平'
                    : `${excess > 0 ? '跑赢' : '跑输'}沪深 300 ${Math.abs(excess).toFixed(2)} 个百分点`}
                </Trend>
              </>
            )}
          </dd>
        </div>
        <div>
          <dt>下行风险</dt>
          <dd>
            近 20 日最大回撤 <Trend delta={drawdown}>{signed(drawdown)}</Trend>
          </dd>
        </div>
        {research.etf ? (
          <>
            <div>
              <dt>近 20 日涨跌</dt>
              <dd>
                <Trend delta={performance[1].gain}>{signed(performance[1].gain)}</Trend>
              </dd>
            </div>
            <div>
              <dt>近 20 日年化波动</dt>
              <dd>{performance[1].volatility?.toFixed(2)}%</dd>
            </div>
          </>
        ) : (
          <>
            <div>
              <dt>估值位置</dt>
              <dd>
                {ratio.rank == null
                  ? '暂无可比分位'
                  : `${ratio.label} 处于历史 ${ratio.rank.toFixed(1)}% 分位`}
              </dd>
            </div>
            <div>
              <dt>业绩同比</dt>
              <dd>
                {current ? (
                  <>
                    营收{' '}
                    <Trend delta={current.TOTALOPERATEREVETZ}>
                      {amount(current.TOTALOPERATEREVETZ, '%')}
                    </Trend>
                    ，扣非{' '}
                    <Trend delta={current.KCFJCXSYJLRTZ}>
                      {amount(current.KCFJCXSYJLRTZ, '%')}
                    </Trend>
                  </>
                ) : (
                  '暂无可用财报'
                )}
              </dd>
            </div>
          </>
        )}
      </dl>
      {research.etf ? (
        <a className="st-notice-link" href="#volume">
          查看成交量与价量压力 ↘
        </a>
      ) : (
        <a className="st-notice-link" href="#notices">
          {flagged ? `${flagged} 条公告标题含关注词` : '核查公告与经营风险'}{' '}
          <span aria-hidden="true">↘</span>
        </a>
      )}
    </aside>
  );
}

export function Risk({ research, close }: { research: Research; close: number }) {
  const [shares, setShares] = useState('100');
  const [drop, setDrop] = useState('5');
  const valid =
    Number.isSafeInteger(Number(shares)) &&
    Number(shares) > 0 &&
    Number(shares) <= 1e9 &&
    Number(drop) > 0 &&
    Number(drop) <= 100;
  const loss = (Number(shares) * close * Number(drop)) / 100;
  return (
    <section id="risk">
      <div className="st-line">
        <h2>收益与风险</h2>
        <small>基准 · 沪深 300 价格指数</small>
      </div>
      {research.index.failed && (
        <p>
          指数暂不可用。 <button onClick={research.index.retry}>重试指数</button>
        </p>
      )}
      <div className="st-table-wrap">
        <table className="st-matrix" aria-label="标的与沪深 300 区间收益及风险对比">
          <thead>
            <tr>
              {['交易日', '标的涨跌', '沪深 300', '超额（百分点）', '最大回撤', '年化波动'].map(
                (h) => (
                  <th scope="col" key={h}>
                    {h}
                  </th>
                )
              )}
            </tr>
          </thead>
          <tbody>
            {research.performance.map(({ days, gain, market, excess, drawdown, volatility }) => (
              <tr key={days}>
                <th scope="row">近 {days} 日</th>
                <td>
                  <Trend delta={gain}>{signed(gain)}</Trend>
                </td>
                <td>
                  <Trend delta={market}>{signed(market)}</Trend>
                </td>
                <td>
                  <Trend delta={excess}>{signed(excess, '')}</Trend>
                </td>
                <td>
                  <Trend delta={drawdown}>{signed(drawdown)}</Trend>
                </td>
                <td>{amount(volatility, '%')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        按标的交易日取相同起止日期，超额为两者涨跌幅之差。最大回撤从区间内收盘高点算至后续低点；日收益样本标准差按
        250 日年化。盘中值为估算，缺少数据时显示 —。
      </p>
      <div className="st-stress">
        <h3>持仓压力测试</h3>
        <div>
          <label htmlFor="shares">{research.etf ? '持有份额' : '持有股数'}</label>
          <input
            id="shares"
            name="shares"
            type="number"
            inputMode="numeric"
            min="1"
            max="1000000000"
            step="1"
            value={shares}
            onChange={(e) => setShares(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="drop">假设跌幅 (%)</label>
          <input
            id="drop"
            name="drop"
            type="number"
            inputMode="decimal"
            min="0.01"
            max="100"
            step="any"
            value={drop}
            onChange={(e) => setDrop(e.target.value)}
          />
        </div>
        <output htmlFor="shares drop">
          {valid ? (
            <>
              按 ¥{price(close)} 估算，<Trend delta={-loss}>浮亏 ¥{price(loss)}</Trend>
            </>
          ) : (
            '请输入 1 至 10 亿的整数持仓数量和 0 至 100 之间的正跌幅。'
          )}
        </output>
      </div>
      <small>仅模拟所选日价格下跌的账面影响，未计交易费用、跳空及跌停无法卖出的风险。</small>
    </section>
  );
}

export function Valuations({ research, date }: { research: Research; date: string }) {
  const {
    history,
    sector,
    multiples: { current, rows },
  } = research;
  return (
    <section id="valuation">
      <div className="st-line">
        <h2>估值与同行</h2>
        <small>
          {current?.BOARD_NAME && `${current.BOARD_NAME} · `}
          {date} · 东方财富
        </small>
      </div>
      {history.failed ? (
        <p>
          估值暂不可用。 <button onClick={history.retry}>重试估值</button>
        </p>
      ) : !history.data ? (
        <p>正在加载估值…</p>
      ) : !current ? (
        <p>所选交易日暂无估值数据，未使用其他日期替代。</p>
      ) : (
        <>
          {sector.failed && (
            <p>
              同行数据暂不可用。 <button onClick={sector.retry}>重试同行</button>
            </p>
          )}
          <div className="st-table-wrap">
            <table className="st-matrix" aria-label="估值倍数与同行中位数、历史分位对比">
              <thead>
                <tr>
                  {['指标', '个股倍数', '同行中位数', '同行样本', '历史分位', '历史样本'].map(
                    (h) => (
                      <th scope="col" key={h}>
                        {h}
                      </th>
                    )
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map(({ key, label, basis, value, median, days, rank, companies }) => (
                  <tr key={key}>
                    <th scope="row">
                      {label} <small>{basis}</small>
                    </th>
                    <td>{amount(value, '倍')}</td>
                    <td>{amount(median, '倍')}</td>
                    <td>{companies} 家</td>
                    <td>
                      {rank != null && (
                        <span className="st-meter">
                          <span style={{ width: `${rank}%` }} />
                        </span>
                      )}
                      {rank == null ? '—' : `${rank.toFixed(1)}%`}
                    </td>
                    <td>{days} 日</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            历史分位表示此前最多 250 个交易日中，倍数不高于当日的比例。历史至少 20 日、同行至少 3
            家，均只比较正值，同行剔除本公司。TTM 为滚动十二个月，MRQ 为最近一季。
          </p>
          <small>
            低分位也可能源于盈利下修。亏损时不看 PE，银行优先比较 PB
            和资产质量；市现率按经营现金流计算。
          </small>
        </>
      )}
    </section>
  );
}

export function Notices({ research, code }: { research: Research; code: string }) {
  const {
    notices: { data, failed, retry },
    asOf,
  } = research;
  return (
    <section id="notices">
      <div className="st-line">
        <h2>公司公告与风险核查</h2>
        <small>东方财富 · 截至 {asOf}（含当日盘后）</small>
      </div>
      {failed ? (
        <p>
          公告暂不可用。 <button onClick={retry}>重试公告</button>
        </p>
      ) : !data ? (
        <p>正在查询公告…</p>
      ) : !data.length ? (
        <p>该日及之前未查到公告。</p>
      ) : (
        <ul className="st-news">
          {data.map((n) => (
            <li key={n.id}>
              <time>{n.date}</time>
              <span className={n.flagged ? 'st-right' : ''}>
                {n.flagged ? '重点核查' : n.category}
              </span>
              <a
                href={`https://data.eastmoney.com/notices/detail/${code}/${n.id}.html`}
                target="_blank"
                rel="noreferrer"
              >
                {n.title} ↗
              </a>
            </li>
          ))}
        </ul>
      )}
      <p>
        仅列最近 10
        条。按标题中的减持、质押、解禁、立案、担保等关键词提示核查，未标记也可能有风险。点击标题查看原文。
      </p>
      <h3>还需结合年报与行业资料核实</h3>
      <ul className="st-review">
        <li>
          <b>业务与竞争</b> 主要客户和供应商是否集中？市场份额、定价权和研发投入是否可持续？
        </li>
        <li>
          <b>行业与宏观</b> 需求、库存和产能在周期的哪个阶段？政策、汇率和原材料涨价如何影响利润？
        </li>
        <li>
          <b>治理与回报</b> 核对审计意见、关联交易、大股东质押、增发摊薄，以及分红和回购的现金来源。
        </li>
        <li>
          <b>预期与失效条件</b>{' '}
          下一季哪些数据能验证增长？若订单或利润率低于预期，当前估值是否仍合理？
        </li>
      </ul>
    </section>
  );
}
