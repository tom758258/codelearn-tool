import assert from 'node:assert/strict'
import { test } from 'node:test'
import { detectLocale, localeKey, readLocale } from '../src/i18n/locale.ts'
import { en } from '../src/i18n/en.ts'
import { zhTW } from '../src/i18n/zh-TW.ts'
import { effectiveTheme, readTheme, themeKey } from '../src/theme.ts'

function storage(values) {
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem(key) { if (values === null) throw new Error('storage unavailable'); return values[key] ?? null },
  } })
}
function system(dark) {
  Object.defineProperty(globalThis, 'matchMedia', { configurable: true, value: dark === null ? undefined : () => ({ matches: dark }) })
}

test('detects Traditional Chinese without treating Simplified Chinese as Traditional', () => {
  for (const language of ['zh-TW', 'zh-Hant', 'zh-Hant-TW', 'ZH-hant-HK']) assert.equal(detectLocale([language]), 'zh-TW')
  for (const language of ['zh-CN', 'zh-Hans-TW', 'ja-JP', 'en-US']) assert.equal(detectLocale([language]), 'en')
  assert.equal(detectLocale([]), 'en')
})

test('stored locale wins and invalid/unavailable storage falls back safely', () => {
  storage({ [localeKey]: 'zh-TW' })
  assert.equal(readLocale(), 'zh-TW')
  storage({ [localeKey]: 'en' })
  assert.equal(readLocale(), 'en')
  storage({ [localeKey]: 'invalid' })
  assert.equal(readLocale(), detectLocale(navigator.languages))
  storage(null)
  assert.equal(readLocale(), detectLocale(navigator.languages))
})

test('theme preference and system color are independent; missing storage/media have safe fallbacks', () => {
  storage({ [themeKey]: 'dark' })
  system(false)
  assert.equal(readTheme(), 'dark')
  assert.equal(effectiveTheme(readTheme()), 'dark')
  storage({ [themeKey]: 'unknown' })
  assert.equal(readTheme(), 'system')
  assert.equal(effectiveTheme(readTheme()), 'light')
  system(true)
  assert.equal(effectiveTheme('system'), 'dark')
  assert.equal(effectiveTheme('light'), 'light')
  system(null)
  storage(null)
  assert.equal(readTheme(), 'system')
  assert.equal(effectiveTheme('system'), 'light')
  assert.equal(effectiveTheme('dark'), 'dark')
})

test('English and Traditional Chinese have matching keys and parameters', () => {
  const parameters = value => [...value.matchAll(/\{(\w+)\}/g)].map(match => match[1]).sort()
  assert.deepEqual(Object.keys(zhTW).sort(), Object.keys(en).sort())
  for (const key of Object.keys(en)) {
    assert.ok(zhTW[key].trim(), key)
    assert.deepEqual(parameters(zhTW[key]), parameters(en[key]), key)
  }
})
