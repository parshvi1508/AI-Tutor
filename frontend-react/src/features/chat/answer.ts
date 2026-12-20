import type { AnswerSummary } from '../../lib/types'
import type { Message } from './conversations'

const SECTION = /^##\s*(answer|explanation|example|follow[- ]?up)\s*$/gim

type Sections = Pick<Message, 'text' | 'explanation' | 'example' | 'followUp'>

/** Splits partially streamed model output into the sections the finished
 * answer will have, so the layout does not jump when the stream ends. */
export function parseDraft(raw: string): Sections {
  const sections: Sections = { text: '' }
  const marks = [...raw.matchAll(SECTION)]
  // A header still being typed ("## Expl") should not flash up as text.
  const body = (start: number, end?: number) => raw.slice(start, end).replace(/\n#{1,2}[^\n]*$/, '').trim()
  if (marks.length === 0) return { text: /^#{0,2}\s*\w*$/.test(raw) && raw.startsWith('#') ? '' : body(0) }

  marks.forEach((mark, i) => {
    const text = body(mark.index + mark[0].length, marks[i + 1]?.index)
    const name = mark[1].toLowerCase()
    if (name === 'answer') sections.text = text
    else if (name === 'example') sections.example = text
    else if (name === 'explanation') {
      sections.explanation = text.split('\n').map((l) => l.replace(/^\s*[-•*]\s+/, '').trim()).filter(Boolean)
    } else sections.followUp = text
  })
  return sections
}

export const fromSummary = (s: AnswerSummary, draft: Message): Message => ({
  ...draft,
  state: undefined,
  result: s,
  mode: s.mode,
  citations: s.citations ?? draft.citations,
  text: s.answer ?? draft.text,
  explanation: s.explanation ?? draft.explanation,
  example: s.example === undefined ? draft.example : s.example,
  followUp: s.follow_up_question === undefined ? draft.followUp : s.follow_up_question,
  grounding: s.grounding_status,
})

/** Turns "[Page 3]" / "【Pages 3】" into Markdown links that the renderer draws
 * as citation buttons. */
export const linkPages = (text: string) =>
  text.replace(/\s*[[【]\s*(?:pages?|pp?\.)\s*(\d+)[^\]】]{0,40}[\]】]/gi, ' [p. $1](#page-$1)')

/** Plain, speakable text: no Markdown, citations or raw LaTeX. */
export function toSpeech(m: Message): string {
  return [m.text, ...(m.explanation ?? []), m.example ?? '']
    .join('\n')
    .replace(/[[【]\s*(?:pages?|pp?\.)[^\]】]*[\]】]/gi, '')
    .replace(/```[\s\S]*?```/g, ' a code sample. ')
    .replace(/\$\$?[^$]+\$\$?|\\\(.*?\\\)|\\\[[\s\S]*?\\\]/g, ' an equation ')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^\s*(?:#+|[-*•]|\d+\.)\s+/gm, '')
    .replace(/[*_`#|]/g, '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => (/[.!?:;]$/.test(line) ? line : `${line}.`))
    .join(' ')
}
