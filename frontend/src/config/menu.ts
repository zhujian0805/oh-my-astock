/**
 * Menu Configuration
 * Defines all menu items and their associated components
 */

import { MenuItem } from '../types';
import StockPrices from '../pages/StockPrices';
import StockMarketOverviewPage from '../pages/StockMarketOverviewPage';
import Home from '../pages/Home';
import Strategy from '../pages/Strategy';
import MoneyFlow from '../pages/MoneyFlow';
import { ValueScreen, Watchlist } from '../pages/StockTools';

/**
 * Available menu items
 * Each item maps to a page/component
 */
export const menuItems: MenuItem[] = [
  {
    id: 'home',
    label: '首页',
    component: Home,
  },
  { id: 'strategy', label: '个股综合研判', component: Strategy },
  { id: 'money-flow', label: '资金流向', component: MoneyFlow },
  { id: 'watch', label: '自选对比', component: Watchlist },
  { id: 'screen', label: '价值选股', component: ValueScreen },
  {
    id: 'market',
    label: '股市数据',
    children: [
      {
        id: 'market-overview',
        label: '股票市场总貌',
        component: StockMarketOverviewPage,
      },
      {
        id: 'stock-individual',
        label: '历史行情数据',
        component: StockPrices,
      },
    ],
  },
];

export default menuItems;
