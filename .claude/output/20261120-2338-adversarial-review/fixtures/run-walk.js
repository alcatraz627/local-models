async (page) => {
  const walk = '/Users/alcatraz627/Code/local-models/.claude/output/20261120-2338-adversarial-review/fixtures/ui_walk.copy.js';
  await page.setViewportSize({width: 1440, height: 1000});
  await page.goto('http://127.0.0.1:6282/');
  await page.evaluate(() => localStorage.clear());
  await page.goto('http://127.0.0.1:6282/');
  await page.waitForTimeout(800);
  await page.addScriptTag({path: walk});
  const r1 = await page.evaluate(() => window.__walk(1));
  await page.reload();
  await page.waitForTimeout(800);
  await page.addScriptTag({path: walk});
  const r2 = await page.evaluate(() => window.__walk(2));
  const all = (r1 + '\n' + r2).split('\n');
  return 'ok=' + all.filter(l => l.startsWith('ok')).length + ' fail=' + all.filter(l => l.startsWith('FAIL')).length + '\n' + all.filter(l => l.startsWith('FAIL')).join('\n');
}
