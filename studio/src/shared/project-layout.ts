/**
 * Where Comet keeps its own files in a project folder. `.comet/` travels
 * with the project (archives, snapshots, Git), except `local/`, which belongs
 * to this computer, and `build/`, which plugins build into. Paths are
 * relative to the workspace, with `/`.
 */
export const PROJECT_DATA_DIRECTORY = ".comet";
export const PROJECT_LOCAL_DIRECTORY = ".comet/local";
export const PROJECT_BUILD_DIRECTORY = ".comet/build";

export const ASSET_METADATA_FILE = ".comet/assets.json";
export const ASSET_PREVIEWS_DIRECTORY = ".comet/asset-previews";
export const AGENT_ATTACHMENTS_DIRECTORY = ".comet/local/attachments";
export const NODE_THUMBNAILS_DIRECTORY = ".comet/local/thumbnails";
export const STORY_RUNTIME_UPDATES_DIRECTORY = ".comet/local/story-runtime";

/** The project's own panels, one folder each; see `project-panels.ts`. */
export const PROJECT_PANELS_DIRECTORY = ".comet/panels";

/** Whether a workspace path is in Comet's own folder, which is never a project asset. */
export function isProjectDataPath(relativePath: string): boolean {
  return relativePath === PROJECT_DATA_DIRECTORY || relativePath.startsWith(`${PROJECT_DATA_DIRECTORY}/`);
}
/** What each project panel's page failed with lately, for the agent to read. */
export const PROJECT_PANEL_ERRORS_DIRECTORY = ".comet/local/panel-errors";

/** The project's name and settings, which Comet writes and reads when the folder is opened again. */
export const PROJECT_SETTINGS_FILE = ".comet/settings.json";
export const PROJECT_SETTINGS_VERSION = 1;

/** The last automatic cover, captured on this computer; exports carry it so an imported project has a cover. */
export const AUTOMATIC_COVER_FILE = ".comet/local/cover-auto.webp";

/**
 * The project's settings, cover and logo. They travel with the project, but
 * snapshots leave them out: going back to an earlier turn keeps them as they are.
 */
export const PROJECT_IDENTITY_FILES = [
  PROJECT_SETTINGS_FILE,
  ".comet/cover.webp",
  ".comet/cover-frozen.webp",
  ".comet/cover-state.json",
  ".comet/logo.webp",
] as const;

/** What `.comet/.gitignore` leaves out of a project's repository. */
export const PROJECT_DATA_GITIGNORE = "local/\nbuild/\n";
