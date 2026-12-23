import { en, type MessageKey } from './en'
import { zhTW } from './zh-TW'
import type { Locale } from './locale'
export type { MessageKey }
export function translate(locale: Locale, key: MessageKey, params: Record<string, string | number> = {}): string {
  const source: string = (locale === 'zh-TW' ? zhTW[key] : en[key]) ?? en[key] ?? key
  return source.replace(/\{(\w+)\}/g, (match, name: string) => Object.hasOwn(params, name) ? String(params[name]) : match)
}

export type DisplayMessage = MessageKey | { key: MessageKey; params?: Record<string, string | number>; details?: string }
export function messageText(message: DisplayMessage, t: (key: MessageKey, params?: Record<string, string | number>) => string) {
  return typeof message === 'string' ? t(message) : t(message.key, message.params)
}
