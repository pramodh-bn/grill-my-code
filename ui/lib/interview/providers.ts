import type { Provider } from './types'

export interface ProviderDefinition {
  id: Provider
  title: string
  summary: string
}

export const PROVIDERS: ProviderDefinition[] = [
  {
    id: 'nebius',
    title: 'Shipmas · Nebius',
    summary: 'Use Nebius Token Factory for the Merry Shipmas demo.',
  },
  {
    id: 'fireworks',
    title: 'Nexus · Fireworks',
    summary: 'Use Fireworks Nexus for the Ultra-fast Buildathon demo.',
  },
]

export function getProvider(id: Provider) {
  return PROVIDERS.find((provider) => provider.id === id) ?? PROVIDERS[0]
}
