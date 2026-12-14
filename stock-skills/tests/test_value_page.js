const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const template = fs.readFileSync(
  path.join(__dirname, '../skills/a-share-value-screen/page.tpl.html'), 'utf8'
);
const linkFunctions = template.match(/function quoteUrl\(code\)\{[\s\S]*?\n\}\nfunction stockLink\(code,text\)\{[^\n]*\}/)[0];
const context = vm.createContext({});
vm.runInContext(linkFunctions, context);

test('quote links cover Shanghai, Shenzhen and Beijing stocks', () => {
  for (const [code, url] of [
    ['600938', 'https://gushitong.baidu.com/stock/ab-600938'],
    ['688001', 'https://gushitong.baidu.com/stock/ab-688001'],
    ['000651', 'https://gushitong.baidu.com/stock/ab-000651'],
    ['300001', 'https://gushitong.baidu.com/stock/ab-300001'],
    ['430047', 'https://gushitong.baidu.com/stock/ab-430047'],
    ['830799', 'https://gushitong.baidu.com/stock/ab-830799'],
    ['920720', 'https://gushitong.baidu.com/stock/ab-920720'],
  ]) assert.equal(context.quoteUrl(code), url);
});

test('invalid and unknown codes do not produce broken links', () => {
  for (const code of ['123456', '600938x', '60093', '']) {
    assert.equal(context.quoteUrl(code), null);
  }
  assert.equal(context.stockLink('123456', '未知'), '未知');
  assert.match(context.stockLink('000651', '格力电器'),
    /href="https:\/\/gushitong\.baidu\.com\/stock\/ab-000651">格力电器<\/a>/);
});

test('stock links do not trigger the row selection handler', () => {
  const handler = template.match(/tb\.addEventListener\('click',[^\n]+/)[0];
  let onClick;
  const selections = [];
  vm.runInNewContext(handler, {
    tb: { addEventListener: (_, callback) => { onClick = callback; } },
    pick: (...args) => selections.push(args),
  });
  onClick({ target: { closest: selector => selector === 'a' ? {} : { dataset: { r: '1' } } } });
  assert.equal(selections.length, 0);
  onClick({ target: { closest: selector => selector === 'a' ? null : { dataset: { r: '2' } } } });
  assert.deepEqual(selections, [[2, false]]);
});
