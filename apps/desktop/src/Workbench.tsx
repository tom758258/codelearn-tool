import { messageDetails, messageText, type MessageKey } from './i18n'
import { errorMessage } from './i18n/errors'
import { useI18n } from './i18n/I18nProvider'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import Editor, { type EditorHandle } from './Editor'
import type { Breakpoint, CompileState, DebugAction, DebugMessage, DebugStatus, OpenDocument, RunOutput, Targets, Unit } from './types'

function debugMessage(event: DebugMessage, t: (key: MessageKey, params?: Record<string, string | number>) => string): string {
  if (!event || typeof event !== 'object') return typeof event === 'string' ? event : JSON.stringify(event) ?? ''
  switch (event.kind) {
    case 'technical': return event.text
    case 'running': return t('Program is running')
    case 'cleanup': return t('Waiting for debugger cleanup')
    case 'reader_stopped': return t('The debugger event reader stopped unexpectedly')
    case 'paused': {
      const reasons = { entry: 'Paused at program entry', breakpoint: 'Paused at breakpoint', step: 'Paused at step', pause: 'Paused at pause request', signal: 'Paused at signal', other: 'Paused at debugger stop' } as const
      const key = Object.hasOwn(reasons, event.reason) ? reasons[event.reason] : reasons.other
      return t(key) + (event.signal ? ': ' + event.signal : '')
    }
    case 'exited': return t(typeof event.exit_code !== 'number' ? 'Program exited' : 'Program exited with code {code}', typeof event.exit_code !== 'number' ? {} : { code: event.exit_code }) + (typeof event.signal === 'string' && event.signal ? ': ' + event.signal : '')
    default: return typeof event === 'string' ? event : JSON.stringify(event)
  }
}
function statusText(status: string, t: (key: MessageKey) => string) {
  const known = ['Exited', 'Stopped', 'TimedOut', 'OutputLimitExceeded', 'Running', 'Paused', 'Starting', 'Failed', 'Terminated', 'Idle', 'Timeout', 'OutputLimit', 'ProcessError', 'Ready', 'Finished', 'Stopping', 'Finishing', 'Time limit reached', 'Debugger command timed out', 'Output limit reached', 'Debugger error', 'Process error', 'Could not start debugger'] as const
  return known.find(value => value === status) ? t(status as typeof known[number]) : status
}
// Fixed shortcuts (not user preferences). One source for dispatch, labels and ARIA.
const shortcuts = {
  save: { key: 's', ctrl: true },
  build: { key: 'b', ctrl: true, shift: true },
  run: { key: 'F5', ctrl: true },
  debug: { key: 'F5' },
  stop: { key: 'F5', shift: true },
  step_into: { key: 'F11' },
  step_over: { key: 'F10' },
  step_out: { key: 'F11', shift: true },
  pause: { key: 'F6' },
  breakpoint: { key: 'F9' },
} satisfies Record<string, { key: string; ctrl?: boolean; shift?: boolean }>
type Shortcut = keyof typeof shortcuts

function shortcutKeys(id: Shortcut) {
  const { key, ctrl, shift }: { key: string; ctrl?: boolean; shift?: boolean } = shortcuts[id]
  return [...(ctrl ? ['Control'] : []), ...(shift ? ['Shift'] : []), key.toUpperCase()]
}

function matchShortcut(event: KeyboardEvent) {
  if (event.altKey || event.metaKey) return undefined
  return (Object.keys(shortcuts) as Shortcut[]).find(id => {
    const { key, ctrl, shift }: { key: string; ctrl?: boolean; shift?: boolean } = shortcuts[id]
    return event.key.toLowerCase() === key.toLowerCase() && event.ctrlKey === !!ctrl && event.shiftKey === !!shift
  })
}

function ShortcutButton({ label, shortcut, disabled, onClick, className }: {
  label: string; shortcut: Shortcut; disabled: boolean; onClick: () => void; className?: string
}) {
  const keys = shortcutKeys(shortcut)
  const display = keys.map(key => key === 'Control' ? 'Ctrl' : key).join(' + ')
  return <button className={['shortcut-button', className].filter(Boolean).join(' ')} disabled={disabled} onClick={onClick}
    title={label + ' (' + display + ')'} aria-label={label} aria-keyshortcuts={keys.join('+')}>
    <span>{label}</span><small aria-hidden="true">{display}</small>
  </button>
}

