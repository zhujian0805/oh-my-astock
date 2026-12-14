import { useEffect, useState } from 'react';
import { amount, compareFilings, Filing, getFilings, metrics } from '../utils/fundamentals';
import Trend from './Trend';

type Props = { code: string; historyDate?: string; quote?: string[] };

export default function Fundamentals({ code, historyDate, quote }: Props) {
  const [rows, setRows] = useState<Filing[]>();
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    getFilings(code, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [code, attempt]);
  const asOf =
    historyDate ??
    new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
  const { current, previous } = compareFilings(rows ?? [], asOf);
  return (
    <section id="fundamentals" aria-label="公司基本面">
      <div className="st-line">
        <h2>公司基本面</h2>
        {current && (
          <small>
            {current.REPORT_DATE_NAME} · 公告日 {current.NOTICE_DATE.slice(0, 10)}
          </small>
        )}
      </div>
      {!historyDate && quote && (
        <>
          <div className="st-legend">
            <b>最新估值</b>
            <span>市盈率 PE {amount(quote[39], '倍')}</span>
            <span>市净率 PB {amount(quote[46], '倍')}</span>
            <span>总市值 {amount(quote[45], '')} 亿元</span>
          </div>
          <p>
            PE 看股价相对盈利，PB 看股价相对净资产。先与同行和自身历史比较；亏损时 PE
            不适合判断贵贱。
          </p>
        </>
      )}
      {historyDate && (
        <p>
          按 {historyDate}{' '}
          当天及之前的公告日筛选，含当日盘后公告；不展示当前估值。历史财报可能经过追溯调整。
        </p>
      )}
      {failed ? (
        <p role="alert">
          财报暂时无法加载。 <button onClick={() => retry((n) => n + 1)}>重试财报</button>
        </p>
      ) : !rows ? (
        <p role="status">正在查询财报…</p>
      ) : !current ? (
        <p>未找到截至该日已披露的财报。</p>
      ) : (
        <>
          <p>
            {current.ORG_TYPE === '银行'
              ? '银行重点看贷款质量、拨备和资本缓冲。'
              : '先看营收和扣非利润是否同步增长，再核对现金流和负债。'}{' '}
            利润和现金流按年初至报告期末累计，增速与上年同期相比。
          </p>
          <p>
            <Trend delta={1}>增长</Trend> · <Trend delta={-1}>下降</Trend> ·{' '}
            <Trend delta={0}>持平</Trend>。
            同比增速按正负标色，其他本期数值与上年同期比较。颜色只表示方向，不代表好坏。
          </p>
          <table className="st-finance">
            <thead>
              <tr>
                <th>指标</th>
                <th>{current.REPORT_DATE_NAME}</th>
                <th>{previous?.REPORT_DATE_NAME ?? '上年同期'}</th>
                <th>怎么看</th>
              </tr>
            </thead>
            <tbody>
              {metrics(current.ORG_TYPE).map(([key, label, unit, hint]) => {
                const now = current[key];
                const prior = previous?.[key];
                const growth = key.endsWith('TZ');
                const delta = growth
                  ? now
                  : now == null || prior == null
                    ? null
                    : amount(now, unit) === amount(prior, unit)
                      ? 0
                      : now - prior;
                return (
                  <tr key={key}>
                    <th scope="row">{label}</th>
                    <td>
                      <Trend delta={delta}>{amount(now, unit)}</Trend>
                    </td>
                    <td>
                      {growth ? (
                        <Trend delta={prior}>{amount(prior, unit)}</Trend>
                      ) : (
                        amount(prior, unit)
                      )}
                    </td>
                    <td>{hint}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            财报：东方财富 · 估值：腾讯行情。—
            表示未提供或不适用。基本面供交叉核对，不计入左右侧评分。
          </p>
        </>
      )}
    </section>
  );
}
