/**
 * Build Windows installer using electron-builder
 * Usage: npm run build:win
 *
 * This script:
 * 1. Packages the Electron app
 * 2. Bundles Python embedded, Node.js portable, llama-server
 * 3. Creates NSIS installer and portable version
 * 4. Handles code signing (placeholder for production)
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const desktop = path.resolve(__dirname, "..");
const root = path.resolve(desktop, "..");
const pkg = require(path.join(desktop, "package.json"));
const version = pkg.version;

console.log(`Building Comet ${version} for Windows...`);

// Step 1: Verify required resources exist
const resources = [
  { name: "Python embedded", dir: "python-embed", required: true },
  { name: "Node.js portable", dir: "nodejs-portable", required: false },
  { name: "llama-server", dir: "llama-server", required: false }
];

for (const res of resources) {
  const resPath = path.join(desktop, res.dir);
  if (fs.existsSync(resPath)) {
    console.log(`✓ Found ${res.name} at ${resPath}`);
  } else if (res.required) {
    console.error(`✗ Required resource missing: ${res.name} (expected at ${resPath})`);
    console.error("  Download python-3.11-embed-amd64.zip from python.org and extract to python-embed/");
    process.exit(1);
  } else {
    console.log(`⚠ Optional resource not found: ${res.name} (will skip)`);
  }
}

// Step 2: Run electron-builder
const buildTargets = process.argv.slice(2).length > 0 ? process.argv.slice(2) : ["--win", "--x64"];

try {
  console.log("\nRunning electron-builder...");
  execSync(
    `npx electron-builder ${buildTargets.join(" ")} --config electron-builder.yml`,
    { cwd: desktop, stdio: "inherit", env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: "false" } }
  );
  console.log("\n✓ Build completed successfully!");

  // List generated files
  const distDir = path.join(desktop, "dist");
  if (fs.existsSync(distDir)) {
    const files = fs.readdirSync(distDir);
    console.log("\nGenerated files:");
    for (const file of files) {
      const stats = fs.statSync(path.join(distDir, file));
      console.log(`  ${file} (${(stats.size / 1024 / 1024).toFixed(2)} MB)`);
    }
  }
} catch (error) {
  console.error("\n✗ Build failed:", error.message);
  process.exit(1);
}