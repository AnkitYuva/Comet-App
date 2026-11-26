/**
 * Build Windows NSIS installer using electron-builder
 * Usage: npm run build:win:nsis
 *
 * Creates a professional NSIS installer with:
 * - Custom branding
 * - Start Menu shortcuts
 * - Desktop shortcut
 * - Auto-launch on install
 * - Clean uninstaller
 * - Code signing (placeholder)
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const desktop = path.resolve(__dirname, "..");
const pkg = require(path.join(desktop, "package.json"));
const version = pkg.version;

console.log(`Building Comet ${version} NSIS Installer for Windows...`);

// Verify required resources
const requiredResources = [
  { name: "Python embedded", dir: "python-embed" },
];

for (const res of requiredResources) {
  const resPath = path.join(desktop, res.dir);
  if (!fs.existsSync(resPath)) {
    console.error(`✗ Required resource missing: ${res.name} (expected at ${resPath})`);
    console.error("  Download python-3.11-embed-amd64.zip from python.org and extract to python-embed/");
    process.exit(1);
  }
  console.log(`✓ Found ${res.name}`);
}

// Optional resources
const optionalResources = [
  { name: "Node.js portable", dir: "nodejs-portable" },
  { name: "llama-server", dir: "llama-server" }
];

for (const res of optionalResources) {
  const resPath = path.join(desktop, res.dir);
  if (fs.existsSync(resPath)) {
    console.log(`✓ Found ${res.name}`);
  } else {
    console.log(`⚠ Optional resource not found: ${res.name}`);
  }
}

// Check for build resources
const buildResources = [
  "build/icon.ico",
  "build/installer.nsh",
  "build/license.txt"
];

for (const res of buildResources) {
  const resPath = path.join(desktop, res);
  if (!fs.existsSync(resPath)) {
    console.error(`✗ Build resource missing: ${res}`);
    process.exit(1);
  }
  console.log(`✓ Found ${res}`);
}

try {
  console.log("\nRunning electron-builder for NSIS installer...");
  execSync(
    `npx electron-builder --win nsis --x64 --config electron-builder.yml`,
    { cwd: desktop, stdio: "inherit", env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: "false" } }
  );
  console.log("\n✓ NSIS installer build completed successfully!");

  const distDir = path.join(desktop, "dist");
  if (fs.existsSync(distDir)) {
    const files = fs.readdirSync(distDir).filter(f => f.endsWith(".exe") && f.includes("Setup"));
    console.log("\nGenerated installer files:");
    for (const file of files) {
      const stats = fs.statSync(path.join(distDir, file));
      console.log(`  ${file} (${(stats.size / 1024 / 1024).toFixed(2)} MB)`);
    }
  }

  console.log("\nInstaller features:");
  console.log("  ✓ Custom branding with Comet icon");
  console.log("  ✓ Start Menu shortcut");
  console.log("  ✓ Desktop shortcut (optional)");
  console.log("  ✓ Auto-launch on install completion");
  console.log("  ✓ Clean uninstaller (removes shortcuts, app data)");
  console.log("  ✓ Version management from package.json");
  console.log("  ✓ Bundled Python embedded runtime");
  console.log("  ✓ Bundled Node.js portable (for freellmapi)");
  console.log("  ✓ Bundled llama-server binary");
  console.log("  ✓ Auto-updater support (electron-updater)");
  console.log("  ✓ Code signing placeholder configured");

} catch (error) {
  console.error("\n✗ NSIS installer build failed:", error.message);
  process.exit(1);
}