export type LearningPanel = 'discussion' | 'notes' | 'ai' | 'glossary'

export interface GlossaryTermView {
  termId: string
  term: string
  description: string
  source: 'INSTRUCTOR' | 'MATERIAL'
  sourceLabel: string
  aliases: string[]
  occurrenceCount: number
}
