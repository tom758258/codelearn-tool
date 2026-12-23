import { invoke as tauriInvoke } from '@tauri-apps/api/core'
import type { DisplayMessage, MessageKey } from './index'

const known: Record<string, MessageKey> = {
  "file-external-change": "The file changed outside the editor. Your edits are still open; reload only if you want to discard them",
  "file-readonly": "The file is read-only. Your edits have not been saved",
  "file-save-race": "The file changed while saving. Your edits have not been saved",
  "workspace-changed": "Workspace or Temp changed; apply settings again",
  "workspace-unready": "Workspace is not ready",
  "settings-root": "Data roots cannot contain the application settings directory",
  "absolute-directory": "Choose an absolute directory without '..'",
  "not-directory": "Selected path is not a directory",
  "editor-extension": "The editor supports only .c, .h and .txt working files",
  "absolute-folder": "Choose an absolute folder path",
  "course-unavailable": "Course is no longer available",
  "project-unavailable": "Project is no longer available",
  "choose-exercise": "Choose an exercise",
  "reset-readonly": "Cannot reset a read-only exercise file",
  "tool-path": "Choose an absolute path to the tool executable",
  "tool-invalid": "This tool did not pass validation",
  "primary-source": "Choose a primary .c file to compile",
  "build-fail": "Build failed. Review the build output before trying again",
  "busy": "Another operation is in progress. Please wait for it to finish",
  "reload-dirty": "Save or discard this file before reloading it",
  "open-file-changed": "The open file has changed",
  "duplicate-selection": "The same file or directory cannot be selected twice",
  "debug-busy": "The debugger is busy; wait for the previous command",
  "debug-ended": "This debug session has ended or is stopping",
  "breakpoint-unavailable": "This breakpoint is no longer available"
}
const operations: Record<string, MessageKey> = {
  get_course: 'Cannot load course.', get_course_content: 'Cannot load course.',
  import_learning: 'Cannot import course or project.', open_unit: 'Cannot open exercise or project.',
  read_authored_file: 'Cannot read file.', save_authored_file: 'Cannot save file.',
  reset_exercise: 'Cannot reset exercise.', apply_workspace_settings: 'Cannot apply workspace settings.',
  get_workspace_settings: 'Cannot load workspace settings.',
  validate_toolchain: 'Cannot check toolchains.', discover_toolchains: 'Cannot check toolchains.',
  restore_toolchains: 'Cannot check toolchains.', select_toolchain: 'Cannot select toolchain.',
  compile_sources: 'Build could not be completed.', set_compile_targets: 'Cannot change compile sources.',
  debug_action: 'Debugger operation failed.', debug_program: 'Debugger operation failed.',
  run_program: 'Program could not start.',
}
class OperationError extends Error {
  constructor(readonly display: DisplayMessage, cause: unknown) { super(String(cause)) }
}
export function errorMessage(cause: unknown, fallback: MessageKey = 'Operation could not be completed.'): DisplayMessage {
  if (cause instanceof OperationError) return cause.display
  const raw = cause instanceof Error ? cause.message : String(cause)
  // This parses only our explicit error identity, never the wording of an English error.
  const match = /^\[codelearn:([a-z-]+)\] /.exec(raw)
  return { key: match && known[match[1]] ? known[match[1]] : fallback, details: match ? raw.slice(match[0].length) : raw }
}
export async function invoke<T>(cmd: string, args?: Parameters<typeof tauriInvoke>[1]): Promise<T> {
  try { return await tauriInvoke<T>(cmd, args) }
  catch (cause) { throw new OperationError(errorMessage(cause, operations[cmd]), cause) }
}
