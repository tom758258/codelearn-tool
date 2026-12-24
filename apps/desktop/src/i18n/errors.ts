import { invoke as tauriInvoke } from '@tauri-apps/api/core'
import type { DisplayMessage, MessageKey } from './index'

const known: Record<string, MessageKey> = {
  "remove-rollback": "Removal failed and not all workspace data could be restored. Inspect the retained locations.",
  "remove-dirty": "Save or discard changes to this item before removing it",
  "remove-builtin": "The current built-in course cannot be removed",
  "remove-invalid": "Cannot verify the registered workspace item",
  "remove-missing": "A registered copy is missing. Check the refreshed list and confirm again",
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
  "breakpoint-unavailable": "This breakpoint is no longer available",
  "workspace-overlap": "Workspace and CodeLearnTemp must be separate, non-overlapping directories",
  "file-encoding": "This file is not UTF-8 text; its contents were not changed",
  "course-duplicate": "This course version is already imported. Existing exercises were preserved",
  "import-overlap": "The selected folder contains the workspace destination",
  "documents-dirty": "Save all changes in this exercise or project before building or running",
  "gcc-required": "Select a validated GCC before compiling",
  "gcc-settings": "Choose GCC in Settings",
  "gdb-required": "Choose a valid GDB in Settings before debugging",
  "sources-changed": "Sources changed during compilation. Compile again after reviewing your files",
  "compile-required": "Compile the current saved sources successfully before running",
  "build-timeout": "Compilation exceeded its time limit",
  "build-compiler-error": "The compiler reported an error. See the output below",
  "build-missing-artifact": "The compiler did not produce an executable",
  "build-cleanup": "Compilation cleanup failed. See the details below"
}
const operations: Record<string, MessageKey> = {
  open_help: 'Cannot open Help.',
  get_course: 'Cannot load course.', get_course_content: 'Cannot load course.',
  remove_learning: 'Cannot remove course or project.',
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
  readonly display: DisplayMessage
  constructor(display: DisplayMessage, cause: unknown) { super(String(cause)); this.display = display }
}
export function errorMessage(cause: unknown, fallback: MessageKey = 'Operation could not be completed.'): DisplayMessage {
  if (cause instanceof OperationError) return cause.display
  const raw = cause instanceof Error ? cause.message : String(cause)
  // This parses only our explicit error identity, never the wording of an English error.
  const match = /^\[codelearn:([a-z-]+)\] /.exec(raw)
  if (match?.[1] === 'document-external-change') {
    try {
      const payload: unknown = JSON.parse(raw.slice(match[0].length))
      if (payload && typeof payload === 'object' && Object.hasOwn(payload, 'path') && typeof (payload as { path: unknown }).path === 'string') {
        return { key: '{path} changed outside the editor. Reload it before continuing', params: { path: (payload as { path: string }).path } }
      }
    } catch { /* Keep malformed or unknown backend details intact. */ }
  }
  if (match && Object.hasOwn(known, match[1]) && typeof known[match[1]] === 'string') {
    const key = known[match[1]]
    const details = raw.slice(match[0].length)
    return details === key ? { key } : { key, details }
  }
  return { key: fallback, details: raw }
}
export async function invoke<T>(cmd: string, args?: Parameters<typeof tauriInvoke>[1]): Promise<T> {
  try { return await tauriInvoke<T>(cmd, args) }
  catch (cause) { throw new OperationError(errorMessage(cause, Object.hasOwn(operations, cmd) && typeof operations[cmd] === 'string' ? operations[cmd] : undefined), cause) }
}
