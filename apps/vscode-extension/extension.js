const vscode = require("vscode");

function activate(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand("hp.connect", async () => {
      if (!vscode.workspace.workspaceFolders?.length) {
        vscode.window.showWarningMessage("Open a workspace before connecting it to HP.");
        return;
      }
      vscode.window.showInformationMessage("HP pairing requires approval in the desktop application.");
    }),
    vscode.commands.registerCommand("hp.reviewChanges", async () => {
      vscode.window.showInformationMessage("No proposed HP changes are pending.");
    }),
  );
}

module.exports = { activate };
