import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import StockList from '../src/pages/StockList';

const bank = {
  SECURITY_CODE: '000001',
  SECURITY_NAME_ABBR: '平安银行',
  BOARD_NAME_1LEVEL: '银行',
  BOARD_NAME_2LEVEL: '银行Ⅱ',
  TRADE_MARKET: '深交所主板',
  PROVINCE: '广东',
};
const other = {
  ...bank,
  SECURITY_CODE: '920001',
  SECURITY_NAME_ABBR: '测试',
  BOARD_NAME_1LEVEL: '电子',
  BOARD_NAME_2LEVEL: '半导体',
  TRADE_MARKET: '北京证券交易所',
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function response(data: unknown[], count: number, pages: number) {
  return { ok: true, json: async () => ({ result: { data, count, pages } }) };
}

it('filters across pages, resets pagination and clears dependent selections', async () => {
  const banks = Array.from({ length: 50 }, (_, i) => ({
    ...bank,
    SECURITY_CODE: String(i + 1).padStart(6, '0'),
  }));
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(response(banks, 51, 2))
      .mockResolvedValueOnce(response([other], 51, 2))
  );
  render(<StockList />);
  fireEvent.click(await screen.findByText('下一页'));
  expect(screen.getByText('测试 920001').closest('a')).toBeNull();
  const change = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  change('行业', '银行');
  expect(screen.queryByText('半导体')).toBeNull();
  change('细分行业', '银行Ⅱ');
  change('上市板块', '深交所主板');
  change('地区', '广东');
  change('代码或名称', '000001');
  expect(screen.getByRole('link').getAttribute('href')).toBe('?view=strategy&code=000001');
  change('行业', '电子');
  expect(screen.getByRole('status').textContent).toContain('没有匹配');
  expect((screen.getByLabelText('细分行业') as HTMLSelectElement).value).toBe('');
  fireEvent.click(screen.getByText('重置'));
  expect(screen.getByRole('status').textContent).toContain('共 51 只');
});

it('rejects duplicate pages and retries without showing a partial list', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(response([bank, bank], 2, 1))
      .mockResolvedValueOnce(response([bank], 1, 1))
  );
  render(<StockList />);
  fireEvent.click(await screen.findByText('重试'));
  expect(await screen.findByRole('link')).toBeTruthy();
});
