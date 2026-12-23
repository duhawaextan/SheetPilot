import { chromium } from 'playwright';
import assert from 'node:assert/strict';

const url = process.env.SHEETPILOT_TEST_URL || 'http://127.0.0.1:18427';
const browser = await chromium.launch({ channel: 'msedge' });
const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('dialog', (dialog) => dialog.accept());
page.setDefaultTimeout(8000);
const button = (name) => page.getByRole('button', { name, exact: true });
async function loadCsv(name, contents, label) {
  await page
    .getByLabel(label, { exact: true })
    .setInputFiles({ name, mimeType: 'text/csv', buffer: Buffer.from(contents) });
  await page.getByText(name, { exact: false }).first().waitFor({ state: 'attached' });
}
try {
  await page.goto(url);
  await page.getByText('2026 级学生信息核查', { exact: true }).waitFor();
  assert.equal(await page.locator('.badge').innerText(), '13');
  await button('分组统计').click();
  assert.equal(await page.locator('.modal tbody tr').count(), 3);
  await button('关闭').click();
  if (process.env.SHEETPILOT_TEST_SCREEN) {
    await page.screenshot({ path: process.env.SHEETPILOT_TEST_SCREEN, fullPage: true });
  }
  await button('下一页').click();
  await button('上一页').click();
  await button('新建核查').click();
  await loadCsv('standard.csv', '学号,姓名,专业\n001,王五,管理\n002,林一,软件', '基础表');
  await loadCsv('submitted.csv', '学生姓名,学生编号,主修方向\n王五,001,艺术', '待核表');
  await button('下一步').click();
  await page.getByLabel('预览工作表').selectOption({ index: 1 });
  await page.getByLabel('映射C').fill('专业');
  await page.getByLabel('映射C').press('Tab');
  assert.equal(await button('开始核查').isEnabled(), true);
  await page.getByPlaceholder(/试试/).fill('按学号核对姓名和专业');
  await button('生成规则').click();
  await page.getByText(/规则已填入/).waitFor();
  await button('开始核查').click();
  await page.getByText('standard核查', { exact: true }).waitFor();
  assert.equal(await page.locator('.badge').innerText(), '2');
  assert.equal(await page.locator('.address').first().innerText(), 'C2');
  await page.locator('textarea').fill('示例备注');
  await button('确认复核并查看下一项').click();
  await button('保存任务').click();
  await button('已保存').waitFor();
  await button('存为模板').click();
  await button('保存模板').click();
  await page.getByText('规则模板已保存').waitFor();
  await button('载入示例').click();
  await page.getByText('2026 级学生信息核查', { exact: true }).waitFor();
  await button('新建核查').click();
  await page.getByLabel('所有表格', { exact: true }).setInputFiles([
    { name: '总名单.csv', mimeType: 'text/csv', buffer: Buffer.from('学号,姓名\n001,王五\n002,林一') },
    { name: '一班.csv', mimeType: 'text/csv', buffer: Buffer.from('学生编号,学生姓名\n001,王五') },
  ]);
  await page.getByText(/已自动分好基础表和待核表/).waitFor();
  await button('下一步').click();
  await button('开始核查').click();
  await page.getByText('总名单核查', { exact: true }).waitFor();
  await button('载入示例').click();
  await page.getByText('2026 级学生信息核查', { exact: true }).waitFor();
  for (const kind of ['Excel', 'Word']) {
    await button('导出结果').click();
    const waiting = page.waitForEvent('download');
    await page.getByRole('button', { name: new RegExp(kind) }).click();
    const file = await waiting;
    assert.equal(await file.failure(), null);
    console.log(file.suggestedFilename());
  }
  await button('历史任务').click();
  await button('打开任务').first().click();
  await page.getByRole('heading', { name: 'standard核查' }).waitFor();
  assert.equal(await page.locator('textarea').inputValue(), '示例备注');
  await button('规则模板').click();
  await button('应用模板').first().click();
  await loadCsv('standard.csv', '学号,姓名,专业\n001,王五,管理', '基础表');
  await loadCsv('next.csv', '学生姓名,学生编号,主修方向\n王五,001,管理', '待核表');
  await button('下一步').click();
  await button('开始核查').click();
  await page.getByText('核查完成，所有记录均一致').waitFor();
  await page.setViewportSize({ width: 390, height: 850 });
  assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log('Browser flow passed');
} finally {
  await browser.close();
}
