import test, { after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

const server = await createServer({ server: { middlewareMode: true, hmr: false }, optimizeDeps: { noDiscovery: true } })
after(() => server.close())
const load = path => server.ssrLoadModule('/src/features/' + path)

test('file picker accepts supported formats and rejects bad sizes and extensions', async () => {
  const { checkDocument } = await load('library/useUpload.ts')
  for (const ext of ['pdf', 'JPG', 'jpeg', 'png', 'tiff', 'TIF']) {
    assert.equal(checkDocument({ name: 'book.' + ext, size: 1 }), null)
  }
  assert.ok(checkDocument({ name: 'book.jpg.exe', size: 1 }))
  assert.ok(checkDocument({ name: 'book.pdf', size: 0 }))
  assert.ok(checkDocument({ name: 'book.png', size: 105000000 }))
})

test('final answer replaces drafts and keeps its own evidence after reload', async () => {
  const { fromSummary } = await load('chat/answer.ts')
  const { saveConversation, loadConversation } = await load('chat/conversations.ts')
  const values = new Map()
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    setItem: (k,v) => values.set(k,v), getItem: k => values.get(k)
  } })
  const messages = ['first', 'second'].map(content => fromSummary({ answer: 'final', example: null,
    evidence: [{ content }] }, { id: content, text: 'draft', example: 'discard', state: 'writing' }))
  saveConversation('doc', { messages })
  const saved = loadConversation('doc').messages
  assert.deepEqual(saved.map(m => m.result.evidence[0].content), ['first','second'])
  assert.equal(saved[0].text, 'final')
  assert.equal(saved[0].example, null)
})

test('quiz hides feedback before a choice and displays actual inspection sources', async () => {
  const { AnswerDetails } = await load('chat/AnswerDetails.tsx')
  const result = { quiz_questions: [{ question: 'Which?', options: ['A','B','C','D'], correct_answer: 'C', explanation: 'hidden solution' }],
    evidence: [{ chunk_id: 'a', source_pages: [7], low_ocr_pages: [7], content: 'actual excerpt', chapter: 'Chapter One' }],
    claim_verifications: [{ method: 'semantic', status: 'contradictory', page_numbers: [7] }] }
  const html = renderToStaticMarkup(createElement(AnswerDetails, { result }))
  for (const label of ['Inspect Answer', 'actual excerpt', 'Chapter One', 'Check scan quality on page 7', 'contradicted', 'Score 0 / 1']) assert.ok(html.includes(label), label)
  assert.ok(!html.includes('hidden solution'))
})

test('playback preserves sentence order', async () => {
  const { splitForPlayback } = await load('voice/useSpeech.ts')
  const text = 'Read these three sentences. '.repeat(16).trim()
  const parts = splitForPlayback(text)
  assert.ok(parts.length > 1)
  assert.equal(parts.join(' '), text)
})

test('file signatures match the chosen format', async () => {
  const { checkSignature } = await load('library/useUpload.ts')
  const file = new File([new Uint8Array([73,73,42,0])], 'scan.tif')
  await checkSignature(file)
  await assert.rejects(checkSignature(new File([file], 'scan.png')), /extension/)
})

test('interrupted SSE does not invent a done event', async () => {
  const { readEvents } = await server.ssrLoadModule('/src/lib/sse.ts')
  const events = []
  const body = new Blob(['event: llm_chunk\ndata: {"text":"draft"}\n\nevent: done\ndata: {']).stream()
  for await (const e of readEvents(body)) events.push(e.event)
  assert.deepEqual(events, ['llm_chunk'])
})

async function mount(t, component, props) {
  const { JSDOM } = await import('jsdom')
  const dom = new JSDOM('<div id="root"></div>', { url: 'http://localhost' })
  const { act } = await import('react')
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  globalThis.window = dom.window
  globalThis.document = dom.window.document
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: dom.window.localStorage })
  const { createRoot } = await import('react-dom/client')
  const root = createRoot(document.getElementById('root'))
  t.after(async () => {
    await act(async () => root.unmount())
    dom.window.close()
    delete globalThis.window
    delete globalThis.document
    delete globalThis.localStorage
  })
  await act(async () => root.render(createElement(component, props)))
  return async label => {
    const button = [...document.querySelectorAll('button')].find(b => (b.getAttribute('aria-label') || b.textContent.trim()) === label)
    assert.ok(button, label)
    await act(async () => button.click())
  }
}

test('quiz checks a choice once, explains it, resets and opens the cited page locally', async t => {
  const { AnswerDetails } = await load('chat/AnswerDetails.tsx')
  const result = { quiz_questions: [{ question: 'Capital?', options: ['Paris', 'Rome', 'Lima', 'Oslo'],
    correct_answer: 'Paris', explanation: 'Paris is the capital of France.', page_references: [4] }], evidence: [] }
  let page
  const network = t.mock.method(globalThis, 'fetch', async () => { throw new Error('unexpected request') })
  const click = await mount(t, AnswerDetails, { result, onPage: value => { page = value } })
  await click('Rome')
  assert.match(document.body.textContent, /Paris is the capital/)
  await click('Paris')
  assert.match(document.body.textContent, /Score 0 \/ 1/)
  await click('Page 4')
  assert.equal(page, 4)
  await click('Try again')
  await click('Paris')
  assert.match(document.body.textContent, /Score 1 \/ 1/)
  document.querySelector('summary').click()
  assert.equal(network.mock.callCount(), 0)
})

test('Kokoro audio pauses, resumes and stops', async t => {
  const { SpeechControls } = await load('voice/SpeechControls.tsx')
  const { api } = await server.ssrLoadModule('/src/lib/api.ts')
  t.mock.method(api, 'synthesize', async () => new Blob(['audio']))
  let paused = false
  globalThis.Audio = class {
    play() { paused = false; return Promise.resolve() }
    pause() { paused = true }
  }
  t.after(() => { delete globalThis.Audio })
  const click = await mount(t, SpeechControls, { text: 'Hello.' })
  await click('Listen')
  await click('Pause')
  assert.equal(paused, true)
  await click('Resume')
  assert.equal(paused, false)
  await click('Stop reading')
  assert.equal(paused, true)
  assert.match(document.body.textContent, /Listen/)
})

test('transcript cancellation aborts Whisper and ignores late results', async t => {
  const { useRecorder } = await load('voice/useRecorder.ts')
  const { api } = await server.ssrLoadModule('/src/lib/api.ts')
  const { act } = await import('react')
  let pending, signal, recorder, heard
  t.mock.method(api, 'transcribe', (_, s) => { signal = s; return new Promise(resolve => { pending = resolve }) })
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: {
    getUserMedia: async () => ({ getTracks: () => [] })
  } })
  globalThis.AudioContext = class {
    createAnalyser() { return { fftSize: 2 } }
    createMediaStreamSource() { return { connect() {} } }
    close() {}
  }
  globalThis.MediaRecorder = class {
    static isTypeSupported() { return true }
    start() { this.state = 'recording' }
    stop() { this.state = 'inactive'; this.onstop?.() }
  }
  t.after(() => { delete globalThis.MediaRecorder; delete globalThis.AudioContext; delete navigator.mediaDevices })
  function Recorder() {
    recorder = useRecorder(value => { heard = value })
    return null
  }
  await mount(t, Recorder, {})
  await act(async () => recorder.start())
  await act(async () => recorder.stop())
  assert.equal(recorder.state, 'transcribing')
  await act(async () => recorder.cancel())
  assert.ok(signal.aborted)
  await act(async () => pending({ text: 'late' }))
  assert.equal(heard, undefined)
  assert.equal(recorder.state, 'idle')
})
