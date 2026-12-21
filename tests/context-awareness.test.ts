import { expect, mock, test } from 'claude-code/testing'
import { STEPS, lineFor, nextStep, readingOf } from '../hooks/report'

const WINDOW = 400_000
const COMPACT_AT = 368_000
const SUMMARY: any = [{ role: 'user', text: 'summary', toolUses: [] }]

/** Stands for the engine: one session whose figures the test sets. */
const engine = (on: any, id: string) => {
  const s: any = {
    id,
    tokens: 10_000,
    model: 'model-a',
    window: WINDOW,
    compactAt: COMPACT_AT,
    breakdowns: 0,
    prompt: undefined,
    usage: undefined,
  }
  s.clock = mock.clock(on)
  on('session.id', () => ({ value: s.id }))
  on('session.model', () => ({ value: s.model }))
  on('session.usage', (_: any, e: any) => {
    if (s.usage) return s.usage(e)
    const context: any = { tokens: s.tokens, window: 1_000_000 }
    if (e?.breakdown) {
      s.breakdowns++
      context.breakdown = {
        totalTokens: s.tokens,
        rawMaxTokens: s.window,
        autoCompactThreshold: s.compactAt,
        isAutoCompactEnabled: true,
      }
    }
    return { value: { startedAt: 0, context, rateLimits: [] } }
  })
  on('tool.call', () => ({ result: { ok: true }, text: 'tool output' }))
  on('prompt.submit', (_: any, e: any) => {
    if (s.isBlocked) return { drop: 'blocked' }
    s.prompt = e
    return { text: e.text, context: e.context }
  })
  on('session.compact', () => ({ messages: SUMMARY }))
  return s
}

const at = (percentOfWay: number) => Math.round((COMPACT_AT * percentOfWay) / 100)
const call = async ($: any, extra = {}) =>
  await $.tool.call({ tool: 'Bash', command: 'ls', ...extra })

const submit = async ($: any, text: string) => await $.prompt.submit({ text })

test('one line per step, and none between steps', async ($, on) => {
  const s = engine(on, 'steps')
  const seen: number[] = []
  for (let p = 1; p <= 99; p++) {
    s.tokens = at(p)
    const lines = (await call($)).context ?? []
    expect(lines.length <= 1).toBe(true)
    if (lines.length) seen.push(p)
  }
  // A full measurement waits for 1% of the window, so a line may come
  // a little after its step, never before it.
  expect(seen.length).toBe(STEPS.length)
  STEPS.forEach((step, i) => {
    expect(seen[i]! >= step && seen[i]! <= step + 2).toBe(true)
  })
})

test('the line holds the engine\'s own figures', async ($, on) => {
  const s = engine(on, 'figures')
  s.tokens = 200_000
  expect((await call($)).context).toEqual([
    'Your context window as of the last request, newest input not counted: 200,000 of 400,000 tokens used (50%). Auto-compaction at 368,000 (92%), 168,000 tokens away.',
  ])
})

test('the tool result itself is left as it was', async ($, on) => {
  const s = engine(on, 'result')
  s.tokens = at(60)
  const ran = await call($)
  expect(ran.result).toEqual({ ok: true })
  expect(ran.context?.length).toBe(1)
})

test('a jump over several steps gives one line', async ($, on) => {
  const s = engine(on, 'jump')
  s.tokens = at(10)
  expect((await call($)).context).toBeUndefined()
  s.tokens = at(91)
  expect((await call($)).context?.length).toBe(1)
  s.tokens = at(93)
  expect((await call($)).context).toBeUndefined()
})

test('tool calls that finish together give one line', async ($, on) => {
  const s = engine(on, 'parallel')
  s.tokens = at(70)
  const all = await Promise.all([call($), call($), call($), call($)])
  expect(all.flatMap(r => r.context ?? []).length).toBe(1)
  expect(s.breakdowns).toBe(1)
})

