import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown, parseBlocks } from './markdown'

describe('assistant markdown', () => {
  it('splits paragraphs, lists and code', () => {
    const blocks = parseBlocks('Two projects are late:\n\n- **Atlas** (3 overdue)\n- Beacon\n\n1. First\n2. Second\n\n```\nraw\n```')
    expect(blocks.map((b) => b.kind)).toEqual(['p', 'ul', 'ol', 'code'])
  })

  it('renders emphasis and code as elements', () => {
    render(<Markdown source={'Use **bold**, _italic_ and `code`.'} />)
    expect(screen.getByText('bold').tagName).toBe('STRONG')
    expect(screen.getByText('italic').tagName).toBe('EM')
    expect(screen.getByText('code').tagName).toBe('CODE')
  })

  it('never turns model text into markup', () => {
    const { container } = render(<Markdown source={'<img src=x onerror="alert(1)"> <script>alert(1)</script> [site](javascript:alert(1))'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('a')).toBeNull()
    expect(container.textContent).toContain('<script>alert(1)</script>')
  })
})
