import { I18nProvider, useI18n } from './i18n/I18nProvider'
import { messageDetails, messageText, type DisplayMessage, type MessageKey } from './i18n'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { invoke, errorMessage } from './i18n/errors'
import { getCurrentWindow } from '@tauri-apps/api/window'
import { open } from '@tauri-apps/plugin-dialog'
import CourseText from './CourseText'
import Workbench from './Workbench'
import SettingsPanel, { AppearanceSettings } from './SettingsPanel'
import type { Breakpoint, CompileState, Course, DebugAction, DebugOutput, DebugStatus, Document, Library, OpenDocument, RemovalItem, RemovalResult, RunOutput, RunStatus, Settings, Targets, Unit, UnitKey } from './types'
import { version } from '../package.json'
import './styles.css'

type Choice = 'save' | 'discard' | 'cancel' | 'confirm'
type Question = { kind: 'save' | 'cleanup' | 'reset' | 'removal-close'; text: MessageKey } | { kind: 'remove'; text: MessageKey; item: RemovalItem; missing: boolean }
type Session = { id: string; kind: 'run' | 'debug'; done: Promise<void>; stopTask: Promise<void> | null; submitted: boolean; settled: boolean; stopRequested: boolean; debugRevision: number; debugState?: DebugStatus; breakpointsNeedSync?: boolean; failure?: { key: MessageKey; details: string } }
type PendingUnitClose = { discardChanges: boolean; clearCourse: boolean; explicit: boolean; failure?: Session['failure'] }
type CleanupWarning = { text: string; key?: MessageKey; directory?: string | null }
type Reply<T> = { Ok: T } | { Err: string }
const pause = (ms: number) => new Promise<void>(resolve => window.setTimeout(resolve, ms))
const emptyCompile = (): CompileState => ({ targets: { primary: null, additional: [], includes: [] }, candidates: [], gcc: null, gdb: null, build_valid: false, output: null, cleanup_errors: [], tool_errors: [] })
const dirty = (doc: OpenDocument) => doc.value !== doc.content

