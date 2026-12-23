import { en, type MessageKey } from './en'
import { zhTW } from './zh-TW'
import type { Locale } from './locale'
export type { MessageKey }
export function translate(locale: Locale, key: MessageKey, params: Record<string, string | number> = {}): string {
  const dictionary = locale === 'zh-TW' ? zhTW : en
  const source = typeof key === 'string' && Object.hasOwn(dictionary, key) && typeof dictionary[key] === 'string'
    ? dictionary[key] : typeof key === 'string' && Object.hasOwn(en, key) && typeof en[key] === 'string' ? en[key] : typeof key === 'string' ? key : en['Operation could not be completed.']
  return source.replace(/\{(\w+)\}/g, (match, name: string) => params != null && Object.hasOwn(params, name) && (typeof params[name] === 'string' || typeof params[name] === 'number') ? String(params[name]) : match)
}

export type DisplayMessage = MessageKey | { key: MessageKey; params?: Record<string, string | number>; details?: string }
export function messageText(message: DisplayMessage, t: (key: MessageKey, params?: Record<string, string | number>) => string) {
  return typeof message === 'string' ? t(message) : t(message.key, message.params)
}

export function messageDetails(message: DisplayMessage): string | undefined {
  return typeof message === 'string' ? undefined : message.details
}
