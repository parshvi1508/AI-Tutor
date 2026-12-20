import { useState } from 'react'
import type { AnswerSummary, QuizQuestion } from '../../lib/types'

type PageAction = { onPage: (page: number) => void }

function Pages({ pages, onPage }: PageAction & { pages: number[] }) {
  return <>{[...new Set(pages)].map(page => (
    <button key={page} className="mr-2 py-1 text-violet underline" onClick={() => onPage(page)}>Page {page}</button>
  ))}</>
}

function Quiz({ questions, onPage }: PageAction & { questions: QuizQuestion[] }) {
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const score = questions.filter((q, i) => answers[i] === q.correct_answer).length
  return <section className="space-y-4">
    {questions.map((q, i) => (
      <fieldset key={i} className="space-y-2">
        <legend className="font-bold">{i + 1}. {q.question}</legend>
        {q.options.map(option => (
          <button key={option} disabled={i in answers} aria-pressed={answers[i] === option}
            className="block w-full rounded-xl border border-line p-3 text-left enabled:hover:border-violet aria-pressed:bg-lavender/40"
            onClick={() => setAnswers(prev => ({ ...prev, [i]: option }))}>{option}</button>
        ))}
        {i in answers && <div role="status" className="rounded-xl bg-mint p-3">
          <strong>{answers[i] === q.correct_answer ? 'Correct' : 'Correct answer — ' + q.correct_answer}</strong>
          <p>{q.explanation}</p>
          <Pages pages={q.page_references} onPage={onPage} />
        </div>}
      </fieldset>
    ))}
    <p role="status">Score {score} / {questions.length} · {Object.keys(answers).length} answered</p>
    {Object.keys(answers).length === questions.length &&
      <button className="underline" onClick={() => setAnswers({})}>Try again</button>}
  </section>
}

export function AnswerDetails({ result, onPage }: PageAction & { result?: AnswerSummary }) {
  return <>
    {!!result?.quiz_questions?.length && <Quiz questions={result.quiz_questions} onPage={onPage} />}
    {result?.ocr_confidence_warnings?.map((warning, i) =>
      <p key={i} className="rounded-lg bg-peach/25 p-2 text-sm">{warning}</p>)}
    <details className="space-y-3 text-sm wrap-anywhere">
      <summary className="cursor-pointer font-bold text-violet">Inspect Answer</summary>
      {!result?.evidence ? <p>No inspection data was saved for this answer.</p> : <>
        <p>Retrieval · {result.retrieval_strategy} · {result.evidence.length} excerpts</p>
        <p>Valid cited pages · <Pages pages={result.citations?.flatMap(c => c.page_numbers) ?? []} onPage={onPage} /></p>
        {!!result.invalid_pages?.length && <p>Removed page references · {result.invalid_pages.join(', ')}</p>}
        <h4 className="font-bold">Claim checks</h4>
        <p>A matching page alone does not verify a claim. Heuristic checks use text patterns. Ranking scores are not probabilities. A zero can also mean the ranker did not run.</p>
        {!result.claim_verifications?.length && <p>No cited claims checked.</p>}
        {result.claim_verifications?.map((claim, i) => <div key={i} className="rounded-lg bg-ivory p-3">
          <strong>{claim.status === 'contradictory' ? 'contradicted' : claim.status}</strong> · {claim.method.replace('_', ' ')} · p. {claim.page_numbers.join(', ')}
          <p>{claim.claim}</p>
          {claim.evidence_text && <blockquote className="mt-1 border-l-2 border-violet pl-2">{claim.evidence_text}</blockquote>}
        </div>)}
        <h4 className="font-bold">Evidence supplied to the tutor</h4>
        {result.evidence.map(source => <article key={source.chunk_id} className="space-y-1 border-t border-line pt-2">
          <strong>{[source.chapter, source.parent_heading].filter((v,i,a) => v && a.indexOf(v) === i).join(' · ')}</strong>
          <div><Pages pages={source.source_pages} onPage={onPage} />
            {result.retrieval_scores?.filter(s => s.chunk_id === source.chunk_id).map(s => (
              <p key={s.chunk_id} className="font-mono text-xs">
                RRF {s.rrf_score.toPrecision(4)} · Semantic {s.semantic_score?.toPrecision(4)} · Keyword {s.keyword_score?.toPrecision(4)} · Reranker {s.cross_encoder_score?.toPrecision(4)}
              </p>
            ))}</div>
          {!!source.low_ocr_pages.length && <p className="bg-peach/25">Check scan quality on page {source.low_ocr_pages.join(', ')}.</p>}
          <blockquote className="whitespace-pre-wrap font-reading">{source.content}</blockquote>
        </article>)}
      </>}
    </details>
  </>
}
