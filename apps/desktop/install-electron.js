const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { downloadArtifact } = require("@electron/get");

async function ensureElectronBinary() {
  if (process.platform !== "win32") return;

  const electronDirectory = path.dirname(require.resolve("electron"));
  const electronPackage = require(path.join(electronDirectory, "package.json"));
  const architecture = process.arch === "arm64" ? "arm64" : "x64";
  const executable = path.join(electronDirectory, "dist", "electron.exe");
  const marker = path.join(electronDirectory, "dist", "version");

  if (
    fs.existsSync(executable) &&
    fs.existsSync(marker) &&
    fs.readFileSync(marker, "utf8").trim().replace(/^v/, "") === electronPackage.version
  ) {
    return;
  }

  const archive = await downloadArtifact({
    version: electronPackage.version,
    artifactName: "electron",
    platform: "win32",
    arch: architecture,
    checksums: require(path.join(electronDirectory, "checksums.json")),
  });

  const extraction = spawnSync(
    "powershell.exe",
    [
      "-NoProfile",
      "-ExecutionPolicy",
      "Bypass",
      "-File",
      path.join(__dirname, "extract-electron.ps1"),
      archive,
      path.join(electronDirectory, "dist"),
    ],
    { stdio: "inherit", windowsHide: true },
  );

  if (extraction.error) throw extraction.error;
  if (extraction.status !== 0) {
    throw new Error(`Electron archive extraction failed with exit code ${extraction.status}.`);
  }
  if (!fs.existsSync(executable)) {
    throw new Error("Electron installation finished without creating dist/electron.exe.");
  }

  fs.writeFileSync(path.join(electronDirectory, "path.txt"), "electron.exe");
}

ensureElectronBinary().catch((error) => {
  console.error("Could not install the Electron runtime:", error);
  process.exitCode = 1;
});
