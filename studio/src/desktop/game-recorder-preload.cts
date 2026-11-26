import { contextBridge, ipcRenderer } from "electron";
import type { GameRecorderHostBridge } from "../shared/game-recording.js";

// The hidden recorder page only hands over what it records.
contextBridge.exposeInMainWorld("cometRecorder", Object.freeze({
  chunk: (bytes) => ipcRenderer.invoke("comet:game-recorder-chunk", bytes),
  finished: (duration) => ipcRenderer.send("comet:game-recorder-finished", duration),
  failed: (message) => ipcRenderer.send("comet:game-recorder-failed", message),
} satisfies GameRecorderHostBridge));
