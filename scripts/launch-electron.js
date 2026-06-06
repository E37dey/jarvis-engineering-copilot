// Launch Electron as a GUI app, even when invoked from an Electron-based host
// (e.g. VS Code / Claude Code) that sets ELECTRON_RUN_AS_NODE=1. That flag makes
// the `electron` binary behave like plain Node, so `require('electron')` returns a
// path string and `app` is undefined -> the app crashes on startup.
//
// In a normal Node process, `require('electron')` resolves to the path of the
// Electron executable, which is exactly what we spawn here with a clean env.
const { spawn } = require('child_process');
const electronPath = require('electron');

const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE; // ensure Electron starts as a GUI app, not Node

const child = spawn(electronPath, ['.'], { stdio: 'inherit', env });
child.on('close', (code) => process.exit(code ?? 0));
