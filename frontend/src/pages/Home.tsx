import { useEffect, useState } from 'react';
import { formatPercent } from '../utils/formatters';
import { getMarket } from '../utils/research';
import { price } from '../utils/strategy';
import Trend from './Trend';

function Index({ symbol, name }: { symbol: string; name: string }) {
  const [data, setData] = useState<{ date: string; value: number; delta: number } | null>();
  useEffect(() => {
    const controller = new AbortController();
    getMarket(symbol, controller.signal)
      .then(({ bars }) => {
        const last = bars[bars.length - 1];
        setData({
          date: last.date,
          value: last.close,
          delta: 100 * (last.close / bars[bars.length - 2].close - 1),
        });
      })
      .catch(() => {
        if (!controller.signal.aborted) setData(null);
      });
    return () => controller.abort();
  }, [symbol]);
  return (
    <div>
      <h2 className="font-medium">{name}</h2>
      {data ? (
        <>
          <div className="text-2xl font-semibold tabular-nums mt-1">{price(data.value)}</div>
          <Trend delta={data.delta}>{formatPercent(data.delta)}</Trend>
          <div className="text-xs mt-1 text-gray-500">{data.date}</div>
        </>
      ) : (
        <p>{data === null ? '暂不可用' : '查询中…'}</p>
      )}
    </div>
  );
}

const Home = ({ onNavigate }: { onNavigate: (id: string) => void }) => {
  return (
    <div className="w-full max-w-6xl mx-auto py-6">
      <h1 className="text-2xl font-bold mb-5">市场概览</h1>
      <div className="grid grid-cols-2 md:grid-cols-5 bg-white dark:bg-gray-800 p-6 gap-6 shadow-sm rounded-xl">
        {[
          ['sh000001', '上证指数'],
          ['sz399001', '深证成指'],
          ['sh000300', '沪深 300'],
          ['sz399006', '创业板指'],
          ['sh000688', '科创 50'],
        ].map(([symbol, name]) => (
          <Index key={symbol} symbol={symbol} name={name} />
        ))}
      </div>
      <p className="text-sm my-3 text-gray-500">腾讯行情 · 打开首页时查询，盘中报价可能延迟。</p>
      <h2 className="text-xl font-semibold mt-8 mb-3">研究工具</h2>
      {[
        ['strategy', '证券综合研判', '股票与 ETF 的交易信号、量能与风险'],
        ['stocks', '股票列表', '按行业、细分行业、上市板块和地区查找 A 股'],
        ['money-flow', '资金流向', '行业、概念、地域资金排行与资金走势'],
        ['rotation', '板块轮动', '按日、周、月回看行业涨跌、资金净流入与排名变化'],
        ['watch', '自选对比', '连续涨跌、股息率与走势相似度'],
        ['screen', '价值选股', '市值、估值、隐含 ROE 与历史研究报告'],
        ['market-overview', '股票市场总貌', '交易所概况、地区与行业成交'],
        ['stock-individual', '历史行情数据', '按名称或代码查询日线图与明细'],
      ].map(([id, title, desc]) => (
        <button
          key={id}
          className="w-full text-left flex flex-wrap items-center border-b dark:border-gray-700 py-4 hover:text-blue-600"
          onClick={() => onNavigate(id)}
        >
          <b className="w-44">{title}</b>
          <span className="text-sm text-gray-500">{desc}</span>
          <span className="ml-auto" aria-hidden="true">
            →
          </span>
        </button>
      ))}
    </div>
  );
};

export default Home;
