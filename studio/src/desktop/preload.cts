import { contextBridge, ipcRenderer } from "electron";
import type { DesktopUpdateState } from "../shared/desktop-update.js";
import type { ProjectFileOpenMode } from "../shared/contracts.js";
import type { PlaytestWatchState } from "../shared/playtest.js";
import type { DesktopClipboardFile } from "../shared/file-transfer.js";
import type { GameRecordingState } from "../shared/game-recording.js";
import type { WebGamePlayerRequest, WebGamePlayerState, WebGamePreviewLayout } from "../shared/web-game-player.js";
import type { PreviewColorFilter } from "../shared/preview-filter.js";
import type { BrowserCommand, BrowserMenuLabels, BrowserState, ProjectBrowser } from "../shared/browser.js";
import type { DaemonRuntime, DesktopRuntimeState } from "../shared/desktop-runtime.js";
import type { NodeThumbnailResult, PlayableThumbnailSnapshot } from "../shared/playable-player-protocol.js";
import type { AgentNotificationPermission, AgentNotificationPreferences, AgentNotificationTarget, AgentResultRead } from "../shared/agent-notifications.js";

function desktopRuntime(): { daemonUrl: string; token: string } {
  const runtime = ipcRenderer.sendSync("comet:desktop-runtime") as Partial<DaemonRuntime> | null;
  if (typeof runtime?.url !== "string" || !runtime.url || typeof runtime.token !== "string" || !runtime.token) {
    throw new Error("Missing desktop runtime");
  }
  return { daemonUrl: runtime.url, token: runtime.token };
}

