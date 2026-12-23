import { useI18n } from './i18n/I18nProvider'
import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import type { Root, RootContent } from 'hast'
import { invoke } from './i18n/errors'

type Location = { course: string; chapter: string; block: string }

function CourseImage({ location, reference, alt }: { location: Location; reference: string; alt: string }) {
  const { t } = useI18n()
  const [source, setSource] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setSource(''); setError('')
    void invoke<number[]>('get_course_image', { key: location.course, chapter: location.chapter, block: location.block, reference })
      .then(bytes => {
        // Only the host-validated local raster bytes become an image URL.
        const data = Uint8Array.from(bytes)
        const mime = data[0] === 137 ? 'image/png' : data[0] === 255 ? 'image/jpeg' : data[0] === 71 ? 'image/gif' : 'image/webp'
        const reader = new FileReader()
        reader.onload = () => { if (active) setSource(String(reader.result)) }
        reader.readAsDataURL(new Blob([data], { type: mime }))
      }).catch(cause => { if (active) setError(String(cause)) })
    return () => { active = false }
  }, [location.course, location.chapter, location.block, reference])
  return source ? <img src={source} alt={alt} /> : <span className={error ? 'image-error' : 'hint'}>{error ? `${t('Image could not be loaded')}: ${alt || t('Image')} — ${error}` : t('Loading {name}…', { name: alt || t('Image') })}</span>
}

function headingText(node: RootContent): string {
  if (node.type === 'text') return node.value
  if (node.type === 'element') return node.children.map(headingText).join('')
  return ''
}

// Use the Markdown renderer's existing HTML tree, not a second parser: fenced
// examples and ordinary nested text cannot masquerade as section headings.
function questionHeadings(section: string) {
  return (tree: Root) => {
    let inSection = false
    for (const node of tree.children) {
      if (node.type !== 'element') continue
      if (node.tagName === 'h1' || node.tagName === 'h2') {
        inSection = node.tagName === 'h2' && headingText(node) === section
      } else if (inSection && node.tagName === 'h3' && /^(?:Q[1-4]|Challenge)｜\s*\S/u.test(headingText(node))) {
        node.properties.className = ['question-heading']
      }
    }
  }
}

export default function CourseText({ location, courseId, text }: { location: Location; courseId: string; text: string }) {
  const section = courseId === 'c-foundations' && (location.block === 'practice' ? '題目' : location.block === 'review' ? '詳細解答（Detailed Solutions）' : null)
  return <div className="course-text"><Markdown skipHtml rehypePlugins={section ? [[questionHeadings, section]] : []} components={{
    img: ({ src, alt }) => <CourseImage location={location} reference={typeof src === 'string' ? src : ''} alt={alt ?? ''} />,
    a: ({ children, href }) => <span className="reading-link" title={href}>{children}{href ? ` (${href})` : ''}</span>,
  }}>{text}</Markdown></div>
}
