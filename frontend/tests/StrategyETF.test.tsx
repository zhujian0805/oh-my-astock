import '@testing-library/jest-dom';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import Strategy from '../src/pages/Strategy';

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  history.replaceState(null, '', '/');
  vi.unstubAllGlobals();
});

it('loads Shanghai and Shenzhen ETFs without requesting company data, then restores stock research', async () => {
  const day = Array.from({ length: 25 }, (_, i) => [
    `2025-01-${String(i + 1).padStart(2, '0')}`,
    1,
    1.78,
    1.81,
    1,
    100,
  ]);
  const fetchQuote = vi.fn(async (url: string) => {
    const symbol = url.split('/').pop()!;
    return { ok: true, json: async () => ({ data: { [symbol]: { day } } }) };
  });
  vi.stubGlobal('fetch', fetchQuote);
  history.replaceState(null, '', '/?view=strategy&code=588060');
  render(<Strategy />);
  expect(await screen.findByText('SH 588060')).toBeInTheDocument();
  expect(screen.getByText('¥1.780')).toBeInTheDocument();
  const input = screen.getByLabelText('沪深股票或 ETF 代码');
  expect(input).toBeValid();
  const change = (value: string) => fireEvent.change(input, { target: { value } });
  change('123456');
  expect(input).toBeInvalid();
  change('159915');
  expect(input).toBeValid();
  fireEvent.click(screen.getByText('查询最新'));
  expect(await screen.findByText('SZ 159915')).toBeInTheDocument();
  expect(screen.getByText('成交量与价量压力')).toBeInTheDocument();
  const nav = screen.getByRole('navigation', { name: '研判报告目录' });
  expect(
    within(nav)
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'))
  ).toEqual(['#overview', '#signals', '#risk', '#volume']);
  expect(new Set(fetchQuote.mock.calls.map(([url]) => url))).toEqual(
    new Set([
      '/api/market/quote/sh588060',
      '/api/market/quote/sz159915',
      '/api/market/quote/sh000300',
    ])
  );
  change('600519');
  fireEvent.click(screen.getByText('查询最新'));
  expect(await screen.findByText('SH 600519')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: '基本面' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: '公司公告' })).toBeInTheDocument();
});
