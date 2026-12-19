import 'katex/dist/katex.min.css'
import { memo } from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { linkPages } from './answer'

// The model often writes LaTeX as \( \) and \[ \]; remark-math reads $ and $$.
const normalizeMath = (text: string) =>
  text.replace(/\\\[([\s\S]*?)\\\]/g, (_, tex) => `\n$$\n${tex.trim()}\n$$\n`).replace(/\\\((.*?)\\\)/g, '$$$1$$')

/** Model output. Raw HTML is not rendered: textbook text is untrusted input. */
const Markdown = memo(function Markdown({ text, onPage }: { text: string; onPage: (page: number) => void }) {
  return (
    <div className="prose-answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          img: () => null,
          a({ href, children }) {
            const page = href?.match(/^#page-(\d+)$/)?.[1]
            if (!page) {
              return (
                <a href={href} target="_blank" rel="noreferrer">
                  {children}
                </a>
              )
            }
            return (
              <button
                type="button"
                data-page={page}
                aria-label={`Open textbook page ${page}`}
                onClick={() => onPage(Number(page))}
                className="mx-0.5 rounded-md bg-lavender/30 px-1.5 font-mono text-[0.8em] text-violet transition duration-150 hover:bg-lavender/60"
              >
                {children}
              </button>
            )
          },
        }}
      >
        {normalizeMath(linkPages(text))}
      </ReactMarkdown>
    </div>
  )
})

export default Markdown
