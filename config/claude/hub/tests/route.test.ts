import { expect, test } from 'claude-code/testing'

// Each hook here stands for the engine beneath the plugin; `says` is what Haiku answers.
type Kit = Parameters<Extract<Parameters<typeof test>[1], (...args: never[]) => unknown>>
async function chat($: Kit[0], on: Kit[1], says: () => string, isInteractive = true) {
  const ran: string[] = []
  let judged = 0
  on('command.register', () => ({ value: { command: 'route' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('model.complete', () => {
    judged++
    const usage = { input_tokens: 1, output_tokens: 1, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 }

    return { value: { isAnswered: true as const, text: says(), usage } }
  })
  on('turn.step', async function* (_, e) {
    ran.push(e.model)

    return { turnId: e.turnId, index: e.index, answer: '', toolUses: [], stopReason: 'end_turn' } as never
  })
  await $.session.start({ cwd: '/', surface: isInteractive ? 'terminal' : null, isInteractive })
  const say = async (text: string, model = 'claude-opus-5-6', agentId?: string) => {
    await $.turn.start({ text, turnId: 't', agentId })
    for (const index of [0, 1]) {
      for await (const _ of $.turn.step({ turnId: 't', index, model, messageCount: 1, agentId })) void _
    }

    return ran.splice(0)
  }

  return { say, judged: () => judged }
}

test('easy goes to Sonnet, moves up once, never down', async ($, on) => {
  let says = 'sonnet'
  const c = await chat($, on, () => says)
  expect(await c.say('what is a flake')).toEqual(['sonnet', 'sonnet'])
  says = 'opus'
  expect(await c.say('find the race')).toEqual(['claude-opus-5-6', 'claude-opus-5-6'])
  says = 'sonnet'
  expect(await c.say('thanks')).toEqual(['claude-opus-5-6', 'claude-opus-5-6'])
  expect(c.judged()).toBe(2)
})

test('no clear answer keeps the chat model', async ($, on) => {
  const c = await chat($, on, () => 'hmm')
  expect(await c.say('x')).toEqual(['claude-opus-5-6', 'claude-opus-5-6'])
})

test('another model, a subagent and claude -p are left alone', async ($, on) => {
  const c = await chat($, on, () => 'sonnet')
  expect(await c.say('x', 'claude-haiku-5-5')).toEqual(['claude-haiku-5-5', 'claude-haiku-5-5'])
  expect(await c.say('x', 'claude-opus-5-6', 'a1')).toEqual(['claude-opus-5-6', 'claude-opus-5-6'])
  expect(c.judged()).toBe(0)
})

test('claude -p is not routed', async ($, on) => {
  const c = await chat($, on, () => 'sonnet', false)
  expect(await c.say('x')).toEqual(['claude-opus-5-6', 'claude-opus-5-6'])
})
