import type { EngineInterface, Register } from 'claude-code'
import { lineFor, nextStep, readingOf } from './report'

// The full measurement runs only after the free token counter has moved by this
// share of the window, so most tool calls cost one counter read.
const REMEASURE_SHARE = 0.01

// If a measurement ever hangs, the tool result or prompt goes on without it.
const TIMEOUT_MS = 1_000

type Progress = {
  sessionId: string
  /** The model last measured for: another one can have another window. */
  model: string
  /** The free counter's value at the last full measurement. */
  measuredAt: number | undefined
  /** How far the counter must move from there before the next one. */
  interval: number
  /** The last step reported in this window; 0 for none. */
  step: number
}

/** A line that is due, and the step to record once it is on its way. */
type Due = { line: string; step: number; previous: number; progress: Progress }

// One per Claude Code process. A process has one main conversation at a time,
// and the session id tells when /clear or a resume put another in its place.
let progress = fresh('', '')

function fresh(sessionId: string, model: string): Progress {
  return { sessionId, model, measuredAt: undefined, interval: 0, step: 0 }
}

async function measure($: EngineInterface): Promise<Due | undefined> {
  const [sessionId, model, { context }] = await Promise.all([
    $.session.id(),
    $.session.model(),
    $.session.usage(),
  ])
  if (sessionId !== progress.sessionId) progress = fresh(sessionId, model)
  if (model !== progress.model) {
    progress.model = model
    progress.measuredAt = undefined
  }

  // No figure until the first response of a fresh or just compacted window.
  const { tokens } = context
  if (tokens === undefined) return undefined

  const { measuredAt, interval } = progress
  if (
    measuredAt !== undefined &&
    (tokens === measuredAt || Math.abs(tokens - measuredAt) < interval)
  ) {
    return undefined
  }
  // Set before the next await: of several tool calls that finish together,
  // one measures and the others return above.
  const mine = progress
  mine.measuredAt = tokens

  // 'summary' estimates locally; 'full' would send token-count requests.
  const usage = await $.session.usage({ breakdown: 'summary' })
  const reading = readingOf(usage.context.breakdown)
  // A compaction or /clear in the meantime made this measurement stale.
  if (!reading || mine !== progress) return undefined

  // The window that is compacted, which can be smaller than the model's own.
  mine.interval = reading.window * REMEASURE_SHARE
  const { step, isDue } = nextStep(mine.step, reading)
  if (isDue) {
    const line = lineFor(reading, step)
    return { line, step, previous: mine.step, progress: mine }
  }
  mine.step = step
  return undefined
}

/** The line that is due, or undefined. Never throws, never waits for long. */
async function takeDue($: EngineInterface): Promise<Due | undefined> {
  const timer = new AbortController()
  try {
    const due = await Promise.race([
      measure($),
      $.clock.sleep(TIMEOUT_MS, { signal: timer.signal }).then(() => undefined),
    ])
    // Recorded here and not in `measure`: a line that came after the timeout
    // was never given, so its step has to stay due.
    if (due) due.progress.step = due.step
    return due
  } catch {
    return undefined
  } finally {
    timer.abort()
  }
}

export const register: Register = on => {
  // Inside a turn: the line follows a tool result, as a PostToolUse hook's does.
  on('tool.call', async ($, e, next) => {
    const ran = await next(e)
    if (
      // A subagent has a window of its own; these figures are the main one's.
      e.agentId !== undefined ||
      // Another mod's own call: the engine passes no context on from it.
      next.origin.plugin !== 'engine' ||
      ran.deny !== undefined
    ) {
      return ran
    }
    const due = await takeDue($)
    return due ? { ...ran, context: [...(ran.context ?? []), due.line] } : ran
  })

  // Between turns: covers replies that grew the context without a tool call.
  on('prompt.submit', async ($, e, next) => {
    // The engine takes no additions to a prompt it made itself.
    if (e.isMeta) return next(e)
    const due = await takeDue($)
    if (!due) return next(e)
    const result = await next({ ...e, context: [...(e.context ?? []), due.line] })
    // Refused (by a settings hook, say): the line went with it, so give it again.
    if (result.drop !== undefined && due.progress.step === due.step) {
      due.progress.step = due.previous
      due.progress.measuredAt = undefined
    }
    return result
  })

  on('session.compact', async (_$, e, next) => {
    const result = await next(e)
    const isMainReplaced =
      e.agentId === undefined &&
      e.trigger !== 'precompute' &&
      result.skip === undefined
    if (isMainReplaced) {
      progress = fresh(progress.sessionId, progress.model)
    }
    return result
  })
}
