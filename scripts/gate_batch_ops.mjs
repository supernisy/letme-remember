// 门禁（独立验收）：记忆浏览页批量归档
// 自包含：自己构建前端 → 造临时数据 → 起服务 → 浏览器断言 → 清理
// 只用退出码说话：全绿 0，任一失败 1。
// 注意：不读、不写真实记忆目录；临时数据走 C:/temp/lmr-gate-*，跑完删除。
import { createRequire } from 'node:module';
import { spawn, spawnSync } from 'node:child_process';
import { rmSync, readdirSync, existsSync } from 'node:fs';
import path from 'node:path';

const require = createRequire('file:///C:/Users/super/.workbuddy/binaries/node/workspace/');
const { chromium } = require('playwright');

const REPO = 'C:/letme-remember';
const PORT = 8796;
const BASE = `http://127.0.0.1:${PORT}`;
const TMP = `C:/temp/lmr-gate-${Date.now()}`;
const N_DATA = 21; // 每页 20 条，必须 >20 才能测翻页

const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '   [' + detail + ']' : ''}`);
  return ok;
}
function say(msg) {
  console.log(`\n—— ${msg} ——`);
}

let server = null;
let browser = null;

function python(args, timeout = 300000) {
  return spawnSync('python', args, { cwd: REPO, encoding: 'utf8', timeout });
}

async function waitServer(timeoutMs = 40000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    try {
      const r = await fetch(`${BASE}/api/status`);
      if (r.ok) return true;
    } catch {
      /* 还没起来 */
    }
    await new Promise((r) => setTimeout(r, 400));
  }
  return false;
}

async function run() {
  // 1 构建前端：确保测的是最新源码，而不是旧的 dist
  say('构建前端');
  const build = spawnSync('npx', ['vite', 'build'], {
    cwd: path.join(REPO, 'gui'),
    encoding: 'utf8',
    shell: true,
    timeout: 300000,
  });
  if (!check('前端构建通过（npx vite build）', build.status === 0, build.status === 0 ? '' : (build.stderr || '').slice(-300))) {
    return;
  }

  // 2 临时数据目录：init + 21 条
  say('准备临时数据');
  const init = python(['mem.py', 'init', '--data-dir', TMP]);
  if (!check('临时数据目录初始化', init.status === 0, (init.stderr || '').slice(-200))) return;

  const py = [
    'from lmr import config, store',
    `p=config.Paths(config.resolve_data_dir(r'${TMP}'))`,
    's=config.settings_for(p.root)',
    `[store.record(p,s,dict(name='测试%02d'%i,abstract='摘要%02d'%i,type='semantic',conclusion='结论%02d'%i,reason='理由%02d'%i,author='dev')) for i in range(1,${N_DATA + 1})]`,
    "print('ok')",
  ].join('; ');
  const made = python(['-c', py]);
  if (!check(`造 ${N_DATA} 条临时记忆`, made.status === 0, (made.stderr || '').slice(-300))) return;

  // 3 起服务（必须用环境变量，--data-dir 对 gui 子命令无效）
  say('启动服务');
  server = spawn('python', ['mem.py', 'gui', '--port', String(PORT)], {
    cwd: REPO,
    env: { ...process.env, LMR_DATA_DIR: TMP },
    stdio: 'ignore',
  });
  if (!check('服务启动（LMR_DATA_DIR 指向临时目录）', await waitServer(), BASE)) return;

  const total = await (await fetch(`${BASE}/api/memories?limit=1`)).json();
  if (!check('服务读到的是临时数据（不是真实记忆）', total.total === N_DATA + 1, `total=${total.total} 期望=${N_DATA + 1}`)) return;

  // 4 浏览器断言
  say('浏览器断言');
  browser = await chromium.launch();
  const page = await browser.newPage();

  let posts = 0;
  page.on('request', (r) => {
    if (r.method() !== 'GET' && r.url().includes('/api/batch/archive')) posts++;
  });

  await page.goto(`${BASE}/#/browse`, { waitUntil: 'networkidle' });
  await page.waitForSelector('.mem', { timeout: 20000 });

  // 4.1 多选回归（T1 能力不能被破坏）
  const picks = page.locator('.mem input.pick');
  const pickCount = await picks.count();
  if (!check('复选框就绪', pickCount === 20, `boxes=${pickCount}`)) return;

  await picks.nth(0).check();
  await picks.nth(1).check();
  await page.waitForTimeout(300);
  const names = [];
  for (const i of [0, 1]) names.push(((await page.locator('.mem .tname').nth(i).textContent()) || '').trim());
  check('勾选 2 条显示「已选中 2 条」', (await page.getByText('已选中 2 条').count()) > 0, names.join(' / '));

  // 4.2 操作栏
  const opBtn = page.getByRole('button', { name: /执行批量操作/ });
  if (!check('出现「执行批量操作」按钮', (await opBtn.count()) > 0)) return;

  // 4.3 先确认、后请求
  await opBtn.first().click();
  await page.waitForTimeout(600);
  const bodyAfterClick = await page.locator('body').innerText();
  check('点击后未直接发请求（必须先确认）', posts === 0, `POST=${posts}`);
  check(
    '确认区写明归档会打快照',
    /归档/.test(bodyAfterClick) && /快照|备份/.test(bodyAfterClick),
    (bodyAfterClick.match(/[^\n]*(快照|备份)[^\n]*/) || [''])[0].slice(0, 60),
  );

  // 4.4 确认执行
  // 不靠固定等待：临时目录第一次归档要加载索引，冷启动可能十几秒；
  // 固定 6 秒会把「慢」误判成「错」。
  const okBtn = page.getByRole('button', { name: /确认|确定|立即归档/ });
  if (!check('确认区有确认按钮', (await okBtn.count()) > 0)) return;
  const waitResp = page.waitForResponse(
    (r) => r.request().method() === 'POST' && r.url().includes('/api/batch/archive'),
    { timeout: 90000 },
  );
  await okBtn.first().click();
  let respJson = null;
  try {
    const resp = await waitResp;
    respJson = await resp.json().catch(() => null);
    check('归档接口返回 200', resp.status() === 200, `status=${resp.status()}`);
  } catch {
    check('归档接口返回 200', false, '等待响应超时（90s）');
  }
  check('确认后只发 1 次批量归档请求', posts === 1, `POST=${posts}`);
  if (respJson) {
    check('接口报告归档 2 条、失败 0 条', respJson.archived === 2 && respJson.failed === 0,
      `archived=${respJson.archived} failed=${respJson.failed}`);
  }

  // 4.5 汇总（轮询等渲染，最多 15 秒）
  let bodyAfterRun = '';
  let summaryLine = '';
  for (let i = 0; i < 30; i++) {
    bodyAfterRun = await page.locator('body').innerText();
    summaryLine = (bodyAfterRun.match(/[^\n]*成功\s*2\s*条[^\n]*/) || [''])[0];
    if (summaryLine) break;
    await page.waitForTimeout(500);
  }
  check('汇总显示「成功 2 条」', summaryLine.length > 0, summaryLine.slice(0, 80));
  check('汇总给出快照文件路径', /\.tar/.test(bodyAfterRun), (bodyAfterRun.match(/[^\n]*\.tar[^\n]*/) || [''])[0].slice(0, 100));

  // 4.6 归档生效：列表不再出现、文件进 archive/（同样轮询，最多 10 秒）
  const archiveDir = path.join(TMP, 'archive');
  let archivedFiles = [];
  for (let i = 0; i < 20; i++) {
    archivedFiles = existsSync(archiveDir) ? readdirSync(archiveDir).filter((f) => f.endsWith('.md')) : [];
    if (archivedFiles.length >= 2) break;
    await page.waitForTimeout(500);
  }
  let gone = false;
  for (let i = 0; i < 20; i++) {
    const listText = await page.locator('.mem-list').innerText().catch(() => '');
    gone = names.every((n) => n && !listText.includes(n));
    if (gone) break;
    await page.waitForTimeout(500);
  }
  check('归档后两条不再出现在默认列表', gone, `被归档：${names.join(' / ')}`);
  check('archive/ 下多出 2 个文件', archivedFiles.length === 2, `archive=${archivedFiles.length}`);

  const backupDir = path.join(TMP, 'staging', 'backups');
  const tars = existsSync(backupDir) ? readdirSync(backupDir).filter((f) => f.endsWith('.tar')) : [];
  check('staging/backups 下存在 tar 快照', tars.length >= 1, tars.join(', ').slice(0, 80));
}

try {
  await run();
} catch (e) {
  check('门禁执行未抛异常', false, String(e && e.message ? e.message : e).slice(0, 200));
} finally {
  if (browser) await browser.close().catch(() => {});
  if (server) {
    server.kill();
    await new Promise((r) => setTimeout(r, 600));
  }
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n汇总: ${results.length - failed}/${results.length} 通过`);
  if (failed === 0) {
    // 清理是副作用，不参与判定。批量删除在部分环境会被安全策略拦下，
    // 那种情况下只提示路径，退出码仍由断言决定。
    try {
      rmSync(TMP, { recursive: true, force: true });
      console.log(`临时数据已清理: ${TMP}`);
    } catch (e) {
      console.log(`临时数据未能自动清理（不影响判定，可手工删）: ${TMP}`);
      console.log(`  原因: ${String(e && e.message ? e.message : e).split('\n')[0].slice(0, 160)}`);
    }
  } else {
    console.log(`临时数据保留供排查: ${TMP}`);
  }
  process.exit(failed === 0 ? 0 : 1);
}
