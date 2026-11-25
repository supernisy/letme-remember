// 多选（T1）浏览器验收：只读断言，不发任何写请求
// 用法：先起服务 LMR_DATA_DIR=<临时目录> python mem.py gui --port 8791
//      再 node scripts/verify_multi_select.mjs
import { createRequire } from 'module';
const require = createRequire('file:///C:/Users/super/.workbuddy/binaries/node/workspace/');
const { chromium } = require('playwright');

const BASE = process.env.VERIFY_BASE || 'http://127.0.0.1:8791';
const PAGE_SIZE = 20;

const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '   [' + detail + ']' : ''}`);
}

const browser = await chromium.launch();
const page = await browser.newPage();

// 记录任何非 GET 的 /api 请求，用于证明本能力不写数据
const writes = [];
page.on('request', (r) => {
  if (r.url().includes('/api/') && r.method() !== 'GET') writes.push(`${r.method()} ${r.url()}`);
});

await page.goto(`${BASE}/#/browse`, { waitUntil: 'networkidle' });
await page.waitForSelector('.mem', { timeout: 20000 });

// 1 复选框数量 = 当前页条目数
const rows = await page.locator('.mem').count();
const boxes = await page.locator('.mem input.pick').count();
check('复选框数量等于当前页条目数', boxes === rows && rows === PAGE_SIZE, `rows=${rows} boxes=${boxes}`);

// 1b 复选框与条目按钮不重叠（排版未被打乱）
const box = await page.locator('.mem input.pick').nth(0).boundingBox();
const mainBox = await page.locator('.mem .mem-main').nth(0).boundingBox();
const rowBox = await page.locator('.mem .mem-row').nth(0).boundingBox();
check(
  '复选框与条目文字不重叠、行高正常',
  !!box && !!mainBox && !!rowBox && box.x + box.width <= mainBox.x + 1 && rowBox.height > 10 && rowBox.height < 60,
  `pick右缘=${box ? Math.round(box.x + box.width) : '?'} main左缘=${mainBox ? Math.round(mainBox.x) : '?'} 行高=${rowBox ? Math.round(rowBox.height) : '?'}`,
);

// 1c 点条目仍能打开详情（复选框没有挡住点击）
await page.locator('.mem .mem-main').nth(2).click();
await page.waitForSelector('.drawer', { timeout: 8000 }).catch(() => {});
const drawerOpen = await page.locator('.drawer').count();
const selAfterClick = await page.locator('.selcount').count();
check('点击条目仍打开详情且不产生选中', drawerOpen === 1 && selAfterClick === 0, `抽屉=${drawerOpen} 计数标签=${selAfterClick}`);
if (drawerOpen) await page.locator('.drawer .close').click();


// 2 勾选 2 条 → 已选中 2 条
const picks = page.locator('.mem input.pick');
await picks.nth(0).check();
await picks.nth(1).check();
await page.waitForTimeout(250);
const c2 = (await page.locator('.selcount').textContent().catch(() => '')) || '';
check('勾选 2 条显示「已选中 2 条」', c2.includes('已选中 2 条'), c2.trim() || '未出现计数标签');

// 3 全选本页 → 20；取消全选 → 标签消失
await page.getByRole('button', { name: '全选本页' }).click();
await page.waitForTimeout(250);
const c20 = (await page.locator('.selcount').textContent().catch(() => '')) || '';
const allChecked = await page.locator('.mem input.pick:checked').count();
check('全选本页后计数为 20 且本页全选中', c20.includes('已选中 20 条') && allChecked === PAGE_SIZE, `${c20.trim()} checked=${allChecked}`);

await page.getByRole('button', { name: '取消全选' }).click();
await page.waitForTimeout(250);
const gone = await page.locator('.selcount').count();
check('取消全选后计数标签消失', gone === 0, `selcount 元素数=${gone}`);

// 4 勾 2 条 → 翻到第 2 页计数仍 2 → 翻回首页仍选中
await picks.nth(0).check();
await picks.nth(1).check();
const firstRowName = ((await page.locator('.mem .tname').nth(0).textContent()) || '').trim();
await page.getByRole('button', { name: '下一页' }).click();
await page.waitForTimeout(700);
const cAfterNext = (await page.locator('.selcount').textContent().catch(() => '')) || '';
const page2Rows = await page.locator('.mem').count();
await page.getByRole('button', { name: '上一页' }).click();
await page.waitForTimeout(700);
const firstChecked = await page.locator('.mem input.pick').nth(0).isChecked();
check(
  '翻页后计数不回退、返回首页仍保持选中',
  cAfterNext.includes('已选中 2 条') && firstChecked,
  `第2页条目=${page2Rows} 第2页计数=${cAfterNext.trim()} 回首页首条选中=${firstChecked} 名=${firstRowName}`,
);

// 5 改类型过滤 → 计数保留 → 切回 → 选中态恢复
await page.selectOption('select[aria-label="按类型过滤"]', 'procedural');
await page.waitForTimeout(900);
const emptyText = ((await page.locator('.state').first().textContent().catch(() => '')) || '').trim();
const cFiltered = (await page.locator('.selcount').textContent().catch(() => '')) || '';
await page.selectOption('select[aria-label="按类型过滤"]', '');
await page.waitForTimeout(900);
await page.waitForSelector('.mem input.pick');
const restored = await page.locator('.mem input.pick').nth(0).isChecked();
check(
  '改过滤条件后计数保留、切回后选中态恢复',
  cFiltered.includes('已选中 2 条') && restored,
  `过滤空结果提示=${emptyText || '无'} 过滤时计数=${cFiltered.trim()} 切回后选中=${restored}`,
);

// 6 全程无写请求
check('全程无任何非 GET 的 /api 请求', writes.length === 0, writes.join(' | ') || '无');

await browser.close();

const failed = results.filter((r) => !r.ok).length;
console.log(`\n汇总: ${results.length - failed}/${results.length} 通过`);
process.exit(failed ? 1 : 0);
