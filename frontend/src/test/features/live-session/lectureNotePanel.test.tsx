import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import LectureNotePanel from '@/features/live-session/LectureNotePanel'
import type { LectureNoteView } from '@/features/live-session/liveSessionService.interface'

function note(overrides: Partial<LectureNoteView> = {}): LectureNoteView {
  return {
    coveredThroughSequence: 21,
    topics: [
      { topicId: 'topic-1', title: '필터 체인', keyPoints: ['순서가 결과를 바꾼다', '인증은 컨텍스트에 담긴다'] },
    ],
    markdown: [
      '## 필터 체인',
      '',
      '요청은 필터 체인을 순서대로 지나며 인증 결과가 보안 컨텍스트에 저장됨.',
      '',
      '### 동작 원리',
      '',
      '- **필터 순서** — 앞선 필터의 `Authentication` 결과가 뒤 필터의 입력이 됨.',
      '- 인증 성공 결과가 현재 요청의 컨텍스트에 담김.',
    ].join('\n'),
    status: 'CAPTURING',
    updatedAt: '2026-08-02T21:00:00+09:00',
    ...overrides,
  }
}

describe('AI 실시간 강의 노트 패널', () => {
  it('서버가 준 Markdown을 제목, 개요, 역할별 항목으로 그린다', () => {
    render(<LectureNotePanel live note={note()} />)

    expect(screen.getByRole('heading', { name: '필터 체인' })).toBeInTheDocument()
    expect(screen.getByText(/요청은 필터 체인을 순서대로 지나며/).tagName).toBe('P')
    expect(screen.getByRole('heading', { name: '동작 원리' })).toBeInTheDocument()
    const label = screen.getByText('필터 순서')
    expect(label.tagName).toBe('STRONG')
    expect(label.closest('li')?.parentElement?.tagName).toBe('UL')
    expect(screen.getByText('Authentication').tagName).toBe('CODE')
    expect(screen.getByText('1개 주제')).toBeInTheDocument()
  })

  it('주제 metadata가 있어도 Markdown이 비었으면 빈 상태를 그린다', () => {
    render(<LectureNotePanel live note={note({ markdown: '  \n ' })} />)

    expect(screen.getByText(/아직 정리된 노트가 없습니다/)).toBeInTheDocument()
  })

  it('주제 metadata 파싱에 실패해도 보존된 Markdown은 그린다', () => {
    render(<LectureNotePanel live note={note({ topics: [], markdown: '## 보존된 노트' })} />)

    expect(screen.getByRole('heading', { name: '보존된 노트' })).toBeInTheDocument()
    expect(screen.getByText('0개 주제')).toBeInTheDocument()
  })

  it('끝난 강의에서 노트가 없으면 기다리라고 하지 않는다', () => {
    render(<LectureNotePanel live={false} note={note({ topics: [], markdown: '' })} />)

    expect(screen.getByText(/노트가 만들어지지 않았습니다/)).toBeInTheDocument()
    expect(screen.queryByText(/정리하고 있어요/)).not.toBeInTheDocument()
  })

  it('정제가 끝나면 더 자란다고 하지 않는다', () => {
    render(<LectureNotePanel live note={note({ status: 'REFINED' })} />)

    // 계속 기다리게 두면 안 된다 — REFINED 뒤에는 새 주제가 추가되지 않는다.
    expect(screen.queryByText(/정리하고 있어요/)).not.toBeInTheDocument()
    expect(screen.getByText(/한 번 더 정리했습니다/)).toBeInTheDocument()
  })

  it('아직 아무것도 못 받았어도 깨지지 않는다', () => {
    render(<LectureNotePanel live note={null} />)
    expect(screen.getByText('0개 주제')).toBeInTheDocument()
  })

  it('계약 밖 HTML과 외부 링크는 활성 요소로 그리지 않는다', () => {
    render(<LectureNotePanel live note={note({
      markdown: [
        '## 안전한 노트',
        '',
        '[외부 링크](https://example.com)',
        '',
        '<script>노출되면 안 되는 내용</script>',
        '',
        '<img src="https://example.com/a.png" alt="노출되면 안 되는 이미지">',
      ].join('\n'),
    })} />)

    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(screen.getByText('외부 링크')).toBeInTheDocument()
    expect(screen.queryByText(/노출되면 안 되는/)).not.toBeInTheDocument()
  })
})
