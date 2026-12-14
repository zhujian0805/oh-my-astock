export type Filing = {
  SECUCODE: string;
  ORG_TYPE: string;
  REPORT_DATE: string;
  NOTICE_DATE: string;
  REPORT_DATE_NAME: string;
} & Partial<Record<Metric, number | null>>;

type Metric =
  | 'TOTALOPERATEREVE'
  | 'PARENTNETPROFIT'
  | 'KCFJCXSYJLR'
  | 'TOTALOPERATEREVETZ'
  | 'PARENTNETPROFITTZ'
  | 'KCFJCXSYJLRTZ'
  | 'ROEJQ'
  | 'XSMLL'
  | 'XSJLL'
  | 'EPSJB'
  | 'NETCASH_OPERATE_PK'
  | 'ZCFZL'
  | 'LD'
  | 'ROIC'
  | 'YSZKZZTS'
  | 'CHZZTS'
  | 'DJD_TOI_YOY'
  | 'DJD_DEDUCTDPNP_YOY'
  | 'NONPERLOAN'
  | 'BLDKBBL'
  | 'HXYJBCZL';

type Row = [Metric, string, string, string];
const common: Row[] = [
  ['TOTALOPERATEREVE', '营业总收入', '亿', '业务规模是否扩大？'],
  ['TOTALOPERATEREVETZ', '营收同比', '%', '与利润增速对照，识别增收不增利。'],
  ['PARENTNETPROFIT', '归母净利润', '亿', '归属于上市公司股东的利润。'],
  ['PARENTNETPROFITTZ', '归母净利润同比', '%', '连续下滑时，查成本、费用和减值。'],
  ['KCFJCXSYJLR', '扣非归母净利润', '亿', '扣除非经常性损益后还赚多少？'],
  ['KCFJCXSYJLRTZ', '扣非净利润同比', '%', '若明显弱于归母增速，查一次性收益。'],
  ['DJD_TOI_YOY', '单季营收同比', '%', '只看最近一个季度，识别增长拐点。'],
  ['DJD_DEDUCTDPNP_YOY', '单季扣非同比', '%', '与累计增速对照，留意基数效应。'],
  ['ROEJQ', '加权 ROE', '%', '股东资金回报率，结合杠杆看。'],
  ['EPSJB', '基本每股收益', '元', '每股对应的利润，留意增发摊薄。'],
];
const corporate: Row[] = [
  ['ROIC', '投入资本回报率', '%', '结合资金成本，判断扩张能否创造价值。'],
  ['XSMLL', '毛利率', '%', '看售价和生产成本的变化。'],
  ['XSJLL', '净利率', '%', '每百元收入最终能留下多少利润？'],
  ['NETCASH_OPERATE_PK', '经营现金流净额', '亿', '盈利却长期净流出，需查回款和存货。'],
  ['YSZKZZTS', '应收账款周转天数', '天', '天数增加可能意味着回款变慢。'],
  ['CHZZTS', '存货周转天数', '天', '结合生产周期，核查库存积压和减值。'],
  ['ZCFZL', '资产负债率', '%', '与同行比较，负债上升时关注利息负担。'],
  ['LD', '流动比率', '倍', '流动资产能否覆盖短期负债？'],
];
const bank: Row[] = [
  ['NONPERLOAN', '不良贷款率', '%', '升高意味着贷款质量可能转弱。'],
  ['BLDKBBL', '拨备覆盖率', '%', '贷款损失准备对不良贷款的覆盖程度。'],
  ['HXYJBCZL', '核心一级资本充足率', '%', '衡量核心资本抵御风险的能力。'],
];
export const metrics = (type: string) => [...common, ...(type === '银行' ? bank : corporate)];

export async function getFilings(code: string, signal: AbortSignal): Promise<Filing[]> {
  const security = `${code}.${code.startsWith('6') ? 'SH' : 'SZ'}`;
  const params = new URLSearchParams({
    reportName: 'RPT_F10_FINANCE_MAINFINADATA',
    columns: [
      'SECUCODE',
      'ORG_TYPE',
      'REPORT_DATE',
      'REPORT_DATE_NAME',
      'NOTICE_DATE',
      ...[...common, ...corporate, ...bank].map((row) => row[0]),
    ].join(','),
    filter: `(SECUCODE="${security}")`,
    sortColumns: 'REPORT_DATE',
    sortTypes: '-1',
    pageSize: '12',
  });
  const res = await fetch(`https://datacenter-web.eastmoney.com/api/data/v1/get?${params}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
    referrerPolicy: 'no-referrer',
  });
  if (!res.ok) throw new Error();
  const json = await res.json();
  if (!json.success || !Array.isArray(json.result?.data)) throw new Error();
  return json.result.data.filter(
    (r: Filing) => r.SECUCODE === security && r.REPORT_DATE && r.NOTICE_DATE
  );
}

export function compareFilings(rows: Filing[], date: string) {
  const known = rows.filter(
    (r) => r.NOTICE_DATE.slice(0, 10) <= date && r.REPORT_DATE.slice(0, 10) <= date
  );
  const current = known[0];
  if (!current) return {};
  const lastYear = Number(current.REPORT_DATE.slice(0, 4)) - 1 + current.REPORT_DATE.slice(4, 10);
  return { current, previous: known.find((r) => r.REPORT_DATE.startsWith(lastYear)) };
}

export function amount(value: unknown, unit: string) {
  if (value == null || String(value).trim() === '' || !Number.isFinite(Number(value))) return '—';
  const n = Number(value) / (unit === '亿' ? 1e8 : 1);
  return n.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + unit;
}
