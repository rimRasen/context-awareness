import type { SessionContextBreakdown } from 'claude-code'

/** What one report needs, all of it measured by Claude Code itself. */
export type Reading = {
  used: number
  window: number
  /** Token count at which auto-compaction runs; undefined when it is off. */
  compactAt: number | undefined
}

// Percent of the way to auto-compaction (of the whole window when it is off).
// Denser near the end, where the number changes what is sensible to do next.
export const STEPS = [30, 50, 65, 75, 85, 90, 95] as const

// From this step on, the line carries its one hint.
const HINT_FROM = 85

// The count can dip a little between requests. Only a clear drop (a compaction,
// a rewind) re-arms the steps, so a dip at a boundary never repeats a line.
const DROP_MARGIN = 5

const isCount = (n: unknown): n is number =>
  typeof n === 'number' && Number.isFinite(n) && n > 0

/** The reading, or undefined when the figures are missing or make no sense. */
export const readingOf = (
  b: Partial<SessionContextBreakdown> | undefined,
): Reading | undefined => {
  if (!b || !isCount(b.totalTokens) || !isCount(b.rawMaxTokens)) return undefined
  if (!b.isAutoCompactEnabled) {
    return { used: b.totalTokens, window: b.rawMaxTokens, compactAt: undefined }
  }
  // On, but the point is unknown: say nothing rather than something wrong.
  if (!isCount(b.autoCompactThreshold)) return undefined
  return {
    used: b.totalTokens,
    window: b.rawMaxTokens,
    compactAt: b.autoCompactThreshold,
  }
}

const progressOf = (r: Reading): number => (r.used / (r.compactAt ?? r.window)) * 100

const highestStep = (progress: number): number =>
  STEPS.reduce((top: number, step) => (progress >= step ? step : top), 0)

/** Given the last step reported (0: none), the step now and whether to report. */
export const nextStep = (
  last: number,
  r: Reading,
): { step: number; isDue: boolean } => {
  const progress = progressOf(r)
  const step = highestStep(progress)
  if (step > last) return { step, isDue: true }
  if (progress < last - DROP_MARGIN) return { step, isDue: false }
  return { step: last, isDue: false }
}

const count = (n: number): string =>
  String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ',')

const percent = (part: number, whole: number): number =>
  Math.round((part / whole) * 100)

export const lineFor = (r: Reading, step: number): string => {
  // The figures date from the last request: the tool result or prompt that this
  // line comes with is not in them yet, and can be large.
  const used = `Your context window as of the last request, newest input not counted: ${count(r.used)} of ${count(r.window)} tokens used (${percent(r.used, r.window)}%).`
  const isNear = step >= HINT_FROM

  if (r.compactAt === undefined) {
    return `${used} Auto-compaction is off.${
      isNear ? ' Good moment to have decisions and next steps written in the project\'s own notes.' : ''
    }`
  }

  const left = Math.max(0, r.compactAt - r.used)
  const until = `Auto-compaction at ${count(r.compactAt)} (${percent(r.compactAt, r.window)}%), ${count(left)} tokens away.`
  return isNear
    ? `${used} ${until} Work continues automatically after it, so carry on as planned; decisions and next steps written in the project's own notes survive it in full.`
    : `${used} ${until}`
}
