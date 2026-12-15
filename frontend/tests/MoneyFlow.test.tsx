import '@testing-library/jest-dom';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import MoneyFlow from '../src/pages/MoneyFlow';
import { aggregateTrades, summarize } from '../src/utils/marketFlow';

const mockFetch = vi.fn<typeof fetch>();
const industries = [
  {
    category: 'new_jr',
    name: '金融',
    netamount: '-100000000',
    ratioamount: '-0.01',
    avg_changeratio: '0',
  },
  {
    category: 'new_qczz',
    name: '汽车制造',
    netamount: '300000000',
    ratioamount: '0.035',
    avg_changeratio: '-0.02',
  },
  {
    category: 'new_dzxx',
    name: '电子信息',
    netamount: '-500000000',
    ratioamount: '-0.04',
    avg_changeratio: null,
  },
];

function response(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status });
}

describe('资金流向', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    vi.stubGlobal('fetch', (url: string, options: RequestInit) =>
      url === '/api/market/flow/7'
        ? Promise.resolve(response([{ category: 'hs_a', name: '沪深A股', netamount: '600000000' }]))
        : mockFetch(url, options)
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('loads the industry-wide ranking without requiring a stock code', async () => {
    mockFetch.mockResolvedValue(response(industries));
    render(<MoneyFlow />);

    const table = await screen.findByRole('table', { name: '行业资金排名' });
    expect(mockFetch).toHaveBeenCalledWith('/api/market/industry-flow', expect.anything());
    expect(screen.queryByRole('search')).not.toBeInTheDocument();
    expect(screen.getByText('共 3 个行业：1 个净流入，2 个净流出')).toBeVisible();
    const rankedNames = () =>
      within(table)
        .getAllByRole('rowheader')
        .map((cell) => cell.textContent);
    expect(rankedNames()).toEqual(['汽车制造', '金融', '电子信息']);
    expect(within(table).getByText('↑3.00 亿元')).toHaveClass('st-up');
    expect(within(table).getByText('↑3.50%')).toBeVisible();
    expect(within(table).getByText('↓-2.00%')).toBeVisible();
    expect(within(table).getByText('—')).toBeVisible();

    fireEvent.change(screen.getByLabelText('资金方向'), { target: { value: 'out' } });
    expect(rankedNames()).toEqual(['电子信息', '金融']);
    expect(within(table).getByText('↓-5.00 亿元')).toHaveClass('st-down');

    fireEvent.change(screen.getByLabelText('资金方向'), { target: { value: 'in' } });
    expect(rankedNames()).toEqual(['汽车制造']);
  });

  it('retries a failed request and handles an empty industry report', async () => {
    mockFetch.mockResolvedValueOnce(response({}, 502)).mockResolvedValueOnce(response([]));
    render(<MoneyFlow />);

    expect(await screen.findByRole('alert')).toHaveTextContent('暂时无法获取行业资金流向');
    fireEvent.click(screen.getByRole('button', { name: '重试' }));
    expect(await screen.findByText('暂无行业资金数据，请稍后刷新。')).toBeVisible();
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it('keeps the market total independent of concepts and drills into regions by category', async () => {
    const history = Array.from({ length: 5 }, (_, index) => ({
      opendate: `2026-12-${14 - index}`,
      netamount: '200000000',
      r0_net: '50000000',
    }));
    mockFetch.mockImplementation(async (path) => {
      if (path === '/api/market/industry-flow') return response(industries);
      if (path === '/api/market/flow/10')
        return response([
          { category: 'chgn_701241', name: '人形机器人', netamount: 700000000 },
          { category: 'chgn_700124', name: '机器人概念', netamount: 800000000 },
        ]);
      if (path === '/api/market/flow/8')
        return response([{ category: 'diyu_330000', name: '浙江省', netamount: 123 }]);
      if (path === '/api/market/flow/8/diyu_330000' || path === '/api/market/flow/7/hs_a')
        return response(history);
      throw new Error('Unexpected path');
    });
    render(<MoneyFlow />);
    await screen.findByRole('table');
    fireEvent.click(screen.getByRole('button', { name: '概念' }));
    await screen.findByRole('table', { name: '概念资金排名' });
    expect(screen.getByText('↑6.00 亿元')).toBeVisible();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '人形' } });
    fireEvent.click(screen.getByRole('button', { name: '热力图' }));
    expect(screen.getByRole('button', { name: /人形机器人/ })).toBeVisible();
    expect(screen.queryByRole('button', { name: /机器人概念/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '地域' }));
    fireEvent.click(await screen.findByRole('button', { name: '浙江省' }));
    const comparison = await screen.findByRole('table', { name: '历史资金排名' });
    expect(await within(comparison).findByText('↑10.00 亿元')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: '近3日' }));
    expect(within(comparison).getByText('↑6.00 亿元')).toBeVisible();
    expect(within(comparison).getByText('持续流入')).toBeVisible();
  });

  it('keeps the rotation matrix in sync with the chosen trading window', async () => {
    const dates = Array.from({ length: 10 }, (_, i) => ({
      opendate: `2026-12-${20 - i}`,
      netamount: i + 1,
    }));
    mockFetch.mockImplementation(async (path) =>
      response(path === '/api/market/industry-flow' ? industries : dates)
    );
    render(<MoneyFlow />);
    fireEvent.click(await screen.findByRole('button', { name: /资金轮动/ }));
    fireEvent.click(await screen.findByRole('button', { name: '轮动图' }));
    const matrix = await screen.findByRole('table', { name: '资金轮动图' });
    expect(within(matrix).getAllByRole('columnheader')).toHaveLength(11);
    fireEvent.click(screen.getByRole('button', { name: '近3日' }));
    expect(within(matrix).getAllByRole('columnheader')).toHaveLength(4);
    expect(within(matrix).getByText('12-18')).toBeVisible();
  });

  it('aligns historical comparisons by date without silently filling gaps', () => {
    const dates = ['05', '04', '03', '02', '01'];
    const result = summarize(
      [
        { date: '05', net: 4 },
        { date: '03', net: 2 },
        { date: '02', net: 5 },
      ],
      dates,
      3
    );
    expect(result.net).toBeUndefined();
    expect(result.streak).toBe(1);
    expect(result.series[1]).toBeUndefined();
  });

  it('distinguishes a three-day recovery from a continuous inflow', () => {
    const days = [8, -1, 3, -4, -8, -5, 2, 1, 0, -1].map((net, i) => ({ date: String(i), net }));
    const summary = summarize(
      days,
      days.map((day) => day.date),
      3
    );
    expect(summary).toMatchObject({ net: 10, ten: -5, streak: 1, status: '资金回流' });
    expect(summary.main).toBeUndefined();
  });

  it('separates funds and B shares, deduplicates quotes and weights market ratios by turnover', () => {
    const quote = { amount: 100, netamount: 10, changeratio: 0.01, r0_net: 4, r3_net: 3 };
    const { market, etf } = aggregateTrades([
      { ...quote, symbol: 'sh600001' },
      { ...quote, symbol: 'sh600001' },
      { ...quote, symbol: 'sh600002', amount: 300, netamount: -30 },
      { ...quote, symbol: 'sh900010' },
      { ...quote, symbol: 'sh510300', name: '沪深300ETF' },
    ]);
    expect(market).toHaveLength(1);
    expect(market[0]).toMatchObject({
      name: '沪市主板',
      count: 2,
      net: -20,
      share: -0.05,
      main: 8,
      retail: 6,
    });
    expect(etf.map((row) => row.code)).toEqual(['sh510300']);
  });
});
