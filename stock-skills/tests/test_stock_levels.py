from datetime import date
from pathlib import Path
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'stock-levels'))
from levels import analyze, html_report, left_watch, resolve


def test_breakout_uses_prior_range_and_excludes_partial_bar():
    prices = [10, 11, 12, 11, 10, 9, 8, 9] * 4 + [13, 30]
    data = pd.DataFrame({'日期': pd.date_range('2026-01-01', periods=len(prices)),
                         '开盘': prices, '收盘': prices, '最高': [p + .2 for p in prices],
                         '最低': [p - .2 for p in prices], '成交量': [100] * 32 + [210, 9999]})
    report = analyze(data.iloc[::-1], date(2026, 2, 2))
    assert report['close'] == 13
    assert report['previous_5d_high'] == 11.2
    assert '突破' in report['status']
    assert report['volume_vs_prior_5d'] == 2.1
    assert report['support'][0]['low'] == 7.8 and report['support'][0]['pivots'] == 3
    assert report['resistance'] == []
    assert report['daily']['high'] == 13.2
    assert report['support'][0]['examples'] == ['2026-01-07', '2026-01-15', '2026-01-23']
    page = html_report([dict(stock='示例', code='600403', source='测试', **report),
                        dict(stock='未知', error='<unresolved>')])
    assert '2026-01-23' in page and '收盘跌破 7.80 元' in page
    assert '>开盘<' in page and '>最高<' in page and '>最低<' in page
    assert '&lt;unresolved&gt;' in page and 'href="#stock-2"' in page
    assert '左侧观察' in page and '右侧观察' in page
    with pytest.raises(ValueError, match='21'):
        analyze(data, date(2026, 1, 10))

    # A breach must remain visible even after the close falls below the old support.
    data = data.astype({'收盘': float})
    data.loc[32, ['开盘', '最高', '最低', '收盘']] = [8, 8.1, 7.3, 7.5]
    report = analyze(data, date(2026, 2, 2))
    assert report['support'] == []
    assert report['left_side']['status'] == '收盘跌破支撑'
    assert report['left_side']['zone']['low'] == 7.8
    index_page = html_report([dict(stock='科创50', code=resolve('科创50'), is_index=True, source='测试', **report)])
    assert '收盘价（点）' in index_page and '价位（点）' in index_page


@pytest.mark.parametrize(('low', 'close', 'status'), [
    (10.4, 10.6, '尚未接近支撑'), (10.2, 10.3, '接近支撑'), (10.0, 10.1, '触及支撑区'),
    (9.7, 9.9, '盘中跌破后收回'), (9.7, 9.75, '收盘跌破支撑'),
])
def test_left_watch_states(low, close, status):
    assert left_watch(dict(low=9.8, high=10), low, close)['status'] == status
    assert left_watch(None, low, close)['status'] == '无历史支撑参考'
