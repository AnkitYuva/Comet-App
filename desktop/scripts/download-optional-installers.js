/**
 * Download optional installers (Ollama, LM Studio) for on-demand installation
 * Usage: node scripts/download-optional-installers.js
 *
 * These are not bundled in the installer but can be downloaded when user wants to install them.
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const https = require("https");

const desktop = path.resolve(__dirname, "..");
const installersDir = path.join(desktop, "optional-installers");

const OPTIONAL_INSTALLERS = {
  ollama: {
    name: "Ollama",
    version: "latest",
    url: "https://ollama.com/download/OllamaSetup.exe",
    filename: "OllamaSetup.exe",
    description: "Local LLM runner (llama.cpp based)"
  },
  lmstudio: {
    name: "LM Studio",
    version: "latest",
    url: "https://releases.lmstudio.ai/windows/0.3.0/LM-Studio-0.3.0-win-x64.exe",
    filename: "LM-Studio-Setup.exe",
    description: "Local LLM GUI with model management"
  }
};

async function downloadFile(url, destPath) {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(destPath);
    console.log(`Downloading ${url}...`);

    const request = https.get(url, (response) => {
      if (response.statusCode === 302 || response.statusCode === 301) {
        if (response.headers.location) {
          downloadFile(response.headers.location, destPath).then(resolve).catch(reject);
        } else {
          reject(new Error("Redirect without location header"));
        }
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
    });

    request.on("error", reject);
    request.setTimeout(300000, () => {
      request.destroy();
      reject(new Error("Download timeout"));
    });
  });
}

async function main() {
  console.log("Downloading optional installers for on-demand installation...");
  console.log("================================================================");

  // Create directory
  if (!fs.existsSync(installersDir)) {
    fs.mkdirSync(installersDir, { recursive: true });
  }

  // Create manifest file
  const manifest = {
    version: "1.0",
    updated: new Date().toISOString(),
    installers: {}
  };

  for (const [key, installer] of Object.entries(OPTIONAL_INSTALLERS)) {
    console.log(`\n=== ${installer.name} ===`);
    console.log(`Description: ${installer.description}`);

    const destPath = path.join(installersDir, installer.filename);

    if (fs.existsSync(destPath)) {
      const stats = fs.statSync(destPath);
      console.log(`✓ Already downloaded (${(stats.size / 1024 / 1024).toFixed(1)} MB)`);
      manifest.installers[key] = {
        filename: installer.filename,
        size: stats.size,
        downloaded: fs.statSync(destPath).mtime.toISOString()
      };
      continue;
    }

    try {
      await downloadFile(installer.url, destPath);
      const stats = fs.statSync(destPath);
      manifest.installers[key] = {
        filename: installer.filename,
        size: stats.size,
        downloaded: new Date().toISOString()
      };
      console.log(`✓ ${installer.name} ready`);
    } catch (error) {
      console.error(`✗ Failed to download ${installer.name}: ${error.message}`);
      console.log(`  Manual download: ${installer.url}`);
      manifest.installers[key] = {
        filename: installer.filename,
        error: error.message,
        url: installer.url
      };
    }
  }

  // Write manifest
  const manifestPath = path.join(installersDir, "manifest.json");
  fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));
  console.log(`\nManifest written to ${manifestPath}`);

  console.log("\n================================================================");
  console.log("Optional installers ready for on-demand installation!");
  console.log(`Location: ${installersDir}`);

  // Show how to use in the app
  console.log("\nTo use in the app:");
  console.log("  1. Copy optional-installers/ to your distribution");
  console.log("  2. Add UI to trigger installation from the app");
  console.log("  3. Run installer silently: /S for Ollama, /S for LM Studio");
}

main().catch(console.error);