import type { AgentModelRef } from "../shared/contracts.js";

/** Only the model identities supported by the reviewed MiniMax Beta adapter. */
export function migratedMinimaxModel<T extends AgentModelRef>(model: T): T {
  const provider =
    model.provider === "minimax-video-cn"
      ? "plugin.comet.minimax.cn"
      : model.provider === "minimax-video-global"
        ? "plugin.comet.minimax.global"
        : undefined;
  if (!provider || !["MiniMax-H3", "MiniMax-H3-Max"].includes(model.id))
    return model;
  return { ...model, provider };
}
