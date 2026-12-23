import { useI18n } from './i18n/I18nProvider'
import { useState } from 'react'
import { invoke } from './i18n/errors'
import { open } from '@tauri-apps/plugin-dialog'
import type { DisplayMessage } from './i18n'
import type { Tool } from './types'

type Assessment = {
  root: string
  gcc_version: string | null
  gdb_version: string | null
  selected: Tool[]
  preview: { repository: string; name: string; version: string; installed_version: string | null }[]
  preview_error: string | null
  installation_block: string
}
type Props = {
  locked: boolean
  ready: boolean
  perform: (action: () => Promise<void>, label?: DisplayMessage) => Promise<void>
}

export default function ToolchainSetup({ locked, ready, perform }: Props) {
  const { t, locale } = useI18n()
  const [root, setRoot] = useState('')
  const [assessment, setAssessment] = useState<Assessment | null>(null)
  const [tools, setTools] = useState<Tool[]>([])
  const [error, setError] = useState('')
  // Changing either input invalidates the old preview immediately.
  const [previewCurrent, setPreviewCurrent] = useState(false)
  function changeRoot(value: string) {
    setRoot(value); setAssessment(null); setTools([]); setPreviewCurrent(false); setError('')
  }
  function check(selected: Tool[] | null) {
    void perform(async () => {
      setAssessment(null); setPreviewCurrent(false); setError('')
      try {
        const result = await invoke<Assessment>('assess_toolchain_setup', { root: root.trim() || null, tools: selected })
        setAssessment(result); setRoot(result.root); setTools(result.selected); setPreviewCurrent(true)
      } catch (cause) { setError(String(cause)) }
    }, 'Checking MSYS2 and installed tools…')
  }
  return <section className="toolchain-panel">
    <h2>{t("Toolchain setup (Windows)")}</h2>
    <p>{t("Use working tools already on your computer first. MSYS2 UCRT64 checks are read-only; Linux setup will be added later.")}</p>
    <p>{t('Need MSYS2? Copy the official guide address into your browser:')} <code>https://www.msys2.org/</code>. {t('For manual updates:')} <code>https://www.msys2.org/docs/updating/</code>. {t('Complete setup there, then return here and check again.')}</p>
    <details><summary>{t("Manual GCC / GDB installation")}</summary><p>{t("After following the official update instructions, open the MSYS2 UCRT64 terminal. Run the command for each tool you need and review pacman's proposed changes before confirming. Manual package operations may change existing packages.")}</p><pre>pacman -S --needed mingw-w64-ucrt-x86_64-gcc{'\n'}pacman -S --needed mingw-w64-ucrt-x86_64-gdb</pre><p>{t("Return here and check again, then explicitly choose a validated tool.")}</p></details>
    <fieldset disabled={locked || !ready}>
      <label htmlFor="msys2-root">{t("MSYS2 directory")}</label>
      <div className="actions"><input id="msys2-root" value={root} placeholder={`C:\\msys64 (${t('Default')})`} onChange={event => changeRoot(event.target.value)} />
        <button onClick={() => void perform(async () => { const path = await open({ directory: true, multiple: false, title: t("Choose MSYS2 directory") }); if (path) changeRoot(path) })}>{t("Browse")}</button>
        <button onClick={() => changeRoot('')}>{t("Use default")}</button>
        <button onClick={() => check(null)}>{error ? t("Retry check") : t("Check MSYS2")}</button>
      </div>
      {assessment && <>
        <p>{t('GCC package')}: {assessment.gcc_version ?? t("Not installed")}</p>
        <p>{t('GDB package')}: {assessment.gdb_version ?? t("Not installed")}</p>
        <p className="hint">{t("Tools are checked by default only when neither a working tool in CodeLearn nor the package in this MSYS2 is known. Choose GCC and GDB individually to inspect a preview.")}</p>
        {(['GCC', 'GDB'] as const).map(tool => <label className="check" key={tool}><input type="checkbox" checked={tools.includes(tool)} onChange={event => { setTools(value => event.target.checked ? [...value, tool] : value.filter(item => item !== tool)); setPreviewCurrent(false) }} />{tool}</label>)}
        <button onClick={() => check(tools)}>{t("Refresh package preview")}</button>
      </>}
    </fieldset>
    {error && <div role="alert" className="tool-error"><p>{t("MSYS2 could not be checked. Review the directory and official setup instructions, then retry.")}</p><details open={locale === 'en'}><summary>{t("Technical details")}</summary><pre>{error}</pre></details></div>}
    {assessment && <>
      <p className="tool-error" role="status">{t('Automatic installation is unavailable because the package preview cannot guarantee that existing packages will remain unchanged. Follow the official MSYS2 instructions, then check again. This app does not install or modify packages.')}</p>
      {previewCurrent ? <>
        {assessment.preview_error && <div role="alert" className="tool-error"><p>{t("Preview unavailable. Resolve the problem in MSYS2, then retry the check.")}</p><details open={locale === 'en'}><summary>{t("Technical details")}</summary><pre>{assessment.preview_error}</pre></details></div>}
        {!assessment.preview_error && <>
          <p className="hint">{t("Advisory package preview only. It does not include a reliable list of removals or replacements and cannot authorize installation.")}</p>
          {assessment.preview.length ? <table><caption>{t("Requested tools and resolved dependencies")}</caption><thead><tr><th>{t("Repository / package")}</th><th>{t("Version")}</th><th>{t("Assessment")}</th></tr></thead><tbody>{assessment.preview.map(pkg => <tr key={pkg.name}><td>{pkg.repository} / {pkg.name}</td><td>{pkg.version}</td><td>{pkg.installed_version ? t('Existing package ({version}) — changes prohibited', { version: pkg.installed_version }) : t("New package — would require confirmation")}</td></tr>)}</tbody></table> : <p>{t("No package additions were listed.")}</p>}
        </>}
      </> : <p role="status">{t("Selection changed. Refresh the preview to see the selected packages.")}</p>}
      <p>{t("Detected GCC/GDB executables are checked using the existing tool validation. Review the candidates above and explicitly choose Use GCC / Use GDB. Package presence alone does not mean a tool is usable.")}</p>
    </>}
  </section>
}
