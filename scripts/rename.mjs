#!/usr/bin/env node
/**
 * Rename the app everywhere in one pass.
 *
 * The scaffold ships with a deliberately neutral placeholder:
 *   package name  groundwater
 *   app label     المياه الجوفية
 *   appId         com.groundwater.app
 *
 * Usage:
 *   node scripts/rename.mjs --name mawrid --name-ar مورد [--app-id com.mawrid.app]
 *
 * Every rule is anchored to the field it changes (a JSON key, a TS option, an XML element),
 * never to the bare word, so Arabic or English prose that happens to mention groundwater is
 * left alone. The script prints every file it touched.
 */
import {
  readdirSync,
  readFileSync,
  writeFileSync,
  mkdirSync,
  renameSync,
  rmdirSync,
  existsSync,
} from 'node:fs';
import { join, dirname, relative } from 'node:path';

const PLACEHOLDER_LATIN = 'groundwater';
const PLACEHOLDER_AR = 'المياه الجوفية';
const PLACEHOLDER_APP_ID = 'com.groundwater.app';

const argv = process.argv.slice(2);
const flag = (name) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 ? argv[i + 1] : undefined;
};

const latin = flag('name');
const arabic = flag('name-ar');
const appId =
  flag('app-id') ??
  (latin ? `com.${latin.toLowerCase().replace(/[^a-z0-9]/g, '')}.app` : undefined);

if (!latin || !arabic || !appId) {
  console.error(
    'usage: node scripts/rename.mjs --name <latin> --name-ar <arabic> [--app-id com.x.y]',
  );
  process.exit(1);
}
if (!/^[a-z][a-z0-9-]*$/.test(latin)) {
  console.error(`--name must be lowercase letters, digits or dashes: got "${latin}"`);
  process.exit(1);
}
if (!/^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/.test(appId)) {
  console.error(`--app-id must look like com.example.app: got "${appId}"`);
  process.exit(1);
}

const ROOT = process.cwd();
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** [file, pattern, replacement] — each pattern is anchored to its field. */
const RULES = [
  ['package.json', new RegExp(`"name": "${esc(PLACEHOLDER_LATIN)}"`), `"name": "${latin}"`],
  [
    'package-lock.json',
    new RegExp(`"name": "${esc(PLACEHOLDER_LATIN)}"`, 'g'),
    `"name": "${latin}"`,
  ],
  ['capacitor.config.ts', new RegExp(`appId: '[^']*'`), `appId: '${appId}'`],
  ['capacitor.config.ts', new RegExp(`appName: '[^']*'`), `appName: '${arabic}'`],
  ['vite.config.ts', /^(\s*)name: '[^']*',$/m, `$1name: '${arabic}',`],
  ['vite.config.ts', /^(\s*)short_name: '[^']*',$/m, `$1short_name: '${arabic}',`],
  ['index.html', /<title>[^<]*<\/title>/, `<title>${arabic}</title>`],
  ['index.html', /(<meta name="apple-mobile-web-app-title" content=")[^"]*(")/, `$1${arabic}$2`],
  ['public/favicon.svg', /aria-label="[^"]*"/, `aria-label="${arabic}"`],
  ['src/i18n/ar.ts', /appName: '[^']*',/, `appName: '${arabic}',`],
  ['README.md', new RegExp(`^# ${esc(PLACEHOLDER_AR)}`, 'm'), `# ${arabic}`],
  ['docs/ARCHITECTURE.md', new RegExp(`^# ${esc(PLACEHOLDER_AR)}`, 'm'), `# ${arabic}`],
  ['issues/phase-1.md', new RegExp(`^# ${esc(PLACEHOLDER_AR)}`, 'm'), `# ${arabic}`],
  [
    'android/app/src/main/res/values/strings.xml',
    /<string name="(app_name|title_activity_main|package_name)">[^<]*<\/string>/g,
    `<string name="$1">${arabic}</string>`,
  ],
  ['android/app/build.gradle', /namespace\s*=\s*"[^"]*"/, `namespace = "${appId}"`],
  ['android/app/build.gradle', /applicationId\s+"[^"]*"/, `applicationId "${appId}"`],
];

const touched = [];

for (const [file, pattern, replacement] of RULES) {
  const full = join(ROOT, file);
  if (!existsSync(full)) continue;
  const text = readFileSync(full, 'utf8');
  const next = text.replace(pattern, replacement);
  if (next !== text) {
    writeFileSync(full, next);
    touched.push(file);
  }
}

// Move the Android Java package directory to match the new appId.
const javaRoot = join(ROOT, 'android/app/src/main/java');
const oldPkgDir = join(javaRoot, ...PLACEHOLDER_APP_ID.split('.'));
if (existsSync(oldPkgDir)) {
  const newPkgDir = join(javaRoot, ...appId.split('.'));
  mkdirSync(newPkgDir, { recursive: true });
  for (const file of readdirSync(oldPkgDir)) {
    renameSync(join(oldPkgDir, file), join(newPkgDir, file));
  }
  let dir = oldPkgDir;
  while (
    dir.startsWith(javaRoot) &&
    dir !== javaRoot &&
    existsSync(dir) &&
    readdirSync(dir).length === 0
  ) {
    const parent = dirname(dir);
    rmdirSync(dir);
    dir = parent;
  }
  touched.push(
    `android/app/src/main/java/${appId.split('.').join('/')}/ (package directory moved)`,
  );
}

console.log(`Renamed to: ${arabic} / ${latin} / ${appId}`);
console.log(`Files touched (${touched.length}):`);
for (const file of [...new Set(touched)].sort()) console.log(`  ${file}`);
if (touched.length === 0) console.log('  (nothing matched; the name may already be set)');
