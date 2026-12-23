import { readLocale } from './i18n/locale'
import { applyTheme, effectiveTheme, readTheme } from './theme'
document.documentElement.lang = readLocale()
applyTheme(effectiveTheme(readTheme()))
