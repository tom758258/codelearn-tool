import { getCurrentWindow } from '@tauri-apps/api/window'
export type ThemePreference = 'system' | 'light' | 'dark'
export type EffectiveTheme = 'light' | 'dark'
export const themeKey = 'codelearn-tool.theme'
export function readTheme(): ThemePreference {
  try {
    const value = localStorage.getItem(themeKey)
    if (value === 'light' || value === 'dark' || value === 'system') return value
  } catch { /* Storage may be unavailable. */ }
  return 'system'
}
export function systemTheme(): MediaQueryList | null {
  try { return typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null }
  catch { return null }
}
export function effectiveTheme(preference: ThemePreference): EffectiveTheme {
  return preference === 'system' ? (systemTheme()?.matches ? 'dark' : 'light') : preference
}
export function applyTheme(theme: EffectiveTheme) {
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#182331' : '#f4f6f8')
}
export async function nativeTheme(preference: ThemePreference) {
  try { await getCurrentWindow().setTheme(preference === 'system' ? null : preference) }
  catch { /* Platform may not support native window theme. Keep WebView theme. */ }
}
