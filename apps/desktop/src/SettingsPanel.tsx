import type { Locale } from './i18n/locale'
import type { ThemePreference } from './theme'
import { useI18n } from './i18n/I18nProvider'
import { useState } from 'react'
import { invoke } from './i18n/errors'
import { open } from '@tauri-apps/plugin-dialog'
import type { DisplayMessage } from './i18n'
import type { CompileState, Preferences, Settings, Tool } from './types'
import ToolchainSetup from './ToolchainSetup'

type Props = {
  settings: Settings; compilation: CompileState; locked: boolean; ready: boolean
  perform: (action: () => Promise<void>, label?: DisplayMessage) => Promise<void>
  onCompilation: (value: CompileState) => void; onApply: (preferences: Preferences) => Promise<void>
}

export function AppearanceSettings() {
  const { locale, setLocale, theme, setTheme, unsaved, t } = useI18n()
  return <section className="settings appearance-settings"><h2>{t('Appearance')}</h2>
    <div className="appearance-fields">
      <div><label htmlFor="appearance-language">{t('Language')}</label><select id="appearance-language" value={locale} onChange={event => setLocale(event.target.value as Locale)}><option value="en">English</option><option value="zh-TW">繁體中文</option></select></div>
      <div><label htmlFor="appearance-theme">{t('Theme')}</label><select id="appearance-theme" value={theme} onChange={event => setTheme(event.target.value as ThemePreference)}><option value="system">{t('System')}</option><option value="light">{t('Light')}</option><option value="dark">{t('Dark')}</option></select></div>
    </div>
    <p className="hint">{t('Monaco built-in language follows the appearance language at startup. Restart the app to update its built-in menus and search controls after a language change.')}</p>
    {unsaved && <p role="status" className="tool-error">{t('Appearance preference could not be saved. Your selection is active for this session.')}</p>}
  </section>
}
export default function SettingsPanel({ settings, compilation, locked, ready, perform, onCompilation, onApply }: Props) {
  const { t, locale } = useI18n()
  const [draft, setDraft] = useState(settings.preferences)
  const [tool, setTool] = useState<Tool>('GCC')
  const [toolPath, setToolPath] = useState('')
  function browse(key: keyof Preferences) {
    void perform(async () => {
      const path = await open({ directory: true, multiple: false, title: t("Choose directory") })
      if (path !== null) setDraft(value => ({ ...value, [key]: path }))
    })
  }
  return <div className="settings-page"><AppearanceSettings />
    <section className="settings"><h2>{t("Workspace and temporary files")}</h2><p className="hint">{t("Courses, exercises, and projects are saved in your workspace. Changing it keeps existing files in place.")}</p>
      <fieldset disabled={locked}>{(['workspace_root', 'temp_root'] as const).map(key => <div className="path-setting" key={key}><label htmlFor={key}>{key === 'workspace_root' ? t("Workspace folder") : t("Temporary folder")}</label><div className="actions"><input id={key} value={draft[key] ?? ''} placeholder={key === 'workspace_root' ? settings.default_workspace_root : settings.default_temp_root} onChange={event => setDraft(value => ({ ...value, [key]: event.target.value || null }))} /><button onClick={() => browse(key)}>{t("Browse")}</button><button onClick={() => setDraft(value => ({ ...value, [key]: null }))}>{t("Use default")}</button></div></div>)}<button onClick={() => void perform(() => onApply(draft))}>{t("Apply folders")}</button></fieldset>
      <p className="resolved">{t('Workspace')}: {settings.resolved_workspace_root ?? t("Unavailable")}</p><p className="resolved">{t('Temporary files')}: {settings.resolved_temp_root ?? t("Unavailable")}</p>
    </section>
    <section className="toolchain-panel"><h2>{t("Compiler and debugger")}</h2><p>{t("Choose installed tools. Your choices are saved and checked again when the app starts.")}</p><p className="resolved">GCC: {compilation.gcc?.path ?? t("Not selected")}</p><p className="resolved">GDB: {compilation.gdb?.path ?? t("Not selected")}</p>
      <fieldset disabled={locked || !ready}><div className="actions"><button onClick={() => void perform(async () => { onCompilation(await invoke<CompileState>('discover_toolchains')) }, 'Checking installed tools…')}>{t("Find installed tools")}</button><select aria-label={t("Tool")} value={tool} onChange={event => setTool(event.target.value as Tool)}><option>GCC</option><option>GDB</option></select><input aria-label={t("Tool executable path")} value={toolPath} onChange={event => setToolPath(event.target.value)} placeholder={t("Absolute path to the executable")} /><button onClick={() => void perform(async () => { const path = await open({ directory: false, multiple: false, title: t('Choose {tool}', { tool }) }); if (path) setToolPath(path) })}>{t("Browse")}</button><button disabled={!toolPath} onClick={() => void perform(async () => { onCompilation(await invoke<CompileState>('validate_toolchain', { tool, path: toolPath })) }, { key: 'Checking {tool}…', params: { tool } })}>{t("Check tool")}</button></div></fieldset>
      <ul className="tools">{compilation.candidates.map(candidate => <li key={candidate.id}><div><strong>{candidate.tool}</strong><p>{candidate.path}</p><p>{candidate.version}</p>{candidate.error && <div className="tool-error">{t('Tool validation failed.')}<details open={locale === 'en'}><summary>{t('Technical details')}</summary><pre>{candidate.error}</pre></details></div>}{candidate.details && <details><summary>{t("Validation details")}</summary><pre>{candidate.details}</pre></details>}</div><button disabled={locked || !candidate.usable} onClick={() => void perform(async () => { onCompilation(await invoke<CompileState>('select_toolchain', { id: candidate.id })) })}>{t('Use {tool}', { tool: candidate.tool })}</button></li>)}</ul>
    </section>
    <ToolchainSetup locked={locked} ready={ready} perform={perform} />
  </div>
}
