import '@testing-library/jest-dom';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { Watchlist } from '../src/pages/StockTools';
import { getMarket } from '../src/utils/research';

vi.mock('../src/utils/research', () => ({ getMarket: vi.fn() }));

afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

it('compares A shares and ETFs using their respective exchange symbols', async () => {
  localStorage.setItem('astock:watch', '600403');
  const dividends = vi.fn().mockResolvedValue({ json: async () => ({ result: { data: [] } }) });
  vi.stubGlobal('fetch', dividends);
  vi.mocked(getMarket).mockImplementation(async (symbol) => ({
    bars: [
      { date: '2026-12-14', open: 1.782, high: 1.782, low: 1.782, close: 1.782, volume: 100 },
      { date: '2026-12-15', open: 1.785, high: 1.785, low: 1.785, close: 1.785, volume: 110 },
    ],
    quote: ['', symbol],
    source: 'tencent',
    asOf: undefined,
  }));

  const navigate = vi.fn();
  render(<Watchlist onNavigate={navigate} />);
  await screen.findByRole('link', { name: 'sh600403 600403' });
  const input = screen.getByRole<HTMLInputElement>('textbox', { name: /沪深股票或 ETF 代码/ });
  fireEvent.change(input, { target: { value: '600403,58' } });
  expect(input).toBeInvalid();
  fireEvent.change(input, { target: { value: '600403,588060' } });
  expect(input).toBeValid();
  fireEvent.change(input, { target: { value: '600403,588060，159915' } });
  expect(input).toBeValid();
  fireEvent.click(screen.getByRole('button', { name: '保存并对比' }));

  const shETF = await screen.findByRole('row', { name: /sh588060 588060/ });
  expect(within(shETF).getByText('1.785')).toBeInTheDocument();
  const link = within(shETF).getByRole('link');
  expect(link).toHaveAttribute('href', '?view=strategy&code=588060');
  fireEvent.click(link);
  expect(navigate).toHaveBeenCalledWith('strategy');
  expect(sessionStorage.getItem('astock:code')).toBe('588060');
  expect(screen.getByRole('link', { name: /sz159915 159915/ })).toHaveAttribute(
    'href',
    '?view=strategy&code=159915'
  );
  expect(localStorage.getItem('astock:watch')).toBe('600403,588060,159915');
  expect(dividends.mock.calls.every(([url]) => decodeURIComponent(url).includes('600403'))).toBe(
    true
  );
});

const history = Array.from({ length: 22 }, (_, i) => ({
  date: `2026-12-${String(i + 1).padStart(2, '0')}`,
  high: 110,
  low: 100,
  close: 106,
  volume: 100,
}));
const breakout = { ...history[21], close: 112, high: 113, volume: 160 };
const intraday = { ...breakout, date: '2026-12-23', provisional: true };

it('prioritizes changes at the last two closes without moving the similarity baseline', async () => {
  localStorage.setItem('astock:watch', '588060,159915,510300');
  vi.mocked(getMarket).mockImplementation(async (symbol) => ({
    bars:
      symbol === 'sh510300'
        ? history.slice(0, -1)
        : [...history.slice(0, -1), symbol === 'sz159915' ? breakout : history[21], intraday],
    quote: ['', symbol],
    source: symbol === 'sh510300' ? 'snapshot' : 'eastmoney',
    asOf: symbol === 'sh510300' ? '2026-12-21' : undefined,
  }));

  render(<Watchlist onNavigate={vi.fn()} />);
  await screen.findByRole('table');
  expect(screen.getByRole('status')).toHaveTextContent('2026-12-21 → 2026-12-22');
  const [, changed, base, stale] = screen.getAllByRole('row');
  expect(changed).toHaveTextContent('159915');
  expect(changed).toHaveTextContent('观望 → 右侧候选');
  expect(changed).toHaveTextContent('新满足：收盘高于 MA20（106.30）、收盘突破前高（110.00）');
  expect(changed).toHaveTextContent('成交量 ≥ 前20日均量的 1.5 倍（1.600 倍）');
  expect(changed).toHaveTextContent('2026-12-23 盘中预估');
  expect(changed).toHaveTextContent('东方财富');
  expect(base).toHaveTextContent('维持观望');
  expect(within(base).getByText('基准')).toBeInTheDocument();
  expect(stale).toHaveTextContent('收盘行情滞后');
  expect(stale).toHaveTextContent('2026-12-21');
  expect(stale).toHaveTextContent('快照');
  expect(stale).not.toHaveTextContent('候选');
});

it('keeps quotes but withholds signals if the reference sessions cannot be loaded', async () => {
  localStorage.setItem('astock:watch', '588060');
  vi.mocked(getMarket).mockImplementation(async (symbol) => {
    if (symbol === 'sh000300') throw new Error('unavailable');
    return { bars: history, quote: undefined, source: 'tencent', asOf: undefined };
  });
  render(<Watchlist onNavigate={vi.fn()} />);
  const row = await screen.findByRole('row', { name: /588060/ });
  expect(row).toHaveTextContent('腾讯行情');
  expect(row).toHaveTextContent('交易日待核实');
  expect(screen.getByRole('status')).toHaveTextContent('暂不判断信号变化');
});
