export const dimensions = {
  BOARD_NAME_1LEVEL: '行业',
  BOARD_NAME_2LEVEL: '细分行业',
  TRADE_MARKET: '上市板块',
  PROVINCE: '地区',
};
export type Field = keyof typeof dimensions;
export const fields = Object.keys(dimensions) as Field[];
export type Listing = {
  SECURITY_CODE: string;
  SECURITY_NAME_ABBR: string;
} & Record<Field, string | null>;

type Page = { pages: number; count: number; data: Listing[] };

// Use the active listing catalog, including companies with no valuation data.
export async function loadDirectory(signal: AbortSignal) {
  async function page(number: number): Promise<Page> {
    const params = new URLSearchParams({
      reportName: 'RPT_F10_ORG_BASICINFO',
      columns: ['SECURITY_CODE', 'SECURITY_NAME_ABBR', ...fields].join(','),
      filter: '(LISTING_STATE="0")(SECURITY_TYPE="A股")',
      sortColumns: 'SECURITY_CODE',
      sortTypes: '1',
      pageSize: '500',
      pageNumber: String(number),
    });
    const response = await fetch(`https://datacenter-web.eastmoney.com/api/data/v1/get?${params}`, {
      signal:
        typeof AbortSignal.any === 'function'
          ? AbortSignal.any([signal, AbortSignal.timeout(15000)])
          : signal,
      referrerPolicy: 'no-referrer',
    });
    if (!response.ok) throw new Error('Directory unavailable');
    const { result } = await response.json();
    if (
      !Array.isArray(result?.data) ||
      !Number.isInteger(result.pages) ||
      result.pages < 1 ||
      result.pages > 30
    )
      throw new Error('Invalid directory');
    return result;
  }
  const first = await page(1);
  const rows = [...first.data];
  for (let start = 2; start <= first.pages; start += 4) {
    const batch = await Promise.all(
      Array.from({ length: Math.min(4, first.pages - start + 1) }, (_, i) => page(start + i))
    );
    for (const part of batch) rows.push(...part.data);
  }
  if (
    !rows.length ||
    rows.length !== first.count ||
    new Set(rows.map((r) => r.SECURITY_CODE)).size !== first.count ||
    rows.some(
      (r) =>
        !/^\d{6}$/.test(r.SECURITY_CODE) ||
        typeof r.SECURITY_NAME_ABBR !== 'string' ||
        fields.some((key) => r[key] != null && typeof r[key] !== 'string')
    )
  ) {
    throw new Error('Incomplete directory');
  }
  return rows;
}
