// Build the web bundle and copy it into the Android project.
// `npm run build:android` is what the APK build calls; it does not run Gradle itself.
import { execFileSync } from 'node:child_process';

const run = (cmd, args) => execFileSync(cmd, args, { stdio: 'inherit' });

run('npx', ['vite', 'build']);
run('npx', ['cap', 'sync', 'android']);
