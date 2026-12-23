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

// Node's TypeScript stripping does not resolve Vite's extensionless imports.
// Resolve only our local translation module imports for these focused tests.
test('translation and error identities reject inherited keys and malformed parameters', async () => {
  const { registerHooks } = await import('node:module')
  const hook = registerHooks({ resolve(specifier, context, nextResolve) {
    if (context.parentURL?.includes('/src/i18n/') && /^\.\/[^.]+$/.test(specifier)) {
      return nextResolve(specifier + '.ts', context)
    }
    return nextResolve(specifier, context)
  } })
  try {
    const { translate } = await import('../src/i18n/index.ts')
    const { errorMessage } = await import('../src/i18n/errors.ts')
    for (const key of ['constructor', 'toString', '__proto__', 'unknown']) {
      assert.equal(translate('zh-TW', key), key)
      const raw = `[codelearn:${key}] Unknown backend detail`
      assert.deepEqual(errorMessage(raw), { key: 'Operation could not be completed.', details: raw })
    }
    assert.equal(translate('zh-TW', 'Exit code {code}', Object.create({ code: 2 })), '結束代碼 {code}')
    assert.equal(translate('zh-TW', 'Exit code {code}', { code: {} }), '結束代碼 {code}')
    const malformed = '[codelearn:document-external-change] {"path":null}'
    assert.equal(errorMessage(malformed).details, malformed)
    const path = 'C:/中文 {code} <html> file.c'
    const message = errorMessage('[codelearn:document-external-change] ' + JSON.stringify({ path }))
    assert.equal(message.params.path, path)
    assert.ok(translate('zh-TW', message.key, message.params).includes(path))
  } finally {
    hook.deregister()
  }
})
