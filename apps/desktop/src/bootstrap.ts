import './appearance-init'
import './styles.css'
import { readLocale } from './i18n/locale'

// Monaco's bundled ESM localization is initialized at module load. It cannot
// safely replace already-registered commands and widgets during a live switch.
// Load the local language pack before importing any editor code.
if (readLocale() === 'zh-TW') {
  try { await import('monaco-editor/nls/lang/zh-tw.js') }
  catch { /* Keep the installed Monaco English UI if resources are unavailable. */ }
}
await import('./main')
