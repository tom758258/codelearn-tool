import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { localeKey, readLocale, type Locale } from './locale'
import { translate, type MessageKey } from './index'
import { applyTheme, effectiveTheme, nativeTheme, readTheme, systemTheme, themeKey, type EffectiveTheme, type ThemePreference } from '../theme'
type Context = {
  locale: Locale; setLocale: (locale: Locale) => void
  theme: ThemePreference; setTheme: (theme: ThemePreference) => void
  effective: EffectiveTheme; unsaved: boolean
  t: (key: MessageKey, params?: Record<string, string | number>) => string
}
const I18n = createContext<Context | null>(null)
export function useI18n(): Context {
  const value = useContext(I18n)
  if (!value) throw new Error('Missing I18nProvider')
  return value
}
export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, changeLocale] = useState(readLocale)
  const [theme, changeTheme] = useState(readTheme)
  const [effective, setEffective] = useState(() => effectiveTheme(theme))
  const [localeUnsaved, setLocaleUnsaved] = useState(false)
  const [themeUnsaved, setThemeUnsaved] = useState(false)
  function setLocale(value: Locale) {
    changeLocale(value)
    try { localStorage.setItem(localeKey, value); setLocaleUnsaved(false) } catch { setLocaleUnsaved(true) }
  }
  function setTheme(value: ThemePreference) {
    changeTheme(value)
    try { localStorage.setItem(themeKey, value); setThemeUnsaved(false) } catch { setThemeUnsaved(true) }
  }
  useEffect(() => { document.documentElement.lang = locale }, [locale])
  useEffect(() => {
    function refresh() { const next = effectiveTheme(theme); applyTheme(next); setEffective(next) }
    refresh()
    const query = theme === 'system' ? systemTheme() : null
    query?.addEventListener?.('change', refresh)
    return () => query?.removeEventListener?.('change', refresh)
  }, [theme])
  // Serialize native updates so an older asynchronous result never wins a later preference.
  useEffect(() => { queueNativeTheme(theme) }, [theme])
  return <I18n.Provider value={{ locale, setLocale, theme, setTheme, effective, unsaved: localeUnsaved || themeUnsaved, t: (key, params) => translate(locale, key, params) }}>{children}</I18n.Provider>
}
let nativeUpdate = Promise.resolve()
function queueNativeTheme(preference: ThemePreference) {
  nativeUpdate = nativeUpdate.then(() => nativeTheme(preference))
}
