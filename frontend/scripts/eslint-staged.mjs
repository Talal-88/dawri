// Used by pre-commit: runs ESLint from the frontend folder on the staged files.
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const files = process.argv.slice(2).map((file) => path.relative(frontendDir, path.resolve(file)));

if (files.length === 0) {
  process.exit(0);
}

const eslintBin = path.join(frontendDir, 'node_modules', 'eslint', 'bin', 'eslint.js');
const result = spawnSync(process.execPath, [eslintBin, '--max-warnings=0', ...files], {
  cwd: frontendDir,
  stdio: 'inherit',
});
process.exit(result.status ?? 1);