test('an unchanged counter costs no second measurement', async ($, on) => {
  const s = engine(on, 'cheap')
  s.tokens = at(40)
  for (let i = 0; i < 20; i++) await call($)
  expect(s.breakdowns).toBe(1)
})

test('a prompt carries the line when a step was passed without tools', async ($, on) => {
  const s = engine(on, 'prompt')
  s.tokens = at(52)
  await submit($, 'go on')
  expect(s.prompt.text).toBe('go on')
  expect(s.prompt.context?.length).toBe(1)
  await submit($, 'and on')
  expect(s.prompt.context).toBeUndefined()
})

test('a compaction re-arms the steps', async ($, on) => {
  const s = engine(on, 'compact')
  s.tokens = at(66)
  expect((await call($)).context?.length).toBe(1)
  await $.session.compact({ trigger: 'auto', messages: SUMMARY } as any)
  // Between the compaction and the next response there is no figure.
  s.tokens = undefined
  expect((await call($)).context).toBeUndefined()
  // Same step as before: only the reset can bring the line back.
  s.tokens = at(66)
  expect((await call($)).context?.length).toBe(1)
})

test('a precomputed, skipped or subagent compaction re-arms nothing', async ($, on) => {
  const s = engine(on, 'compact-not')
  s.tokens = at(66)
  await call($)
  await $.session.compact({ trigger: 'precompute', messages: SUMMARY } as any)
  await $.session.compact({ trigger: 'auto', agentId: 'a1', messages: SUMMARY } as any)
  expect((await call($)).context).toBeUndefined()
})

test('a clear drop re-arms the steps, a small dip does not', async ($, on) => {
  const s = engine(on, 'drop')
  s.tokens = at(66)
  expect((await call($)).context?.length).toBe(1)
  s.tokens = at(62)
  expect((await call($)).context).toBeUndefined()
  s.tokens = at(67)
  expect((await call($)).context).toBeUndefined()
  s.tokens = at(12)
  expect((await call($)).context).toBeUndefined()
  s.tokens = at(31)
  expect((await call($)).context?.length).toBe(1)
})

test('another session id starts from zero (/clear, resume)', async ($, on) => {
  const s = engine(on, 'first')
  s.tokens = at(66)
  expect((await call($)).context?.length).toBe(1)
  expect((await call($)).context).toBeUndefined()
  s.id = 'second'
  expect((await call($)).context?.length).toBe(1)
})

test('a subagent gets no line and uses none up', async ($, on) => {
  const s = engine(on, 'subagent')
  s.tokens = at(80)
  expect((await call($, { agentId: 'a1' })).context).toBeUndefined()
  expect((await call($)).context?.length).toBe(1)
})

test('context other hooks attached is kept, ahead of the line', async ($, on) => {
  on('tool.call', { tool: 'Read' }, () => ({ result: {}, context: ['theirs'] }) as any)
  const s = engine(on, 'others')
  s.tokens = at(55)
  const ran = await ($ as any).tool.call({ tool: 'Read', file_path: '/x' })
  expect(ran.context?.[0]).toBe('theirs')
  expect(ran.context?.length).toBe(2)
})

test('broken input: the tool call and the prompt go through, with no line', async ($, on) => {
  const s = engine(on, 'broken')
  const context = (breakdown: unknown) => ({
    value: { startedAt: 0, rateLimits: [], context: { tokens: 300_000, window: 1e6, breakdown } },
  })
  const answers: Array<() => unknown> = [
    () => { throw new Error('no usage') },
    () => ({ value: undefined }),
    () => ({ value: {} }),
    () => ({ value: { context: {} } }),
    () => context(undefined),
    () => context({}),
    () => context({ totalTokens: NaN, rawMaxTokens: 0, isAutoCompactEnabled: true }),
    () => context({ totalTokens: 'x', rawMaxTokens: null, isAutoCompactEnabled: false }),
    () => context({ totalTokens: 3e5, rawMaxTokens: 4e5, isAutoCompactEnabled: true }),
  ]
  for (const [i, answer] of answers.entries()) {
    s.id = `broken-${i}`
    s.usage = answer
    const ran = await call($)
    expect(ran.result).toEqual({ ok: true })
    expect(ran.context).toBeUndefined()
    await submit($, `prompt ${i}`)
    expect(s.prompt.text).toBe(`prompt ${i}`)
    expect(s.prompt.context).toBeUndefined()
  }
})

