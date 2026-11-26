/**
 * Download and setup bundled resources for Windows installer
 * Usage: node scripts/setup-bundled-resources.js
 *
 * Downloads:
 * - Python 3.11 embedded (python-3.11-embed-amd64.zip)
 * - Node.js 20 LTS portable (node-v20.x.x-win-x64.zip)
 * - llama-server prebuilt binary for Windows
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const https = require("https");
const { extract } = require("tar");
const AdmZip = require("adm-zip");

const desktop = path.resolve(__dirname, "..");

const RESOURCES = {
  python: {
    name: "Python 3.11 Embedded",
    version: "3.11.9",
    url: "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip",
    targetDir: "python-embed",
    archive: "python-3.11.9-embed-amd64.zip",
    extract: true
  },
  nodejs: {
    name: "Node.js 20 LTS Portable",
    version: "20.18.0",
    url: "https://nodejs.org/dist/v20.18.0/node-v20.18.0-win-x64.zip",
    targetDir: "nodejs-portable",
    archive: "node-v20.18.0-win-x64.zip",
    extract: true,
    rename: "nodejs-portable"  // extracted folder name
  },
  llamaServer: {
    name: "llama-server",
    version: "b4424",  // latest release tag
    url: "https://github.com/ggerganov/llama.cpp/releases/download/b4424/llama-b4424-win64.zip",
    targetDir: "llama-server",
    archive: "llama-b4424-win64.zip",
    extract: true,
    filter: (entry) => entry.entryName.includes("llama-server") || entry.entryName.includes("llama-cli")
  }
};

async function downloadFile(url, destPath) {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(destPath);
    console.log(`Downloading ${url}...`);

    https.get(url, (response) => {
      if (response.statusCode === 302 || response.statusCode === 301) {
        // Follow redirect
        downloadFile(response.headers.location, destPath).then(resolve).catch(reject);
        return;
      }

      if (response.statusCode !== 200) {
        reject(new Error(`Failed to download: ${response.statusCode} ${response.statusMessage}`));
        return;
      }

      const totalSize = parseInt(response.headers["content-length"] || "0", 10);
      let downloaded = 0;

      response.on("data", (chunk) => {
        downloaded += chunk.length;
        if (totalSize > 0) {
          const percent = ((downloaded / totalSize) * 100).toFixed(1);
          process.stdout.write(`\r  Progress: ${percent}% (${(downloaded / 1024 / 1024).toFixed(1)} MB / ${(totalSize / 1024 / 1024).toFixed(1)} MB)`);
        }
      });

      response.pipe(file);

      file.on("finish", () => {
        file.close();
        console.log("\n  Download complete!");
        resolve();
      });

      file.on("error", (err) => {
        fs.unlink(destPath, () => {});
        reject(err);
      });
    }).on("error", reject);
  });
}

function extractZip(archivePath, targetDir, options = {}) {
  console.log(`Extracting ${archivePath} to ${targetDir}...`);

  const zip = new AdmZip(archivePath);
  const entries = zip.getEntries();

  // Create target directory
  fs.mkdirSync(targetDir, { recursive: true });

  for (const entry of entries) {
    if (entry.isDirectory) continue;

    // Apply filter if provided
    if (options.filter && !options.filter(entry)) continue;

    // Determine output path
    let outputPath = entry.entryName;

    // Handle rename option (strip top-level folder)
    if (options.rename) {
      const parts = entry.entryName.split("/");
      if (parts.length > 1) {
        outputPath = parts.slice(1).join("/");
      }
    }

    const fullOutputPath = path.join(targetDir, outputPath);
    const dir = path.dirname(fullOutputPath);

    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(fullOutputPath, entry.getData());
  }

  console.log(`  Extracted ${entries.length} files`);
}

async function setupResource(key) {
  const resource = RESOURCES[key];
  const targetDir = path.join(desktop, resource.targetDir);
  const archivePath = path.join(desktop, resource.archive);

  console.log(`\n=== Setting up ${resource.name} ===`);

  // Check if already exists
  if (fs.existsSync(targetDir) && fs.readdirSync(targetDir).length > 0) {
    console.log(`✓ ${resource.name} already exists at ${targetDir}`);
    return;
  }

  // Download if archive doesn't exist
  if (!fs.existsSync(archivePath)) {
    try {
      await downloadFile(resource.url, archivePath);
    } catch (error) {
      console.error(`✗ Failed to download ${resource.name}: ${error.message}`);
      console.log(`  Manual download: ${resource.url}`);
      console.log(`  Extract to: ${targetDir}`);
      return;
    }
  } else {
    console.log(`✓ Archive already downloaded: ${resource.archive}`);
  }

  // Extract
  if (resource.extract) {
    try {
      extractZip(archivePath, targetDir, {
        rename: resource.rename,
        filter: resource.filter
      });
      console.log(`✓ ${resource.name} ready at ${targetDir}`);
    } catch (error) {
      console.error(`✗ Failed to extract ${resource.name}: ${error.message}`);
    }
  }

  // Clean up archive to save space (optional)
  // fs.unlinkSync(archivePath);
}

async function main() {
  console.log("Setting up bundled resources for Comet Windows installer...");
  console.log("================================================================");

  // Check for required tools
  try {
    execSync("npm list adm-zip", { cwd: desktop, stdio: "ignore" });
  } catch {
    console.log("Installing adm-zip for ZIP extraction...");
    execSync("npm install adm-zip --save-dev", { cwd: desktop, stdio: "inherit" });
  }

  // Setup each resource
  await setupResource("python");
  await setupResource("nodejs");
  await setupResource("llamaServer");

  console.log("\n================================================================");
  console.log("Resource setup complete!");
  console.log("\nNext steps:");
  console.log("  1. Run 'npm run build:win' to build the installer");
  console.log("  2. Run 'npm run build:win:portable' for portable version");
  console.log("  3. Run 'npm run build:win:nsis' for NSIS installer only");

  // Show sizes
  console.log("\nResource sizes:");
  for (const key of Object.keys(RESOURCES)) {
    const resource = RESOURCES[key];
    const targetDir = path.join(desktop, resource.targetDir);
    if (fs.existsSync(targetDir)) {
      const stats = getDirSize(targetDir);
      console.log(`  ${resource.name}: ${(stats / 1024 / 1024).toFixed(1)} MB`);
    }
  }
}

function getDirSize(dir) {
  let size = 0;
  try {
    const entries = fs.readdirSync(dir, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        size += getDirSize(fullPath);
      } else if (entry.isFile()) {
        size += fs.statSync(fullPath).size;
      }
    }
  } catch (e) {}
  return size;
}

main().catch(console.error);