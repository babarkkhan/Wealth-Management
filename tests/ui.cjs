const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
for (const file of fs.readdirSync('maal/static').filter(name => name.endsWith('.js'))) {
  execFileSync(process.execPath, ['--check', 'maal/static/' + file], {stdio:'inherit'});
}
for (const file of ['browser_startup','sale_planner','report_attention','plan_lines']) {
  execFileSync(process.execPath, ['tests/' + file + '.cjs'], {stdio:'inherit'});
}