test('a measurement that hangs does not hold the tool result back', async ($, on) => {
  const s = engine(on, 'hang')
  s.usage = () => new Promise(() => {})
  let ran: any
  const pending = call($).then(r => (ran = r))
  await s.clock.settle()
  expect(ran).toBeUndefined()
  await s.clock.advance(1_000)
  await pending
  expect(ran.result).toEqual({ ok: true })
  expect(ran.context).toBeUndefined()
})

test('a line that came too late is given at the next request, not lost', async ($, on) => {
  const s = engine(on, 'late')
  s.tokens = at(66)
  let release: any
  const usual = () => ({
    value: {
      startedAt: 0,
      rateLimits: [],
      context: {
        tokens: s.tokens,
        window: 1_000_000,
        breakdown: {
          totalTokens: s.tokens,
          rawMaxTokens: WINDOW,
          autoCompactThreshold: COMPACT_AT,
          isAutoCompactEnabled: true,
        },
      },
    },
  })
  s.usage = (e: any) =>
    e?.breakdown ? new Promise(r => (release = () => r(usual()))) : usual()
  const pending = call($)
  await s.clock.settle()
  await s.clock.advance(1_000)
  expect((await pending).context).toBeUndefined()
  release()
  await s.clock.settle()
  s.usage = undefined
  s.tokens = at(68)
  expect((await call($)).context?.length).toBe(1)
})

test('a line on a prompt that was refused is given again', async ($, on) => {
  const s = engine(on, 'dropped')
  s.isBlocked = true
  s.tokens = at(66)
  await submit($, 'one')
  s.isBlocked = false
  await submit($, 'two')
  expect(s.prompt.text).toBe('two')
  expect(s.prompt.context?.length).toBe(1)
})

test('a switch to a model with a smaller window is noticed at once', async ($, on) => {
  const s = engine(on, 'switch')
  s.window = 1_000_000
  s.compactAt = 967_000
  s.tokens = 150_000
  expect((await call($)).context).toBeUndefined()
  s.model = 'model-b'
  s.window = 200_000
  s.compactAt = 167_000
  const [line] = (await call($)).context ?? []
  expect(line).toContain('150,000 of 200,000')
})

test('a refused tool call stays as it is', async ($, on) => {
  on('tool.call', { tool: 'Write' }, () => ({ deny: 'no' }))
  const s = engine(on, 'refused')
  s.tokens = at(55)
  const ran = await ($ as any).tool.call({ tool: 'Write', file_path: '/x', content: '' })
  expect(ran.deny).toBe('no')
  expect((await call($)).context?.length).toBe(1)
})

test('wording: the hint comes near the limit only, and never says to stop', () => {
  const r = (p: number) => ({ used: at(p), window: WINDOW, compactAt: COMPACT_AT })
  for (const step of STEPS) {
    const line = lineFor(r(step), step)
    expect(line.includes('next steps')).toBe(step >= 85)
    expect(line.includes('\n')).toBe(false)
    expect(line.length < 400).toBe(true)
  }
  expect(lineFor(r(101), 95)).toContain('0 tokens away')
  const off = { used: 380_000, window: WINDOW, compactAt: undefined }
  expect(lineFor(off, 95)).toContain('Auto-compaction is off.')
})

test('with auto-compaction off the steps count towards the whole window', () => {
  const r = readingOf({ totalTokens: 200_000, rawMaxTokens: WINDOW, isAutoCompactEnabled: false })
  expect(r).toEqual({ used: 200_000, window: WINDOW, compactAt: undefined })
  expect(nextStep(30, r!)).toEqual({ step: 50, isDue: true })
})