type Props = {
  unit: Unit; documents: Record<string, OpenDocument>; activeFile: string; compilation: CompileState
  locked: boolean; retainedEditable: boolean; debugEditable: boolean; sessionKind: 'run' | 'debug' | null; stopping: boolean; debugBusy: boolean
  breakpoints: Breakpoint[]; runOutput: RunOutput | null; debugView: DebugStatus | null; stdin: string
  onStdin: (text: string) => void; onOpen: (path: string) => void; onEdit: (path: string, text: string) => void
  onBreakpoint: (file: string, line: number) => void; onTargets: (targets: Targets) => void
  onSave: () => void; onReload: () => void; onBuild: () => void; onRun: () => void; onDebug: () => void
  onCloseProject: () => void; closeDisabled: boolean; shortcutsBlocked: boolean
  onStop: () => void; onReset: () => void; onDebugAction: (action: DebugAction) => void
}

export default function Workbench(props: Props) {
  const { t, locale } = useI18n()
  const { unit, documents, activeFile, compilation, locked, retainedEditable, debugEditable, sessionKind, stopping, debugBusy, breakpoints, runOutput, debugView } = props
  const [selectedFrame, setSelectedFrame] = useState(0)
  const hasDirty = Object.values(documents).some(doc => doc.value !== doc.content)
  const paused = sessionKind === 'debug' && !!debugView?.active && debugView.state === 'Paused' && !stopping
  const frame = debugView?.frames.find(frame => frame.level === selectedFrame) ?? debugView?.frames[0]
  const stoppedFile = paused ? debugView.frames[0]?.file : null
  const stoppedLine = paused ? debugView.frames[0]?.line : null
  const canBuild = !locked && !!compilation.gcc && !!compilation.targets.primary
  const canSave = (!locked || retainedEditable) && hasDirty
  const canDebug = canBuild && !!compilation.gdb
  const canStep = paused && !debugBusy
  const canPause = sessionKind === 'debug' && !!debugView?.active && debugView.state === 'Running' && !stopping && !debugBusy
  const canStop = !!sessionKind && !stopping
  const canBreakpoint = !locked || canStep
  const activeEditor = useRef<EditorHandle>(null)
  const targets = compilation.targets
  const buildError = compilation.output?.error ? errorMessage(compilation.output.error, 'Build could not be completed.') : null
  useEffect(() => {
    if (stoppedFile && documents[stoppedFile]) { props.onOpen(stoppedFile); setSelectedFrame(0) }
  }, [stoppedFile, stoppedLine])

  // Capture before Monaco or the WebView handles reserved keys. A layout
  // effect replaces the listener together with the rendered controls, and
  // removes it when switching away from this workbench.
  useLayoutEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing || event.keyCode === 229 || !document.hasFocus()) return
      const shortcut = matchShortcut(event)
      if (!shortcut) return
      event.preventDefault()
      event.stopPropagation()
      if (event.repeat || props.shortcutsBlocked || document.querySelector('dialog[open]')) return
      switch (shortcut) {
        case 'save': if (canSave) props.onSave(); break
        case 'build': if (canBuild) props.onBuild(); break
        case 'run': if (canBuild) props.onRun(); break
        case 'debug':
          if (canStep) props.onDebugAction({ kind: 'continue' })
          else if (canDebug) props.onDebug()
          break
        case 'stop': if (canStop) props.onStop(); break
        case 'step_into': case 'step_over': case 'step_out':
          if (canStep) props.onDebugAction({ kind: shortcut })
          break
        case 'pause': if (canPause) props.onDebugAction({ kind: 'pause' }); break
        case 'breakpoint': if (canBreakpoint) activeEditor.current?.toggleAtCursor(); break
      }
    }
    window.addEventListener('keydown', onKeyDown, true)
    return () => window.removeEventListener('keydown', onKeyDown, true)
  })

  return <section className="editor-panel" aria-label={t('Edit {filename}', { filename: unit.title })}>
    <div className="editor-toolbar unit-title"><h3>{unit.title}</h3><div className="unit-actions"><span className="status">{hasDirty ? t("Unsaved changes") : t("Saved")}</span>{unit.key.kind === 'project' && <button disabled={props.closeDisabled} onClick={props.onCloseProject}>{t("Close project")}</button>}</div></div>
    {unit.key.kind === 'project' && <details className="compile-settings" open={!targets.primary}>
      <summary>{t("Compile sources")}</summary><fieldset disabled={locked}>
        <label htmlFor="primary-source">{t("Main C file")}</label><select id="primary-source" value={targets.primary ?? ''} onChange={event => props.onTargets({ ...targets, primary: event.target.value || null, additional: targets.additional.filter(path => path !== event.target.value) })}>
          <option value="">{t("Choose a main C file")}</option>{unit.files.filter(file => file.name.endsWith('.c')).map(file => <option key={file.relative_path} value={file.relative_path}>{file.name}</option>)}
        </select><p>{t("Additional C files")}</p>
        {unit.files.filter(file => file.name.endsWith('.c') && file.relative_path !== targets.primary).map(file => <label className="check" key={file.relative_path}><input type="checkbox" checked={targets.additional.includes(file.relative_path)} onChange={event => props.onTargets({ ...targets, additional: event.target.checked ? [...targets.additional, file.relative_path] : targets.additional.filter(path => path !== file.relative_path) })} />{file.name}</label>)}
        <p>{t("Include folders")}</p>{unit.directories.map(folder => <label className="check" key={folder.relative_path}><input type="checkbox" checked={targets.includes.includes(folder.relative_path)} onChange={event => props.onTargets({ ...targets, includes: event.target.checked ? [...targets.includes, folder.relative_path] : targets.includes.filter(path => path !== folder.relative_path) })} />{folder.name}</label>)}
      </fieldset></details>}
    <div className="file-tabs" role="tablist" aria-label={t("Source files")}>{unit.files.map(file => <button key={file.relative_path} role="tab" aria-selected={activeFile === file.relative_path} disabled={locked && !documents[file.relative_path]} onClick={() => props.onOpen(file.relative_path)}>{file.name}{documents[file.relative_path] && documents[file.relative_path].value !== documents[file.relative_path].content ? ' *' : ''}</button>)}</div>
    {Object.values(documents).map(doc => <div key={`${doc.relative_path}:${doc.generation}`} hidden={activeFile !== doc.relative_path}><Editor ref={activeFile === doc.relative_path ? activeEditor : undefined} initialValue={doc.value} filename={unit.files.find(file => file.relative_path === doc.relative_path)?.name ?? doc.display_path} readOnly={locked && !debugEditable && !retainedEditable} onChange={value => props.onEdit(doc.relative_path, value)} breakpoints={breakpoints.filter(point => point.file === doc.relative_path).map(point => point.line)} currentLine={paused && frame?.file === doc.relative_path ? frame.line ?? undefined : undefined} onBreakpoint={line => props.onBreakpoint(doc.relative_path, line)} /></div>)}
    {!activeFile && <p className="empty">{t("Choose a source file to edit.")}</p>}
    <p className="hint">{t("Click beside a line number or press F9 in the editor to add or remove a breakpoint. Editing during debugging stops the program and keeps your changes.")}</p>
    <div className="actions">
      <ShortcutButton label={t("Save")} shortcut="save" disabled={!canSave} onClick={props.onSave} />
      <button disabled={locked || !activeFile} onClick={props.onReload}>{t("Reload file")}</button>
      <ShortcutButton label={t("Build")} shortcut="build" disabled={!canBuild} onClick={props.onBuild} />
      <ShortcutButton className="primary" label={t("Run")} shortcut="run" disabled={!canBuild} onClick={props.onRun} />
      <ShortcutButton label={t("Debug")} shortcut="debug" disabled={!canDebug} onClick={props.onDebug} />
      {sessionKind && <ShortcutButton className="stop" label={stopping ? t("Stopping…") : t("Stop")} shortcut="stop" disabled={!canStop} onClick={props.onStop} />}
      {unit.key.kind === 'course' && <button disabled={locked} onClick={props.onReset}>{t("Reset exercise")}</button>}
    </div>
    {!compilation.gcc && <p className="hint">{t("Choose GCC in Settings to build and run. Reading and editing are available without it.")}</p>}
    {!!compilation.gcc && !compilation.gdb && <p className="hint">{t("Choose GDB in Settings to debug.")}</p>}
    <details className="input-panel"><summary>{t("Standard input")}</summary><label htmlFor="stdin">{t("Text to send when the program starts")}</label><textarea id="stdin" rows={3} value={props.stdin} disabled={locked} onChange={event => props.onStdin(event.target.value)} /><p className="hint">{t("Input closes after this text is sent. Running programs have a 30 second time limit.")}</p></details>
    {compilation.output && <section className="output-panel" aria-label={t("Build output")}><h3>{t(compilation.output.success ? 'Build succeeded' : 'Build failed')}</h3>{buildError && <div className="tool-error">{messageText(buildError, t)}{messageDetails(buildError) && <details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{messageDetails(buildError)}</pre></details>}</div>}{compilation.output.stdout && <pre>{compilation.output.stdout}</pre>}{compilation.output.stderr && <pre>{compilation.output.stderr}</pre>}{compilation.output.cleanup_errors.length > 0 && <div className="tool-error">{t('Process cleanup failed.')}<pre>{compilation.output.cleanup_errors.join('\n')}</pre></div>}</section>}
    {runOutput && <section className="output-panel" aria-label={t("Program output")}><h3>{t("Program output")}</h3><p>{runOutput.outcome ? statusText(runOutput.outcome, t) : t('Could not start')}{runOutput.exit_code !== null ? ' · ' + t('Exit code {code}', { code: runOutput.exit_code }) : ''}</p>{runOutput.start_error && <div className="tool-error">{t('Program could not start.')}<details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{runOutput.start_error}</pre></details></div>}<pre>{runOutput.stdout || t("(No standard output)")}</pre>{runOutput.stderr && <><h4>{t("Standard error")}</h4><pre>{runOutput.stderr}</pre></>}{runOutput.process_errors.length > 0 && <div className="tool-error">{t('Program process error.')}<pre>{runOutput.process_errors.join('\n')}</pre></div>}</section>}
    {debugView && <section className="debug-panel" aria-label={t("Debugger")}><div className="editor-toolbar"><h3>{t("Debugger")}</h3><span>{statusText(debugView.state, t)}</span></div>
      <div className="actions">{(['continue', 'step_into', 'step_over', 'step_out'] as const).map((kind, i) => <ShortcutButton key={kind} label={[t("Continue"), t("Step into"), t("Step over"), t("Step out")][i]} shortcut={kind === "continue" ? "debug" : kind} disabled={!canStep} onClick={() => props.onDebugAction({ kind })} />)}<ShortcutButton label={t("Pause")} shortcut="pause" disabled={!canPause} onClick={() => props.onDebugAction({ kind: "pause" })} /></div>
      <div className="debug-details"><section><h4>{t("Variables")}</h4>{paused ? <table><thead><tr><th>{t("Name")}</th><th>{t("Value")}</th></tr></thead><tbody>{debugView.variables.map((variable, index) => <tr key={index}><td>{variable.name}{variable.is_argument ? t(" (argument)") : ''}</td><td>{variable.value ?? t("Unavailable")}</td></tr>)}</tbody></table> : <p className="hint">{t("Variables are available while paused.")}</p>}</section><section><h4>{t("Call stack")}</h4><ul className="stack">{debugView.frames.map(frame => <li key={frame.level}><button disabled={!paused || debugBusy} aria-pressed={selectedFrame === frame.level} onClick={() => { setSelectedFrame(frame.level); if (frame.file && documents[frame.file]) props.onOpen(frame.file); props.onDebugAction({ kind: 'variables', frame: frame.level }) }}>{frame.function ?? t("Unknown function")} · {frame.display_file ?? t("Unknown source")}{frame.line ? `:${frame.line}` : ''}</button></li>)}</ul></section></div>
      <h4>{t("Program output")}</h4><pre>{debugView.stdout || t("(No standard output)")}</pre>{debugView.stderr && <><h4>{t("Standard error")}</h4><pre>{debugView.stderr}</pre></>}
      {debugView.output && <><p>{statusText(debugView.output.outcome, t)}{debugView.output.exit_code !== null ? ' · ' + t('Exit code {code}', { code: debugView.output.exit_code }) : ''}</p>{debugView.output.process_errors.length > 0 && <div className="tool-error">{t('Debugger process error.')}<pre>{debugView.output.process_errors.join('\n')}</pre></div>}</>}
      {debugView.error && <div className="tool-error">{t('Debugger operation failed.')}<details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{debugView.error}</pre></details></div>}<details><summary>{t("Debugger messages")}</summary><pre>{debugView.events.map(event => debugMessage(event, t)).join('\n')}</pre></details>
    </section>}
  </section>
}
