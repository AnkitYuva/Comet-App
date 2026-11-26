/**
 * Complete build script for Comet Windows installer
 * Usage: node scripts/build-all.js [options]
 *
 * Options:
 *   --setup-resources    Download and setup bundled resources first
 *   --installer          Build NSIS installer
 *   --portable           Build portable version
 *   --all                Build everything (default)
 *   --skip-package       Skip electron-packager step (use existing)
 *   --version <ver>      Override version from package.json
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const desktop = path.resolve(__dirname, "..");
const pkg = require(path.join(desktop, "package.json"));

const args = process.argv.slice(2);
const options = {
  setupResources: args.includes("--setup-resources"),
  buildInstaller: args.includes("--installer") || args.includes("--all") || (!args.includes("--portable") && !args.includes("--installer")),
  buildPortable: args.includes("--portable") || args.includes("--all"),
  skipPackage: args.includes("--skip-package"),
  version: args.find(a => a.startsWith("--version="))?.split("=")[1] || pkg.version
};

console.log(`Building Comet ${options.version} for Windows...`);
console.log("================================================================");

async function runCommand(cmd, description, cwd = desktop) {
  console.log(`\n${description}...`);
  try {
    execSync(cmd, { cwd, stdio: "inherit", env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: "false" } });
    console.log(`✓ ${description} completed`);
    return true;
  } catch (error) {
    console.error(`✗ ${description} failed: ${error.message}`);
    return false;
  }
}

async function setupResources() {
  console.log("\n=== Setting up bundled resources ===");
  const setupScript = path.join(desktop, "scripts", "setup-bundled-resources.js");
  if (fs.existsSync(setupScript)) {
    return await runCommand(`node "${setupScript}"`, "Download and extract bundled resources");
  } else {
    console.log("Setup script not found, skipping...");
    return true;
  }
}

async function packageApp() {
  if (options.skipPackage) {
    console.log("\n=== Skipping electron-packager (--skip-package) ===");
    return true;
  }

  console.log("\n=== Packaging Electron app ===");
  return await runCommand("npm run package", "Package Electron app with electron-packager");
}

async function buildInstaller() {
  console.log("\n=== Building NSIS Installer ===");
  return await runCommand("npm run build:win:nsis", "Build NSIS installer with electron-builder");
}

async function buildPortable() {
  console.log("\n=== Building Portable Version ===");
  return await runCommand("npm run build:win:portable", "Build portable version with electron-builder");
}

async function main() {
  const startTime = Date.now();
  let success = true;

  if (options.setupResources) {
    success = await setupResources() && success;
  }

  success = await packageApp() && success;

  if (options.buildInstaller) {
    success = await buildInstaller() && success;
  }

  if (options.buildPortable) {
    success = await buildPortable() && success;
  }

  const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);

  console.log("\n================================================================");
  if (success) {
    console.log(`✓ All builds completed successfully in ${elapsed}s!`);

    // List output files
    const distDir = path.join(desktop, "dist");
    if (fs.existsSync(distDir)) {
      const files = fs.readdirSync(distDir);
      console.log("\nGenerated files in dist/:");
      for (const file of files.sort()) {
        const stats = fs.statSync(path.join(distDir, file));
        const ext = path.extname(file);
        if (ext === ".exe" || ext === ".zip" || ext === ".dmg" || ext === ".AppImage") {
          console.log(`  ${file} (${(stats.size / 1024 / 1024).toFixed(2)} MB)`);
        }
      }
    }
  } else {
    console.log("✗ Some builds failed");
    process.exit(1);
  }
}

main().catch(error => {
  console.error("Build failed:", error);
  process.exit(1);
});