if (process.isMainFrame) {
  contextBridge.exposeInMainWorld("cometDesktop", Object.freeze({
    platform: process.platform,
    runtime: Object.freeze(desktopRuntime()),
    runtimeService: Object.freeze({
      state: () => ipcRenderer.invoke("comet:runtime-state") as Promise<DesktopRuntimeState>,
      restart: (options?: { safeMode?: boolean }) => ipcRenderer.invoke("comet:restart-runtime", { safeMode: options?.safeMode === true }) as Promise<DesktopRuntimeState>,
      onState: (listener: (state: DesktopRuntimeState) => void) => {
        const handler = (_event: Electron.IpcRendererEvent, state: DesktopRuntimeState) => listener(state);
        ipcRenderer.on("comet:runtime-state", handler);
        return () => ipcRenderer.removeListener("comet:runtime-state", handler);
      },
    }),
    setAppearance: (appearance: "system" | "light" | "dark") =>
      ipcRenderer.invoke("comet:set-appearance", appearance) as Promise<void>,
    readUsageData: () => ipcRenderer.invoke("comet:read-usage-data") as Promise<boolean>,
    onUsageDataChanged: (listener: (enabled: boolean) => void) => {
      ipcRenderer.on("comet:usage-data-changed", (_event, enabled: boolean) => listener(enabled));
    },
    updateUsageData: (enabled: boolean, initialize: boolean) =>
      ipcRenderer.invoke("comet:update-usage-data", enabled, initialize) as Promise<boolean>,
    restartApp: () => ipcRenderer.invoke("comet:restart-app") as Promise<void>,
    ...(process.platform === "darwin" || process.platform === "win32" ? { backgroundRunning: Object.freeze({
      get: () => ipcRenderer.invoke("comet:background-running") as Promise<boolean>,
      set: (enabled: boolean) => ipcRenderer.invoke("comet:background-running", enabled) as Promise<boolean>,
    }) } : {}),
    setKeepAwake: (enabled: boolean) => ipcRenderer.invoke("comet:set-keep-awake", enabled) as Promise<void>,
    gpuFallback: Object.freeze({
      get: () => ipcRenderer.invoke("comet:gpu-fallback") as Promise<{ disabled: boolean }>,
      set: (disabled: boolean) => ipcRenderer.invoke("comet:gpu-fallback", disabled) as Promise<{ disabled: boolean }>,
    }),
    focusWindow: () => ipcRenderer.invoke("comet:focus-window") as Promise<void>,
    onPrepareClose: (listener: () => Promise<void>) => {
      const callback = (_event: Electron.IpcRendererEvent, id: number) => {
        void Promise.resolve().then(listener).then(
          () => ipcRenderer.send("comet:ready-to-close", id),
          (cause) => ipcRenderer.send("comet:ready-to-close", id, cause instanceof Error ? cause.message : String(cause)),
        );
      };
      ipcRenderer.on("comet:prepare-close", callback);
      return () => ipcRenderer.removeListener("comet:prepare-close", callback);
    },
    onCancelClose: (listener: (error: string) => void) => {
      const callback = (_event: Electron.IpcRendererEvent, _id: number, error: string) => listener(error);
      ipcRenderer.on("comet:cancel-close", callback);
      return () => ipcRenderer.removeListener("comet:cancel-close", callback);
    },
    windowMenu: Object.freeze({
      setLabels: (labels: Record<string, string>) =>
        ipcRenderer.invoke("comet:set-application-menu-labels", labels) as Promise<void>,
    }),
    ...(process.platform === "win32" ? {
      windowControls: Object.freeze({
        minimize: () => ipcRenderer.invoke("comet:window-control", "minimize") as Promise<void>,
        toggleMaximize: () => ipcRenderer.invoke("comet:window-control", "toggle-maximize") as Promise<void>,
        close: () => ipcRenderer.invoke("comet:window-control", "close") as Promise<void>,
        state: () => ipcRenderer.invoke("comet:window-state") as Promise<{ maximized: boolean }>,
        onState: (listener: (state: { maximized: boolean }) => void) => {
          const handler = (_event: Electron.IpcRendererEvent, state: { maximized: boolean }) => listener(state);
          ipcRenderer.on("comet:window-state", handler);
          return () => ipcRenderer.removeListener("comet:window-state", handler);
        },
      }),
    } : {}),
    openExternal: (url: string) => ipcRenderer.invoke("comet:open-auth-url", url) as Promise<void>,
    allowLibraryEmbed: (url: string) => ipcRenderer.invoke("comet:library-embed", url) as Promise<void>,
    openProjectFile: (projectId: string, filePath: string, mode: ProjectFileOpenMode = "default") =>
      ipcRenderer.invoke("comet:open-project-file", projectId, filePath, mode) as Promise<void>,
    browsePluginDirectory: (pluginId: string) => ipcRenderer.invoke("comet:browse-plugin-directory", pluginId) as Promise<void>,
    browseAccountDirectory: (runtime: string, profileId: string) => ipcRenderer.invoke("comet:browse-account-directory", runtime, profileId) as Promise<void>,
    revealPluginSkill: (pluginId: string, skillId: string) => ipcRenderer.invoke("comet:reveal-plugin-skill", pluginId, skillId) as Promise<void>,
    selectPluginDirectory: () => ipcRenderer.invoke("comet:select-plugin-directory") as Promise<string | undefined>,
    selectProjectDirectory: () => ipcRenderer.invoke("comet:select-project-directory") as Promise<string | undefined>,
    removeProject: (projectId: string) => ipcRenderer.invoke("comet:remove-project", projectId) as Promise<void>,
    openLogsDirectory: () => ipcRenderer.invoke("comet:open-logs-directory") as Promise<void>,
    exportDiagnostics: () => ipcRenderer.invoke("comet:export-diagnostics") as Promise<Uint8Array<ArrayBuffer>>,
    clipboard: Object.freeze({
      files: () => ipcRenderer.invoke("comet:clipboard-files") as Promise<DesktopClipboardFile[]>,
      paste: () => ipcRenderer.invoke("comet:paste-native") as Promise<void>,
    }),
    capturePage: (bounds: { x: number; y: number; width: number; height: number }) =>
      ipcRenderer.invoke("comet:capture-page", bounds) as Promise<Uint8Array>,
    captureNodeThumbnail: (projectId: string, nodeId: string, viewport: { width: number; height: number }, batchId: string) =>
      ipcRenderer.invoke("comet:capture-node-thumbnail", projectId, nodeId, viewport, batchId) as Promise<NodeThumbnailResult>,
    prepareNodeThumbnails: (projectId: string, batchId: string, snapshot: PlayableThumbnailSnapshot) =>
      ipcRenderer.invoke("comet:prepare-node-thumbnails", projectId, batchId, snapshot) as Promise<void>,
    nodeThumbnailSnapshot: () => ipcRenderer.invoke("comet:node-thumbnail-snapshot") as Promise<PlayableThumbnailSnapshot | undefined>,
    cancelNodeThumbnails: (batchId: string) =>
      ipcRenderer.invoke("comet:cancel-node-thumbnails", batchId) as Promise<void>,
    finishNodeThumbnail: (captured: boolean, error?: string) => ipcRenderer.invoke("comet:finish-node-thumbnail", captured, error) as Promise<void>,
    openPlaytest: (projectId: string, viewport: { width: number; height: number }) =>
      ipcRenderer.invoke("comet:open-playtest", projectId, viewport) as Promise<void>,
    webGamePlayer: Object.freeze({
      preview: Object.freeze({
        attach: (projectId: string, attachment: string, url: string, layout: WebGamePreviewLayout) =>
          ipcRenderer.invoke("comet:attach-web-game-preview", projectId, attachment, url, layout) as Promise<void>,
        layout: (projectId: string, attachment: string, layout: WebGamePreviewLayout) =>
          ipcRenderer.invoke("comet:layout-web-game-preview", projectId, attachment, layout) as Promise<void>,
        detach: (projectId: string, attachment: string) =>
          ipcRenderer.invoke("comet:detach-web-game-preview", projectId, attachment) as Promise<void>,
        capture: (projectId: string) => ipcRenderer.invoke("comet:capture-web-game-preview", projectId) as Promise<Uint8Array>,
      }),
      recording: Object.freeze({
        start: (projectId: string) => ipcRenderer.invoke("comet:start-game-recording", projectId) as Promise<void>,
        stop: (projectId: string) => ipcRenderer.invoke("comet:stop-game-recording", projectId) as Promise<void>,
        state: (projectId: string) => ipcRenderer.invoke("comet:game-recording-state", projectId) as Promise<GameRecordingState>,
        onState: (listener: (state: GameRecordingState) => void) => {
          const callback = (_event: Electron.IpcRendererEvent, state: GameRecordingState) => listener(state);
          ipcRenderer.on("comet:game-recording-state", callback);
          return () => ipcRenderer.removeListener("comet:game-recording-state", callback);
        },
        onSaved: (listener: () => void) => {
          const callback = () => listener();
          ipcRenderer.on("comet:game-recording-saved", callback);
          return () => ipcRenderer.removeListener("comet:game-recording-saved", callback);
        },
      }),
      open: (projectId: string, request: WebGamePlayerRequest) => ipcRenderer.invoke("comet:open-web-game-player", projectId, request) as Promise<void>,
      state: (projectId: string) => ipcRenderer.invoke("comet:web-game-player-state", projectId) as Promise<WebGamePlayerState>,
      close: (projectId: string) => ipcRenderer.invoke("comet:close-web-game-player", projectId) as Promise<void>,
      refresh: (projectId: string, reload = false) => ipcRenderer.invoke("comet:refresh-web-game-player", projectId, reload) as Promise<void>,
      setFilter: (projectId: string, filter: PreviewColorFilter | null) => ipcRenderer.invoke("comet:filter-web-game-player", projectId, filter) as Promise<void>,
      onState: (listener: (state: WebGamePlayerState) => void) => {
        const callback = (_event: Electron.IpcRendererEvent, state: WebGamePlayerState) => listener(state);
        ipcRenderer.on("comet:web-game-player-state", callback);
        return () => ipcRenderer.removeListener("comet:web-game-player-state", callback);
      },
    }),
    browser: Object.freeze({
      attach: (projectId: string, attachment: string, layout: WebGamePreviewLayout, saved: ProjectBrowser, labels: BrowserMenuLabels) =>
        ipcRenderer.invoke("comet:attach-browser", projectId, attachment, layout, saved, labels) as Promise<BrowserState>,
      layout: (projectId: string, attachment: string, layout: WebGamePreviewLayout) =>
        ipcRenderer.invoke("comet:layout-browser", projectId, attachment, layout) as Promise<void>,
      ready: (projectId: string, attachment: string) => ipcRenderer.invoke("comet:browser-ready", projectId, attachment) as Promise<void>,
      detach: (projectId: string, attachment: string) => ipcRenderer.invoke("comet:detach-browser", projectId, attachment) as Promise<void>,
      capture: (projectId: string) => ipcRenderer.invoke("comet:capture-browser", projectId) as Promise<Uint8Array>,
      clearData: () => ipcRenderer.invoke("comet:clear-browser-data") as Promise<void>,
      open: (projectId: string, url?: string) => ipcRenderer.invoke("comet:browser-open", projectId, url) as Promise<BrowserState>,
      navigate: (projectId: string, tabId: string, url: string) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "navigate", url) as Promise<void>,
      select: (projectId: string, tabId: string) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "select") as Promise<void>,
      close: (projectId: string, tabId: string) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "close") as Promise<void>,
      back: (projectId: string, tabId: string) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "back") as Promise<void>,
      forward: (projectId: string, tabId: string) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "forward") as Promise<void>,
      reload: (projectId: string, tabId: string, stop?: boolean) => ipcRenderer.invoke("comet:browser-tab", projectId, tabId, "reload", stop === true) as Promise<void>,
      onState: (listener: (state: BrowserState) => void) => {
        const callback = (_event: Electron.IpcRendererEvent, state: BrowserState) => listener(state);
        ipcRenderer.on("comet:browser-state", callback);
        return () => ipcRenderer.removeListener("comet:browser-state", callback);
      },
      onCommand: (listener: (projectId: string, command: BrowserCommand) => void) => {
        const callback = (_event: Electron.IpcRendererEvent, projectId: string, command: BrowserCommand) => listener(projectId, command);
        ipcRenderer.on("comet:browser-command", callback);
        return () => ipcRenderer.removeListener("comet:browser-command", callback);
      },
    }),
    openPlayableNode: (projectId: string, nodeId: string) =>
      ipcRenderer.invoke("comet:open-playable-node", projectId, nodeId) as Promise<void>,
    onOpenPlayableNode: (listener: (projectId: string, nodeId: string) => void) => {
      const callback = (_event: Electron.IpcRendererEvent, projectId: string, nodeId: string) => listener(projectId, nodeId);
      ipcRenderer.on("comet:open-playable-node", callback);
      return () => ipcRenderer.removeListener("comet:open-playable-node", callback);
    },
    showPlaytestEditor: (projectId: string) =>
      ipcRenderer.invoke("comet:show-playtest-editor", projectId) as Promise<void>,
    onShowPlaytestEditor: (listener: (projectId: string) => void) => {
      const callback = (_event: Electron.IpcRendererEvent, projectId: string) => listener(projectId);
      ipcRenderer.on("comet:show-playtest-editor", callback);
      return () => ipcRenderer.removeListener("comet:show-playtest-editor", callback);
    },
    agentPlaytests: Object.freeze({
      state: () => ipcRenderer.invoke("comet:agent-playtest-state") as Promise<PlaytestWatchState>,
      setVisible: (visible: boolean) => ipcRenderer.invoke("comet:set-agent-playtest-visible", visible) as Promise<PlaytestWatchState>,
      onState: (listener: (state: PlaytestWatchState) => void) => {
        const callback = (_event: Electron.IpcRendererEvent, state: PlaytestWatchState) => listener(state);
        ipcRenderer.on("comet:agent-playtest-state", callback);
        return () => ipcRenderer.removeListener("comet:agent-playtest-state", callback);
      },
    }),
    notifications: Object.freeze({
      setPreferences: (preferences: AgentNotificationPreferences) =>
        ipcRenderer.invoke("comet:notification-preferences", preferences) as Promise<void>,
      setView: (view: AgentNotificationTarget | null) => ipcRenderer.invoke("comet:notification-view", view) as Promise<void>,
      markResultRead: (result: AgentResultRead) => ipcRenderer.invoke("comet:notification-result-read", result) as Promise<void>,
      takeTarget: () => ipcRenderer.invoke("comet:take-notification-target") as Promise<AgentNotificationTarget | undefined>,
      permission: () => ipcRenderer.invoke("comet:notification-permission") as Promise<AgentNotificationPermission>,
      requestPermission: () => ipcRenderer.invoke("comet:request-notification-permission") as Promise<AgentNotificationPermission>,
      promptSent: () => ipcRenderer.invoke("comet:notification-prompt-sent") as Promise<AgentNotificationPermission>,
      openSettings: () => ipcRenderer.invoke("comet:open-notification-settings") as Promise<void>,
      onTarget: (listener: () => void) => {
        const callback = () => listener();
        ipcRenderer.on("comet:notification-target", callback);
        return () => ipcRenderer.removeListener("comet:notification-target", callback);
      },
    }),
    updates: Object.freeze({
      state: () => ipcRenderer.invoke("comet:update-state") as Promise<DesktopUpdateState | null>,
      check: () => ipcRenderer.invoke("comet:check-for-update") as Promise<void>,
      download: () => ipcRenderer.invoke("comet:download-update") as Promise<void>,
      install: () => ipcRenderer.invoke("comet:install-update") as Promise<void>,
      setAutomatic: (enabled: boolean) => ipcRenderer.invoke("comet:set-automatic-updates", enabled) as Promise<void>,
      onState: (listener: (state: DesktopUpdateState) => void) => {
        const callback = (_event: Electron.IpcRendererEvent, state: DesktopUpdateState) => listener(state);
        ipcRenderer.on("comet:update-state", callback);
        return () => ipcRenderer.removeListener("comet:update-state", callback);
      },
    }),
    auth: Object.freeze({
      callbackUrl: () => ipcRenderer.invoke("comet:auth-callback-url") as Promise<string>,
      cancel: () => ipcRenderer.invoke("comet:cancel-auth") as Promise<void>,
      openUrl: (url: string) => ipcRenderer.invoke("comet:open-auth-url", url) as Promise<void>,
      takeCallback: () => ipcRenderer.invoke("comet:take-auth-callback") as Promise<string | undefined>,
      onCallback: (listener: () => void) => {
        const callback = () => listener();
        ipcRenderer.on("comet:auth-callback", callback);
        return () => ipcRenderer.removeListener("comet:auth-callback", callback);
      },
    }),
  }));
}
