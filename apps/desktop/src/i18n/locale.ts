export type Locale = 'en' | 'zh-TW'
export const localeKey = 'codelearn-tool.locale'
export function detectLocale(languages: readonly string[] = []): Locale {
  for (const language of languages) {
    const parts = language.toLowerCase().split('-')
    if (parts[0] === 'zh' && (parts.includes('hant') || (!parts.includes('hans') && ['tw', 'hk', 'mo'].some(part => parts.includes(part))))) return 'zh-TW'
    if (parts[0] === 'en' || parts[0] === 'zh') return 'en'
  }
  return 'en'
}
export function readLocale(): Locale {
  try {
    const value = localStorage.getItem(localeKey)
    if (value === 'en' || value === 'zh-TW') return value
  } catch { /* Storage may be unavailable. */ }
  return detectLocale(typeof navigator === 'undefined' ? [] : navigator.languages?.length ? navigator.languages : navigator.language ? [navigator.language] : [])
}
