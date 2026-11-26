/**
 * Build Windows portable version using electron-builder
 * Usage: npm run build:win:portable
 *
 * Creates a portable executable that doesn't require installation.
 * Includes all bundled resources (Python, Node.js, llama-server).
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const desktop = path.resolve(__dirname, "..");
const pkg = require(path.join(desktop, "package.json"));
const version = pkg.version;

console.log(`Building Comet ${version} Portable for Windows...`);

// Verify resources
const resources = [
  { name: "Python embedded", dir: "python-embed" },
  { name: "Node.js portable", dir: "nodejs-portable" },
  { name: "llama-server", dir: "llama-server" }
];

for (const res of resources) {
  const resPath = path.join(desktop, res.dir);
  if (fs.existsSync(resPath)) {
    console.log(`✓ Found ${res.name}`);
  } else {
    console.log(`⚠ Optional resource not found: ${res.name}`);
  }
}

try {
  console.log("\nRunning electron-builder for portable...");
  execSync(
    `npx electron-builder --win portable --x64 --config electron-builder.yml`,
    { cwd: desktop, stdio: "inherit", env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: "false" } }
  );
  console.log("\n✓ Portable build completed successfully!");

  const distDir = path.join(desktop, "dist");
  if (fs.existsSync(distDir)) {
    const files = fs.readdirSync(distDir).filter(f => f.includes("Portable") || f.endsWith(".exe"));
    console.log("\nGenerated portable files:");
    for (const file of files) {
      const stats = fs.statSync(path.join(distDir, file));
      console.log(`  ${file} (${(stats.size / 1024 / 1024).toFixed(2)} MB)`);
    }
  }
} catch (error) {
  console.error("\n✗ Portable build failed:", error.message);
  process.exit(1);
}