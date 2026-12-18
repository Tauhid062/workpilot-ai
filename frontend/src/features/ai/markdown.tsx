import { Fragment, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/**
 * A small Markdown renderer for assistant answers.
 *
 * It builds React elements and never sets raw HTML, so model output can't
 * inject markup or scripts. It covers what the assistant writes: paragraphs,
 * headings, bullet and numbered lists, fenced code, **bold**, *italic*,
 * _italic_ and `code`. Links are shown as plain text on purpose.
 */

type Block =
  | { kind: 'p'; text: string }
  | { kind: 'h'; level: number; text: string }
  | { kind: 'ul' | 'ol'; items: string[] }
  | { kind: 'code'; text: string }

export function parseBlocks(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  const blocks: Block[] = []
  let para: string[] = []
  const flush = () => {
    if (para.length) blocks.push({ kind: 'p', text: para.join(' ') })
    para = []
  }
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (line.trim().startsWith('```')) {
      flush()
      const body: string[] = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith('```')) body.push(lines[i++])
      blocks.push({ kind: 'code', text: body.join('\n') })
      continue
    }
    if (!line.trim()) {
      flush()
      continue
    }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line)
    if (heading) {
      flush()
      blocks.push({ kind: 'h', level: heading[1].length, text: heading[2] })
      continue
    }
    const bullet = /^\s*[-*•]\s+(.*)$/.exec(line)
    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(line)
    if (bullet || numbered) {
      flush()
      const kind = bullet ? 'ul' : 'ol'
      const last = blocks[blocks.length - 1]
      const text = (bullet ?? numbered)![1]
      if (last && last.kind === kind) last.items.push(text)
      else blocks.push({ kind, items: [text] })
      continue
    }
    para.push(line.trim())
  }
  flush()
  return blocks
}

const INLINE = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g

export function renderInline(text: string): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (!part) return null
    if (part.startsWith('`') && part.endsWith('`') && part.length > 1)
      return <code key={i} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">{part.slice(1, -1)}</code>
    if (part.startsWith('**') && part.endsWith('**') && part.length > 3) return <strong key={i}>{part.slice(2, -2)}</strong>
    if ((part.startsWith('*') && part.endsWith('*')) || (part.startsWith('_') && part.endsWith('_')))
      if (part.length > 2) return <em key={i}>{part.slice(1, -1)}</em>
    return <Fragment key={i}>{part}</Fragment>
  })
}

export function Markdown({ source, className }: { source: string; className?: string }) {
  return (
    <div className={cn('space-y-2 text-sm leading-relaxed', className)}>
      {parseBlocks(source).map((b, i) => {
        if (b.kind === 'h') return <p key={i} className="font-semibold">{renderInline(b.text)}</p>
        if (b.kind === 'code')
          return <pre key={i} className="overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs">{b.text}</pre>
        if (b.kind === 'p') return <p key={i}>{renderInline(b.text)}</p>
        const List = b.kind
        return (
          <List key={i} className={cn('space-y-1 pl-5', b.kind === 'ul' ? 'list-disc' : 'list-decimal')}>
            {b.items.map((item, j) => <li key={j}>{renderInline(item)}</li>)}
          </List>
        )
      })}
    </div>
  )
}
