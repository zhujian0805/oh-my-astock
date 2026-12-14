#!/usr/bin/env python3
"""Build the value-screen web page (index.html) with fresh quotes. Usage: build_page.py [OUT_DIR]"""
import os,json,datetime,statistics as st
os.environ.setdefault("REQUESTS_CA_BUNDLE","/etc/ssl/certs/ca-certificates.crt")
os.environ.setdefault("SSL_CERT_FILE","/etc/ssl/certs/ca-certificates.crt")
from pathlib import Path
from shutil import copyfile


def build_page(df, out, now, source):
    total = len(df)
    a = df[~df['名称'].str.contains('ST|退')]
    b = a[a['市盈率-动态'] > 0]
    c = b[b['市净率'] > 0]
    d = c[c['总市值'] > 300e8]
    e = d[d['市盈率-动态'] < 25].copy()
    e['ROE'] = e['市净率'] / e['市盈率-动态'] * 100
    f = e[e['ROE'] > 10].copy()
    f['score'] = (0.4 * f['ROE'].rank(pct=True)
                  + 0.3 * f['市盈率-动态'].rank(ascending=False, pct=True)
                  + 0.3 * f['市净率'].rank(ascending=False, pct=True))
    f = f.sort_values('score', ascending=False).reset_index(drop=True)
    rows = [[i+1, x['代码'], x['名称'].replace(' ', ''), round(x['最新价'], 2),
             round(x['市盈率-动态'], 2), round(x['市净率'], 2), round(x['ROE'], 2),
             int(round(x['总市值']/1e8)), round(x['年初至今涨跌幅'], 2), round(x['score'], 2)]
            for i, x in f.iterrows()]
    funnel = [[total, '全部 A 股', source],
              [len(a), '剔除 ST 和退市', f'名称含 ST 或退的排除(减 {total-len(a)})'],
              [len(b), '只留盈利股', f'动态 PE 大于 0(减 {len(a)-len(b)})'],
              [len(c), '净资产为正', f'PB 大于 0(减 {len(b)-len(c)})'],
              [len(d), '市值大于 300 亿', f'总市值大于 300 亿元(减 {len(c)-len(d)})'],
              [len(e), 'PE 低于 25', f'估值不高(减 {len(d)-len(e)})'],
              [len(f), '隐含 ROE 大于 10%', f'ROE = PB ÷ PE × 100%(减 {len(e)-len(f)})']]
    banks = {'601939': '建设银行', '601398': '工商银行', '601988': '中国银行', '601328': '交通银行'}
    bank_examples = [f'{banks[x["代码"]]} {x["市净率"]/x["市盈率-动态"]*100:.2f}%'
                     for _, x in d[d['代码'].isin(banks)].iterrows()]
    cols = list(zip(*rows))
    values = {'N': len(rows), 'TOTAL': total, 'CAPCUT': len(c)-len(d),
              'PEMIN': min(cols[4]), 'PEMED': round(st.median(cols[4]), 1),
              'PBMIN': min(cols[5]), 'PBMED': round(st.median(cols[5]), 1),
              'ROEMIN': round(min(cols[6]), 1), 'ROEMED': round(st.median(cols[6]), 1),
              'ROEMAX': round(max(cols[6])), 'BANKS': '、'.join(bank_examples) or '暂无可比数据',
              'FUN': json.dumps(funnel, ensure_ascii=False, separators=(',', ':')),
              'DATA': json.dumps(rows, ensure_ascii=False, separators=(',', ':'), allow_nan=False),
              'SOURCE': source, 'ISO': now.isoformat(timespec='seconds'), 'STAMP': now.strftime('%Y-%m-%d %H:%M')}
    template = Path(__file__).with_name('page.tpl.html').read_text(encoding='utf-8')
    for key, value in values.items():
        template = template.replace('{{%s}}' % key, str(value))
    assert '{{' not in template
    for route in ('potential-stocks', 'value-growth'):
        snapshot = Path(out) / route / 'index.html'
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        copyfile(Path(__file__).parent / route / 'index.html', snapshot)
    (Path(out) / 'index.html').write_text(template, encoding='utf-8')
    print(f'{total} stocks, {len(rows)} matches, {values["STAMP"]}: {out}')


if __name__ == '__main__':
    import akshare as ak
    import sys
    df = ak.stock_zh_a_spot_em()
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    build_page(df, sys.argv[1] if len(sys.argv)>1 else '/tmp/stock-site', now, '东方财富实时行情')
