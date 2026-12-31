import { price, type Bar } from '../utils/strategy';
import MarketBreadth, { MarketMove, useIndexBars } from './MarketBreadth';

function Index({ symbol, name }: { symbol: string; name: string }) {
  return <IndexValue name={name} bars={useIndexBars(symbol)} />;
}

function IndexValue({ name, bars }: { name: string; bars: Bar[] | null | undefined }) {
  const data = bars?.[bars.length - 1];
  const prior = bars?.[bars.length - 2];
  const delta = data && prior ? 100 * (data.close / prior.close - 1) : undefined;
  return (
    <div className="min-w-0 px-3 py-3 sm:px-4">
      <h3 className="text-sm font-medium">{name}</h3>
      {data && delta !== undefined ? (
        <>
          <div className="mt-1 text-xl font-semibold tabular-nums">{price(data.close)}</div>
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-sm tabular-nums">
            <MarketMove value={delta} />
            <time className="text-xs text-gray-600 dark:text-gray-400" dateTime={data.date}>
              {data.date}
            </time>
          </div>
        </>
      ) : (
        <p>{bars === null ? '暂不可用' : '查询中…'}</p>
      )}
    </div>
  );
}

const Home = ({ onNavigate }: { onNavigate: (id: string) => void }) => {
  const large = useIndexBars('sh000300');
  return (
    <div className="w-full max-w-6xl mx-auto py-6">
      <h1 className="text-2xl font-bold mb-5">市场概览</h1>
      <section className="rounded-xl bg-white p-2 shadow-sm dark:bg-gray-800">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-gray-100 px-3 pb-2 pt-1 dark:border-gray-700 sm:px-4">
          <h2 className="font-semibold">主要指数</h2>
          <p className="text-xs text-gray-600 dark:text-gray-400">腾讯行情 · 盘中报价可能延迟</p>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
          <Index symbol="sh000001" name="上证指数" />
          <Index symbol="sz399001" name="深证成指" />
          <IndexValue name="沪深 300" bars={large} />
          {[
            ['sz399006', '创业板指'],
            ['sh000688', '科创 50'],
          ].map(([symbol, name]) => (
            <Index key={symbol} symbol={symbol} name={name} />
          ))}
        </div>
      </section>
      <MarketBreadth large={large} />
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
