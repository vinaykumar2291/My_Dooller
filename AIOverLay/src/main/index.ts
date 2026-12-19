import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Read package.json for app info
const packageJson = JSON.parse(fs.readFileSync(path.join(__dirname, '../package.json'), 'utf8'));

console.log('🔥 AIOverLay Starting...');
console.log(`App: ${packageJson.productName || packageJson.name}`);
console.log(`Version: ${packageJson.version}`);
console.log(`Electron: v${process.versions.electron}`);
console.log(`Node: v${process.versions.node}`);
console.log(`Chromium: v${process.versions.chrome}`);

// Set up quick-path to backend
const backendDir = path.join(__dirname, '..', 'backend');
if (!fs.existsSync(backendDir)) {
  console.error('❌ Backend directory not found at:', backendDir);
  process.exit(1);
}

// Verify electron-builder resources
const resourcesDir = path.join(__dirname, '..', 'resources');
if (!fs.existsSync(resourcesDir)) {
  fs.mkdirSync(resourcesDir, { recursive: true });
}

console.log('✅ All checks passed - AIOverLay is ready to launch.');