function App() {
  const { t, locale, theme } = useI18n()
  const [page, setPage] = useState<'Courses' | 'Projects' | 'Settings'>('Courses')
  const [settings, setSettings] = useState<Settings | null>(null)
  const [library, setLibrary] = useState<Library>({ courses: [], projects: [], workspace_token: "", protected_courses: [], missing_copies: [] })
  const [removalNotice, setRemovalNotice] = useState<DisplayMessage | ''>('')
  const removalBlocked = !!removalNotice
  const pendingRemoval = useRef<{ reconcile: (next: Library) => boolean; cause: unknown; affectsUnit: boolean } | null>(null)
  const [unitCloseNotice, setUnitCloseNotice] = useState<DisplayMessage | ''>('')
  const pendingUnitClose = useRef<PendingUnitClose | null>(null)
  const [course, setCourse] = useState<{ key: string; data: Course; chapter: string; text: Record<string, string> } | null>(null)
  const [unit, setUnit] = useState<Unit | null>(null)
  const [documents, setDocuments] = useState<Record<string, OpenDocument>>({})
  const [activeFile, setActiveFile] = useState('')
  const [compilation, setCompilation] = useState<CompileState>(emptyCompile)
  const [busy, setBusy] = useState(true)
  const [closing, setClosing] = useState(false)
  const [appClosing, setAppClosing] = useState(false)
  const [helpError, setHelpError] = useState<DisplayMessage | ''>('')
  const appClosePending = useRef(false)
  const helpRequest = useRef(0)
  const helpQueue = useRef<Promise<void>>(Promise.resolve())
  const [activity, setActivity] = useState<DisplayMessage | ''>('Loading…')
  const [error, setError] = useState<DisplayMessage | ''>('')
  const [message, setMessage] = useState<MessageKey | ''>('')
  const [question, setQuestion] = useState<Question | null>(null)
  const [stdin, setStdin] = useState('')
  const [runOutput, setRunOutput] = useState<RunOutput | null>(null)
  const [debugView, setDebugView] = useState<DebugStatus | null>(null)
  const [sessionKind, setSessionKind] = useState<'run' | 'debug' | null>(null)
  const [stopping, setStopping] = useState(false)
  const [debugBusy, setDebugBusy] = useState(false)
  const [breakpoints, setBreakpoints] = useState<Breakpoint[]>([])
  const [cleanupWarnings, setCleanupWarnings] = useState<CleanupWarning[]>([])
  const docs = useRef<Record<string, OpenDocument>>({})
  const operating = useRef(true)
  const updates = useRef<Promise<void>>(Promise.resolve())
  const activeSession = useRef<Session | null>(null)
  const debugActionPending = useRef<Session | null>(null)
  const closePending = useRef(false)
  const pendingCleanup = useRef<CleanupWarning[]>([])
  const dialog = useRef<HTMLDialogElement>(null)
  const answer = useRef<((choice: Choice) => void) | null>(null)
  const closeAction = useRef<() => void>(() => {})
  const locked = busy || closing || removalBlocked || !!unitCloseNotice
  const closeUnitDisabled = closing || removalBlocked || !!unitCloseNotice || stopping || (busy && !sessionKind) || !!activeSession.current?.settled
  const retainedEditable = removalBlocked && pendingRemoval.current?.affectsUnit === false && !busy && !closing && !unitCloseNotice
  const ready = settings !== null && settings.error === null
  const settingsError = settings?.error ? errorMessage(settings.error, 'Cannot load workspace settings.') : null

  function changeDocs(value: Record<string, OpenDocument>) { docs.current = value; setDocuments(value) }
  function rememberCleanup(errors: string[], directory?: string | null, key?: MessageKey) {
    const combined = [...pendingCleanup.current]
    for (const text of errors) {
      // The artifact report can repeat a session warning without its directory.
      if (combined.some(warning => warning.text === text && (!directory || warning.directory === directory))) continue
      const index = combined.findIndex(warning => warning.text === text && !warning.directory)
      if (index !== -1) combined[index] = { text, directory, key: key ?? combined[index].key }
      else combined.push({ text, directory, key })
    }
    pendingCleanup.current = combined
    setCleanupWarnings(pendingCleanup.current)
  }
  async function refreshCompile() {
    const view = await invoke<CompileState>('get_compile_state')
    setCompilation(view)
    rememberCleanup([...view.cleanup_errors, ...(view.output?.cleanup_errors ?? [])])
  }
  async function reconcileRemoval(): Promise<boolean> {
    const pending = pendingRemoval.current
    if (!pending) return true
    try {
      const exists = pending.reconcile(await invoke<Library>('get_library'))
      pendingRemoval.current = null
      setError(exists ? errorMessage(pending.cause) : { key: 'Item is no longer registered. The removal reply was lost; check the workspace for retained data.', details: String(pending.cause) })
      return true
    } catch (refreshError) {
      setRemovalNotice({ key: 'Removal result could not be confirmed. Retry checking the workspace.', details: [String(pending.cause), String(refreshError)].join('\n') })
      return false
    }
  }
  async function syncEditor() {
    await updates.current
    for (const doc of Object.values(docs.current)) await invoke('set_editor_dirty', { relativePath: doc.relative_path, dirty: dirty(doc) })
  }
  async function perform(action: () => Promise<void>, label: DisplayMessage = 'Working…', mode: 'normal' | 'retry' | 'save' = 'normal') {
    const pending = pendingRemoval.current
    if (operating.current || closePending.current || pendingUnitClose.current || (pending && mode !== 'retry' && (mode !== 'save' || pending.affectsUnit))) return
    operating.current = true; setBusy(true); setActivity(label); setError(''); setMessage('')
    try {
      // Retry only checks the catalog. Saving a non-target's already-open
      // documents must not depend on the catalog becoming readable again.
      if (mode === 'retry' && !await reconcileRemoval()) return
      await syncEditor()
      await action()
    }
    catch (cause) { setError(errorMessage(cause)) }
    finally {
      try {
        if (!pendingUnitClose.current && (!pendingRemoval.current || (mode === 'save' && !pendingRemoval.current.affectsUnit))) {
          await syncEditor(); await refreshCompile()
        }
      } catch (cause) { setError(previous => previous || errorMessage(cause)) }
      operating.current = false; setBusy(false); setActivity('')
    }
  }

  async function refreshCoursesWithBuiltIn() {
    try {
      setLibrary(await invoke<Library>('ensure_builtin_course')); setRemovalNotice('')
    } catch (cause) {
      // A failed built-in import must not hide already imported courses or projects.
      setError({ key: "Built-in course could not be loaded", details: String(cause) })
      setLibrary(await invoke<Library>('get_library')); setRemovalNotice('')
    }
  }
  useEffect(() => {
    void (async () => {
      try {
        const current = await invoke<Settings>('get_workspace_settings')
        setSettings(current)
        if (!current.error) await refreshCoursesWithBuiltIn()
        setCompilation(await invoke<CompileState>('restore_toolchains'))
      } catch (cause) { setError(errorMessage(cause)) }
      finally { operating.current = false; setBusy(false); setActivity('') }
    })()
    let disposed = false
    const stop = getCurrentWindow().onCloseRequested(event => {
      event.preventDefault(); closeAction.current()
    })
    void stop.then(unlisten => { if (disposed) unlisten() }).catch(cause => setError(errorMessage(cause)))
    return () => { disposed = true; void stop.then(unlisten => unlisten()).catch(() => {}) }
  }, [])
  useEffect(() => {
    if (question && !dialog.current?.open) {
      dialog.current?.showModal()
      if (question.kind === 'remove' || question.kind === 'removal-close') dialog.current?.querySelector<HTMLButtonElement>('[data-cancel]')?.focus({ preventScroll: true })
    }
  }, [question])
  function ask(value: Question) {
    setQuestion(value)
    return new Promise<Choice>(resolve => { answer.current = resolve })
  }
  function choose(choice: Choice) {
    dialog.current?.close(); setQuestion(null)
    answer.current?.(choice); answer.current = null
  }
  async function saveAll() {
    for (const doc of Object.values(docs.current)) {
      if (!dirty(doc)) continue
      const saved = await invoke<Document>('save_authored_file', { relativePath: doc.relative_path, content: doc.value })
      changeDocs({ ...docs.current, [doc.relative_path]: { ...saved, value: saved.content, generation: doc.generation } })
    }
    setMessage('Changes saved.')
  }
  async function beforeSwitch(text: MessageKey): Promise<boolean | null> {
    if (!Object.values(docs.current).some(dirty)) return false
    const choice = await ask({ kind: 'save', text })
    if (choice === 'cancel') return null
    if (choice === 'save') await saveAll()
    return choice === 'discard'
  }
  function clearUnit(next: Unit | null) {
    setUnit(next); changeDocs({}); setActiveFile(''); setBreakpoints([]); setStdin(''); setRunOutput(null); setDebugView(null)
  }
  async function submitUnitClose(request: PendingUnitClose) {
    pendingUnitClose.current = request
    try {
      await invoke('open_unit', { key: null, discardChanges: request.discardChanges })
    } catch (cause) {
      // A rejected IPC waiter may have lost the reply after activation
      // committed. Probe only the already-open documents: if every flag
      // can still be synchronized, the backend retains the original editors.
      // A zero-document sync is not evidence of that.
      let retained = false
      let probeError: unknown
      if (Object.keys(docs.current).length) {
        try { await syncEditor(); retained = true }
        catch (error) { probeError = error }
      }
      if (retained) {
        pendingUnitClose.current = null; setUnitCloseNotice('')
        throw cause
      }
      // Never replay a page change, course selection, or save decision.
      // Only the already-authorized null activation can be retried safely.
      setUnitCloseNotice({ key: 'Closing could not be confirmed. Retry closing before continuing.', details: [String(cause), probeError === undefined ? '' : String(probeError)].filter(Boolean).join('\n') })
      return false
    }
    pendingUnitClose.current = null; setUnitCloseNotice('')
    clearUnit(null)
    if (request.clearCourse) setCourse(null)
    // The close has committed; do not expose old compile state even if the
    // subsequent refresh fails.
    setCompilation(previous => ({ ...previous, targets: emptyCompile().targets, build_valid: false, output: null }))
    if (request.explicit) setMessage('')
    if (request.failure) {
      const failure = request.failure
      setError(previous => previous ? { key: failure.key, details: [failure.details, messageText(previous, t), messageDetails(previous)].filter(Boolean).join('\n') } : failure)
    }
    return true
  }
  async function leaveUnit(reason: MessageKey, options: Omit<PendingUnitClose, 'discardChanges'> = { clearCourse: false, explicit: false }) {
    const discardChanges = await beforeSwitch(reason)
    if (discardChanges === null) return false
    return submitUnitClose({ discardChanges, ...options })
  }
  function switchPage(next: typeof page) {
    if (next === 'Settings' && !unit && !ready && !locked) { setPage(next); return }
    if (next !== page) void perform(async () => { if (await leaveUnit('Save changes before leaving this exercise or project?')) setPage(next) })
  }
  async function loadDocument(path: string, reload = false) {
    if (!reload && docs.current[path]) return
    const opened = await invoke<Document>('read_authored_file', { relativePath: path, discardChanges: reload })
    changeDocs({ ...docs.current, [path]: { ...opened, value: opened.content, generation: (docs.current[path]?.generation ?? 0) + 1 } })
  }
  function openFile(path: string) {
    if (pendingRemoval.current?.affectsUnit || pendingUnitClose.current || closePending.current) return
    if (docs.current[path]) { setActiveFile(path); return }
    if (pendingRemoval.current) return
    void perform(async () => { await loadDocument(path); setActiveFile(path) })
  }
  async function setTargets(targets: Targets) { setCompilation(await invoke<CompileState>('set_compile_targets', { targets })) }
  async function activate(key: UnitKey) {
    if (JSON.stringify(unit?.key) === JSON.stringify(key)) return
    const discardChanges = await beforeSwitch('Save changes before opening another exercise or project?')
    if (discardChanges === null) return
    const next = await invoke<Unit>('open_unit', { key, discardChanges })
    clearUnit(next)
    if (key.kind === 'project' && !next.targets.primary) {
      const sources = next.files.filter(file => file.name.endsWith('.c'))
      if (sources.length === 1) await setTargets({ primary: sources[0].relative_path, additional: [], includes: [] })
    }
    const first = next.targets.primary ?? next.files[0]?.relative_path
    if (first) { await loadDocument(first); setActiveFile(first) }
  }
  async function showChapter(key: string, data: Course, chapter: string) {
    const text: Record<string, string> = {}
    for (const block of data.chapters.find(item => item.id === chapter)!.blocks) if (block.kind === 'content') text[block.id] = await invoke<string>('get_course_content', { key, chapter, block: block.id })
    setCourse({ key, data, chapter, text })
  }
  function openCourse(key: string) {
    void perform(async () => {
      const data = await invoke<Course>('get_course', { key })
      if (await leaveUnit('Save changes before opening this course?')) await showChapter(key, data, data.chapters[0].id)
    })
  }
  function importFolder(isCourse: boolean) {
    void perform(async () => {
      const source = await open({ directory: true, multiple: false, title: isCourse ? t("Import Course Folder") : t("Import Project Folder") })
      if (!source) return
      setLibrary(await invoke<Library>('import_learning', { source, course: isCourse }))
      setMessage(isCourse ? 'Course imported. Choose it to start reading.' : 'Project imported. Choose it to edit your copy.')
    }, 'Importing folder…')
  }
  function removeItem(item: RemovalItem) {
    if (removalBlocked || pendingUnitClose.current || !ready || !library.workspace_token || operating.current || closePending.current) return
    const current = item.kind === 'course' ? unit?.key.kind === 'course' && unit.key.course === item.key : unit?.key.kind === 'project' && unit.key.project === item.key
    const selectedCourse = item.kind === 'course' && course?.key === item.key
    const reconcile = (next: Library) => {
      const exists = (item.kind === 'course' ? next.courses : next.projects).some(entry => entry.key === item.key)
      if (!exists) {
        if (current) clearUnit(null)
        if (selectedCourse) setCourse(null)
      }
      setLibrary(next)
      setRemovalNotice('')
      return exists
    }
    void perform(async () => {
      if (current && Object.values(docs.current).some(dirty)) {
        setError('Save or discard changes to this item before removing it')
        return
      }
      const missing = library.missing_copies.includes(item.key)
      if (await ask({
        kind: 'remove',
        text: item.kind === 'course' ? 'This will permanently delete the course copy, all exercise copies, and saved changes in this workspace.' : 'This will permanently delete all files, saved changes, and compile settings for this project in the workspace.',
        item, missing,
      }) !== 'confirm') return
      try {
        const result = await invoke<RemovalResult>('remove_learning', { kind: item.kind, key: item.key, workspaceToken: library.workspace_token, allowMissing: missing })
        reconcile(result.library)
        setMessage(result.warnings.length ? 'Item removed, but some workspace data could not be deleted.' : 'Item removed.')
        if (result.warnings.length) setError({ key: 'Item removed, but some workspace data could not be deleted.', details: result.warnings.join('\n') })
      } catch (cause) {
        // The command can commit even if its IPC reply is lost. Never retry a
        // destructive command automatically; reconcile the actual catalog.
        try {
          if (!reconcile(await invoke<Library>('get_library'))) {
            setError({ key: 'Item is no longer registered. The removal reply was lost; check the workspace for retained data.', details: String(cause) })
            return
          }
        }
        catch (refreshError) {
          pendingRemoval.current = { reconcile, cause, affectsUnit: current }
          setRemovalNotice({ key: 'Removal result could not be confirmed. Retry checking the workspace.', details: [String(cause), String(refreshError)].join('\n') })
          return
        }
        setError(errorMessage(cause))
      }
    })
  }
  function edit(path: string, value: string) {
    const current = docs.current[path]
    const session = activeSession.current
    if (!current || pendingRemoval.current?.affectsUnit || pendingUnitClose.current || closePending.current || (operating.current && session?.kind !== 'debug')) return
    const next = { ...current, value }
    changeDocs({ ...docs.current, [path]: next })
    if (dirty(next)) setCompilation(previous => ({ ...previous, build_valid: false }))
    if (session?.kind === 'debug') { void stopSession(); return }
    if (dirty(current) !== dirty(next)) updates.current = updates.current.then(() => invoke<void>('set_editor_dirty', { relativePath: path, dirty: dirty(next) })).catch(cause => { setError(errorMessage(cause)) })
  }
  async function recoverRun(cause: unknown): Promise<RunOutput> {
    for (;;) {
      let status: RunStatus
      try { status = await invoke<RunStatus>('get_run_state') }
      catch (error) { setError({ key: "Cannot confirm program completion. Stop remains available.", details: String(error) }); await pause(250); continue }
      if (status.active) { await pause(100); continue }
      if (status.output) return status.output
      if (!status.error) rememberCleanup(['The run result could not be recovered. Process cleanup could not be confirmed.'], null, 'The run result could not be recovered. Process cleanup could not be confirmed.')
      throw new Error(status.error ?? String(cause))
    }
  }
  function acceptDebugStatus(session: Session, status: DebugStatus) {
    if (activeSession.current !== session || status.id !== session.id) return false
    session.debugState = status
    setDebugView(status)
    if (session.breakpointsNeedSync && !session.stopRequested && status.active && !status.stopping &&
        status.unit && (status.state === 'Paused' || status.state === 'Running')) {
      // A successful dynamic command follows startup breakpoint registration.
      // The debugger's list now includes resolved source lines, not guesses
      // based on the editor's previous markers.
      setBreakpoints(status.breakpoints.map(({ file, line }) => ({ file, line })))
      session.breakpointsNeedSync = false
    }
    return true
  }
  async function recoverDebug(session: Session, cause: unknown): Promise<DebugOutput> {
    for (;;) {
      const revision = session.debugRevision
      let status: DebugStatus
      try { status = await invoke<DebugStatus>('get_debug_state') }
      catch (error) { setError({ key: "Cannot confirm debugger completion. Stop remains available.", details: String(error) }); await pause(250); continue }
      if (status.id !== session.id) {
        rememberCleanup(['The debugger result could not be recovered. Cleanup could not be confirmed.'], null, 'The debugger result could not be recovered. Cleanup could not be confirmed.')
        throw new Error(String(cause))
      }
      if (session.debugRevision === revision) acceptDebugStatus(session, status)
      if (!status.active) {
        if (status.output) return status.output
        if (!status.error) rememberCleanup(['The debugger result could not be recovered. Cleanup could not be confirmed.'], null, 'The debugger result could not be recovered. Cleanup could not be confirmed.')
        throw new Error(status.error ?? String(cause))
      }
      await pause(100)
    }
  }
  async function pollDebug(session: Session) {
    while (!session.settled) {
      if (session.submitted) {
        const revision = session.debugRevision
        try {
          const status = await invoke<DebugStatus>('get_debug_state')
          // A poll issued before a command may return its old snapshot after
          // the command's own refresh (or even after a failed refresh).
          if (session.debugRevision === revision) acceptDebugStatus(session, status)
        } catch (cause) {
          if (activeSession.current === session && session.debugRevision === revision) setError({ key: "Cannot read debugger state", details: String(cause) })
        }
      }
      await pause(120)
    }
  }
  function startSession(kind: Session['kind']) {
    if (pendingRemoval.current || pendingUnitClose.current || operating.current || closePending.current || !unit) return
    const session: Session = { id: crypto.randomUUID(), kind, done: Promise.resolve(), stopTask: null, submitted: false, settled: false, stopRequested: false, debugRevision: 0 }
    activeSession.current = session; setSessionKind(kind); setStopping(false); setRunOutput(null); setDebugView(null)
    session.done = perform(async () => {
      try {
        await saveAll()
        if (kind === 'debug') for (const file of unit.files) await loadDocument(file.relative_path)
        if (session.stopRequested) return
        session.submitted = true
        if (kind === 'run') {
          let reply: Reply<RunOutput>
          try { reply = await invoke<Reply<RunOutput>>('run_program', { stdin }) }
          catch (cause) { reply = { Ok: await recoverRun(cause) } }
          if ('Err' in reply) throw new Error(reply.Err)
          const output = reply.Ok
          setRunOutput(output)
          if (output.start_error || output.process_errors.length) session.failure = {
            key: output.start_error ? 'Program could not start.' : 'Program process error.',
            details: [output.start_error, ...output.process_errors].filter(Boolean).join('\n'),
          }
          rememberCleanup(output.cleanup_errors, output.working_directory)
        } else {
          const polling = pollDebug(session)
          try {
            let reply: Reply<DebugOutput>
            try { reply = await invoke<Reply<DebugOutput>>('debug_program', { id: session.id, stdin, breakpoints }) }
            catch (cause) { reply = { Ok: await recoverDebug(session, cause) } }
            if ('Err' in reply) throw new Error(reply.Err)
            if (reply.Ok.process_errors.length) session.failure = { key: 'Debugger process error.', details: reply.Ok.process_errors.join('\n') }
            rememberCleanup(reply.Ok.cleanup_errors)
            const status = await invoke<DebugStatus>('get_debug_state')
            acceptDebugStatus(session, status)
          } finally { session.settled = true; await polling }
        }
      } finally { session.settled = true; await session.stopTask }
    }, kind === 'run' ? 'Saving, building if needed, and running…' : 'Saving, building if needed, and starting debugger…').finally(() => {
      session.settled = true; activeSession.current = null; setSessionKind(null); setStopping(false); setDebugBusy(false)
    })
  }
  function stopSession(): Promise<void> {
    const session = activeSession.current
    if (!session || session.settled) return Promise.resolve()
    session.stopRequested = true; setStopping(true); setActivity('Stopping and waiting for cleanup…')
    if (session.stopTask) return session.stopTask
    session.stopTask = (async () => {
      while (!session.settled && session.submitted) {
        try { if (await invoke<boolean>(session.kind === 'run' ? 'stop_run' : 'stop_debug', session.kind === 'debug' ? { id: session.id } : {})) return }
        catch (cause) { setError({ key: "Could not request stop", details: String(cause) }) }
        await pause(25)
      }
    })()
    return session.stopTask
  }
  async function debugAction(action: DebugAction) {
    const session = activeSession.current
    if (session?.kind !== 'debug' || !session.submitted || session.settled || session.stopRequested || closePending.current || debugBusy || debugActionPending.current === session) return false
    debugActionPending.current = session
    session.debugRevision++
    const removed = action.kind === 'remove_breakpoint' ? session.debugState?.breakpoints.find(point => point.id === action.id) : undefined
    setDebugBusy(true); setError('')
    try {
      await invoke('debug_action', { id: session.id, action })
      if (activeSession.current !== session) return false
      session.debugRevision++
      // Command success is independent of the next status read. Record its
      // direction immediately, and reconcile the real resolved lines when a
      // current active snapshot arrives. Do not invert a possibly stale mark.
      const point = action.kind === 'add_breakpoint' ? action : removed
      if (point) {
        session.breakpointsNeedSync = true
        setBreakpoints(points => {
          const rest = points.filter(item => item.file !== point.file || item.line !== point.line)
          return action.kind === 'add_breakpoint' ? [...rest, { file: point.file, line: point.line }] : rest
        })
      }
      try {
        if (!acceptDebugStatus(session, await invoke<DebugStatus>('get_debug_state')) && activeSession.current === session) setError('Cannot read debugger state')
      } catch (cause) {
        if (activeSession.current === session) setError({ key: 'Cannot read debugger state', details: String(cause) })
      }
      return true
    } catch (cause) { if (activeSession.current === session) setError(errorMessage(cause)); throw cause }
    finally {
      if (debugActionPending.current === session) debugActionPending.current = null
      if (activeSession.current === session) setDebugBusy(false)
    }
  }
  function toggleBreakpoint(file: string, line: number) {
    if (pendingRemoval.current || pendingUnitClose.current || closePending.current || closing || stopping || debugBusy || (busy && sessionKind !== 'debug')) return
    void (async () => {
      const session = activeSession.current
      if (session?.kind === 'debug') {
        const status = session.debugState
        if (status?.state !== 'Paused' || !status.active) { setError('Pause the program before changing breakpoints.'); return }
        if (session.breakpointsNeedSync) { setError('Cannot read debugger state'); return }
        const point = status.breakpoints.find(point => point.file === file && point.line === line)
        await debugAction(point ? { kind: 'remove_breakpoint', id: point.id } : { kind: 'add_breakpoint', file, line })
        return
      }
      setBreakpoints(points => points.some(point => point.file === file && point.line === line) ? points.filter(point => point.file !== file || point.line !== line) : [...points, { file, line }])
    })().catch(() => {})
  }
  function openHelp() {
    if (appClosePending.current) return
    const request = ++helpRequest.current
    setHelpError('')
    // Preserve preference order even if calls are scheduled on different
    // native blocking threads. Do not replay a superseded queued request.
    helpQueue.current = helpQueue.current.then(async () => {
      if (appClosePending.current || request !== helpRequest.current) return
      try { await invoke('open_help', { locale, theme }) }
      catch (cause) {
        if (request === helpRequest.current) setHelpError(errorMessage(cause, 'Cannot open Help.'))
      }
    })
  }
  closeAction.current = () => {
    if (closePending.current) return
    const session = activeSession.current
    if (operating.current && !session) { setError('Please wait for the current operation to finish before closing.'); return }
    closePending.current = true; setClosing(true)
    appClosePending.current = true; setAppClosing(true)
    void (async () => {
      let ownsOperation = false
      try {
        if (session) { void stopSession(); await session.done }
        // Unlike perform(), this path must stop on any failed preparation.
        // Its operation lock covers both confirmation dialogs and saving.
        if (operating.current) { setError('Please wait for the current operation to finish before closing.'); return }
        operating.current = true; ownsOperation = true; setActivity('Working…')
        if (pendingUnitClose.current && !await submitUnitClose(pendingUnitClose.current)) return
        await reconcileRemoval()
        const unresolved = pendingRemoval.current
        if (unresolved?.affectsUnit) {
          // The target was clean when removal was submitted. It might no longer
          // exist in the backend: never send its stale document paths.
          await updates.current
          if (Object.values(docs.current).some(dirty)) {
            setError('Cannot safely close while the removal target has unsaved changes.')
            return
          }
        } else {
          await syncEditor()
        }
        const view = await invoke<CompileState>('prepare_close')
        setCompilation(view)
        rememberCleanup([...view.cleanup_errors, ...(view.output?.cleanup_errors ?? [])])
        if (pendingCleanup.current.length && await ask({ kind: 'cleanup', text: 'Close with unresolved cleanup problems?' }) !== 'confirm') return
        if (await beforeSwitch('Save all changes before closing?') === null) return
        if (unresolved && await ask({ kind: 'removal-close', text: 'The removal result is still unknown. Close without confirming it? Check the workspace before trying removal again.' }) !== 'confirm') return
        // Await actual window destruction: close() only emits another
        // CloseRequested event, whose asynchronous destroy failure cannot be
        // caught here. Never clear editor models before this final request.
        await getCurrentWindow().destroy()
      } catch (cause) { setError(errorMessage(cause)) }
      finally {
        if (ownsOperation) { operating.current = false; setActivity('') }
        closePending.current = false; setClosing(false)
        appClosePending.current = false; setAppClosing(false)
      }
    })()
  }
  function reportUnitCloseError(cause: unknown) {
    const notice = errorMessage(cause)
    setError(previous => previous ? { key: typeof notice === 'string' ? notice : notice.key, params: typeof notice === 'string' ? undefined : notice.params, details: [messageDetails(notice), messageText(previous, t), messageDetails(previous)].filter(Boolean).join('\n') } : notice)
  }
  function closeUnit(kind: 'course' | 'project') {
    const session = activeSession.current
    if (closePending.current || pendingRemoval.current || pendingUnitClose.current || (operating.current && !session) || session?.stopRequested || session?.settled) return
    if (kind === 'course' ? page !== 'Courses' || !course : page !== 'Projects' || unit?.key.kind !== 'project') return
    closePending.current = true; setClosing(true)
    void (async () => {
      let ownsOperation = false
      try {
        if (session) { void stopSession(); await session.done }
        if (operating.current || pendingRemoval.current || pendingUnitClose.current) return
        operating.current = true; ownsOperation = true; setActivity('Working…')
        await syncEditor()
        // Reuse the window-close preparation: releasing the artifact can
        // reveal additional cleanup failures before any editor is discarded.
        const view = await invoke<CompileState>('prepare_close')
        setCompilation(view)
        rememberCleanup([...view.cleanup_errors, ...(view.output?.cleanup_errors ?? [])])
        if (pendingCleanup.current.length && await ask({ kind: 'cleanup', text: 'Close with unresolved cleanup problems?' }) !== 'confirm') return
        const failure: Session['failure'] = session?.failure ?? (runOutput && (runOutput.start_error || runOutput.process_errors.length) ? {
          key: runOutput.start_error ? 'Program could not start.' : 'Program process error.',
          details: [runOutput.start_error, ...runOutput.process_errors].filter(Boolean).join('\n'),
        } : debugView?.output?.process_errors.length ? {
          key: 'Debugger process error.', details: debugView.output.process_errors.join('\n'),
        } : undefined)
        if (!await leaveUnit(kind === 'course' ? 'Save changes before closing this course?' : 'Save changes before closing this project?', { clearCourse: kind === 'course', explicit: true, failure })) return
        await refreshCompile()
      } catch (cause) { reportUnitCloseError(cause) }
      finally {
        if (ownsOperation) { operating.current = false; setActivity('') }
        closePending.current = false; setClosing(false)
      }
    })()
  }
  function retryUnitClose() {
    const request = pendingUnitClose.current
    if (!request || operating.current || closePending.current) return
    closePending.current = true; setClosing(true); operating.current = true; setActivity('Working…')
    void (async () => {
      try {
        if (await submitUnitClose(request)) await refreshCompile()
      } catch (cause) { reportUnitCloseError(cause) }
      finally {
        operating.current = false; setActivity('')
        closePending.current = false; setClosing(false)
      }
    })()
  }
  function resetExercise() {
    void perform(async () => {
      if (await ask({ kind: 'reset', text: 'Restore this exercise from its original course version? Saved and unsaved changes to its supplied files will be replaced. Other exercises and extra files will be kept.' }) !== 'confirm') return
      const next = await invoke<Unit>('reset_exercise', { discardChanges: true })
      clearUnit(next)
      const first = next.targets.primary ?? next.files[0]?.relative_path
      if (first) { await loadDocument(first); setActiveFile(first) }
      setMessage('Exercise restored.')
    })
  }
  function cleanupDetails() {
    return cleanupWarnings.map((warning, i) => <div key={i}>{warning.key ? <p>{t(warning.key)}</p> : <><p>{t('Process cleanup failed.')}</p><pre>{warning.text}</pre></>}{warning.directory && <p>{t('Temporary directory: {path}', { path: warning.directory })}</p>}</div>)
  }
  function editorPanel() {
    return unit && <Workbench unit={unit} documents={documents} activeFile={activeFile} compilation={compilation} locked={locked} retainedEditable={retainedEditable} debugEditable={!closing && sessionKind === 'debug' && !!activeSession.current?.submitted} sessionKind={sessionKind} stopping={stopping} debugBusy={debugBusy} breakpoints={breakpoints} runOutput={runOutput} debugView={debugView} stdin={stdin} onStdin={setStdin} onOpen={openFile} onEdit={edit} onBreakpoint={toggleBreakpoint} onTargets={targets => void perform(() => setTargets(targets))} onSave={() => void perform(saveAll, 'Working…', 'save')} onReload={() => void perform(async () => {
      if (docs.current[activeFile] && dirty(docs.current[activeFile])) {
        const choice = await ask({ kind: 'save', text: 'Save changes before reloading this file?' })
        if (choice === 'cancel') return
        if (choice === 'save') await saveAll()
      }
      await loadDocument(activeFile, true)
    })} onBuild={() => void perform(async () => { await saveAll(); setRunOutput(null); setDebugView(null); setCompilation(await invoke<CompileState>('compile_sources')) }, 'Saving and building…')} onRun={() => startSession('run')} onDebug={() => startSession('debug')} onStop={() => void stopSession()} onReset={resetExercise} onDebugAction={action => void debugAction(action).catch(() => {})} onCloseProject={() => closeUnit('project')} closeDisabled={closeUnitDisabled} shortcutsBlocked={!!question || closing} />
  }

  return <main>
    <header className="app-header">
      <div className="app-brand"><h1>CodeLearn Tool</h1><p className="app-version">v{version}</p></div>
      <div className="header-help">
        <span>{t("Help")}</span>
        <button disabled={appClosing} onClick={() => void openHelp()}>{t("User Guide")}</button>
      </div>
    </header>
    <nav className="main-nav" aria-label={t("Main navigation")}>{(['Courses', 'Projects', 'Settings'] as const).map(item => <button key={item} aria-current={page === item ? 'page' : undefined} disabled={locked} onClick={() => switchPage(item)}>{t(item)}</button>)}</nav>
    <div role="status" className="activity">{activity ? messageText(activity, t) : message ? t(message) : null}</div>
    {helpError && <div role="alert" className="error">{messageText(helpError, t)}{messageDetails(helpError) && <details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{messageDetails(helpError)}</pre></details>}</div>}
    {error && <div role="alert" className="error">{messageText(error, t)} {typeof error !== 'string' && error.details && <details open={locale === 'en' || error.key === 'Item removed, but some workspace data could not be deleted.' || error.key === 'Cannot remove course or project.' || error.key === 'Removal failed and not all workspace data could be restored. Inspect the retained locations.' || error.key === 'Item is no longer registered. The removal reply was lost; check the workspace for retained data.'}><summary>{t('Technical details')}</summary><pre>{error.details}</pre></details>}</div>}
    {unitCloseNotice && <div role="alert" className="error">{messageText(unitCloseNotice, t)}
      {messageDetails(unitCloseNotice) && <details open><summary>{t('Technical details')}</summary><pre>{messageDetails(unitCloseNotice)}</pre></details>}
      <button disabled={busy || closing} onClick={retryUnitClose}>{t('Retry closing')}</button>
    </div>}
    {removalNotice && <div role="alert" className="error">{messageText(removalNotice, t)}
      {messageDetails(removalNotice) && <details open><summary>{t('Technical details')}</summary><pre>{messageDetails(removalNotice)}</pre></details>}
      <p>{t(pendingRemoval.current?.affectsUnit === false && unit ? 'You can edit and save already-open files from the other item. Other workspace actions remain blocked; you can still close the app.' : 'Workspace actions remain blocked until the removal result is confirmed. You can still close the app.')}</p>
      <button disabled={busy || closing} onClick={() => void perform(async () => {}, 'Working…', 'retry')}>{t('Retry checking the workspace')}</button>
    </div>}
    {settingsError && <div role="alert" className="error">{t('Open Settings to choose an available workspace.')} {messageText(settingsError, t)} {messageDetails(settingsError) && <details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{messageDetails(settingsError)}</pre></details>}</div>}
    {compilation.tool_errors.length > 0 && <div role="alert" className="error">{compilation.tool_errors.map((error, i) => { const notice = errorMessage(error, 'Tool validation failed.'); return <div key={i}><p>{messageText(notice, t)}</p>{messageDetails(notice) && <details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{messageDetails(notice)}</pre></details>}</div> })}<p>{t("Review the selected tools in Settings.")}</p></div>}
    {cleanupWarnings.length > 0 && <section className="error" role="alert"><h3>{t("Cleanup needs attention")}</h3>{cleanupDetails()}</section>}
    {page === 'Courses' && <div className="learning-layout"><aside className="library"><h2>{t("Courses")}</h2><button disabled={locked || !ready} onClick={() => importFolder(true)}>{t("Import course")}</button><ul>{library.courses.map(item => <li className="library-item" key={item.key}><button disabled={locked} aria-pressed={course?.key === item.key} onClick={() => openCourse(item.key)}>{item.title}<small>{t('Version')} {item.version}</small></button>{!library.protected_courses.includes(item.key) && <button className="remove-item" disabled={locked || !ready || removalBlocked} aria-label={t('Remove {name}', { name: item.title })} onClick={() => removeItem({ kind: 'course', ...item })}>{t('Remove')}</button>}</li>)}</ul>{!library.courses.length && <p className="hint">{t("Import a complete course folder to start reading.")}</p>}{course && <><h3>{t("Chapters")}</h3><ol>{course.data.chapters.map(chapter => <li key={chapter.id}><button disabled={locked} aria-pressed={course.chapter === chapter.id} onClick={() => void perform(async () => { if (await leaveUnit('Save changes before changing chapters?')) await showChapter(course.key, course.data, chapter.id) })}>{chapter.title}</button></li>)}</ol></>}</aside><article className="notebook">{course ? <><div className="unit-title"><h2>{course.data.title}</h2><button disabled={closeUnitDisabled} onClick={() => closeUnit('course')}>{t("Close course")}</button></div><p className="hint">{t('Version')} {course.data.version}</p>{course.data.chapters.find(chapter => chapter.id === course.chapter)?.blocks.map(block => <div key={block.id} className="notebook-block">{block.kind === 'content' ? <CourseText location={{ course: course.key, chapter: course.chapter, block: block.id }} courseId={course.data.id} text={course.text[block.id] ?? ''} /> : unit?.key.kind === 'course' && unit.key.course === course.key && unit.key.chapter === course.chapter && unit.key.block === block.id ? editorPanel() : <section className="exercise-card"><h3>{block.title}</h3><p>{block.files.join(' · ')}</p><button disabled={locked} onClick={() => void perform(() => activate({ kind: 'course', course: course.key, chapter: course.chapter, block: block.id }))}>{t("Open exercise")}</button></section>}</div>)}</> : <section className="welcome"><h2>{t("Learn one step at a time")}</h2><p>{t("Choose a course to read its lessons and try the exercises. Your saved work stays separate from the original course.")}</p></section>}</article></div>}
    {page === 'Projects' && <div className="learning-layout"><aside className="library"><h2>{t("Projects")}</h2><button disabled={locked || !ready} onClick={() => importFolder(false)}>{t("Import project")}</button><ul>{library.projects.map(project => <li className="library-item" key={project.key}><button disabled={locked} aria-pressed={unit?.key.kind === 'project' && unit.key.project === project.key} onClick={() => void perform(() => activate({ kind: 'project', project: project.key }))}>{project.title}</button><button className="remove-item" disabled={locked || !ready || removalBlocked} aria-label={t('Remove {name}', { name: project.title })} onClick={() => removeItem({ kind: 'project', ...project })}>{t('Remove')}</button></li>)}</ul><p className="hint">{t("Import a complete C project folder. Compile sources are remembered for each project.")}</p></aside><article>{unit?.key.kind === 'project' ? editorPanel() : <section className="welcome"><h2>{t("Work on a C project")}</h2><p>{t("Choose a project to edit, build, run, and debug your working copy.")}</p></section>}</article></div>}
    {page === 'Settings' && !settings && <div className="settings-page"><AppearanceSettings /></div>}
    {page === 'Settings' && settings && <SettingsPanel settings={settings} compilation={compilation} locked={locked} ready={ready} perform={perform} onCompilation={setCompilation} onApply={async preferences => {
      const discardChanges = await beforeSwitch('Save changes before changing the workspace?')
      if (discardChanges === null) return
      const next = await invoke<Settings>('apply_workspace_settings', { preferences, discardChanges })
      setSettings(next); clearUnit(null); setCourse(null)
      await refreshCoursesWithBuiltIn(); setMessage('Workspace settings saved.')
    }} />}
    <dialog className={question?.kind === 'remove' ? "removal-dialog" : undefined} ref={dialog} onCancel={event => { event.preventDefault(); choose('cancel') }}><h2>{question?.kind === 'save' ? t("Unsaved changes") : question?.kind === 'reset' ? t("Reset exercise") : question?.kind === 'remove' ? t(question.item.kind === 'course' ? "Remove course?" : "Remove project?") : question?.kind === 'removal-close' ? t("Removal result unknown") : t("Cleanup warning")}</h2>{question?.kind === 'remove' && <div className="removal-body">
      <p>{t(question.item.kind === 'course' ? 'Course: {name}' : 'Project: {name}', { name: question.item.title })}</p>
      {question.item.kind === 'course' && <p>{t('Version')} {question.item.version}</p>}
      <p>{t('Workspace copy: {path}', { path: (question.item.kind === 'course' ? 'Imported/' : 'Authored/') + question.item.key })}</p>
      {question.item.kind === 'course' && <p>{t('Student exercises: {path}', { path: 'Authored/' + question.item.key })}</p>}
      {question.missing && <p className="error">{t('The registered workspace copy is missing. Remaining registered data will be removed.')}</p>}
      <p>{t(question.text)}</p><p>{t('The original external folder will remain unchanged. This action cannot be undone.')}</p>
    </div>}{question?.kind !== 'remove' && <p>{question ? t(question.text) : null}</p>}{question?.kind === 'cleanup' && <div className="error" style={{ maxHeight: '40vh', overflow: 'auto' }}>{cleanupDetails()}</div>}<div className="actions">{question?.kind === 'save' ? <><button onClick={() => choose('cancel')}>{t("Cancel")}</button><button onClick={() => choose('discard')}>{t("Discard")}</button><button className="primary" onClick={() => choose('save')}>{t("Save")}</button></> : <><button data-cancel onClick={() => choose('cancel')}>{question?.kind === 'cleanup' || question?.kind === 'removal-close' ? t("Keep open") : t("Cancel")}</button><button onClick={() => choose('confirm')}>{question?.kind === 'cleanup' || question?.kind === 'removal-close' ? t("Close anyway") : question?.kind === 'remove' ? t(question.item.kind === 'course' ? "Remove course" : "Remove project") : t("Reset exercise")}</button></>}</div></dialog>
  </main>
}

createRoot(document.getElementById('root')!).render(<I18nProvider><App /></I18nProvider>)
