/** What a chat runs on. `isFixed`: the person said so with /route, it is not judged again. */
export type Route = { model: 'sonnet' | 'opus' | 'unset'; isFixed: boolean }

declare module 'claude-code' {
  interface PluginState {
    hub: { route: Shaped<Route> }
  }
}
