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
