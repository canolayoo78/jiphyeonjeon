import { useRef, useState, type ChangeEvent } from 'react'

/**
 * 고른 이미지. 미리보기는 data URL로 즉시 보여 주고, 실제 업로드는 폼을 저장할 때 원본 파일로 한다 —
 * 등록만 하고 저장하지 않은 이미지가 스토리지에 남지 않도록.
 */
export interface CurriculumImageSelection {
  file: File
  previewUrl: string
}

interface CurriculumImageFieldProps {
  id: string
  /** 미리보기에 쓸 URL. 새로 고른 이미지의 data URL이거나, 이미 저장된 이미지의 서버 URL. */
  previewUrl: string | null
  onChange: (selection: CurriculumImageSelection | null) => void
  /**
   * 삭제를 서버에 반영할 수 없을 때의 안내 문구. 주면 삭제 버튼은 그대로 보이되 누르면 이 문구만
   * 띄우고 상태를 건드리지 않는다 — 지우면 헛된 "저장됨"이 뜨기 때문이다(PATCH가 null을 "변경 안 함"으로
   * 처리해 서버 이미지가 남는다). 삭제 API가 생기면 호출부에서 이 prop만 떼면 clearImage 경로로 돌아온다.
   */
  removalUnsupportedReason?: string
}

const MAX_IMAGE_SIZE = 5 * 1024 * 1024

export default function CurriculumImageField({
  id,
  previewUrl,
  onChange,
  removalUnsupportedReason,
}: CurriculumImageFieldProps) {
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  /**
   * 삭제할 때 input.value까지 비운다 — 안 비우면 브라우저가 "같은 값"이라 change를 안 쏘고,
   * 방금 지운 그 파일을 다시 고를 수 없다.
   */
  const clearImage = () => {
    setError('')
    setNotice('')
    if (inputRef.current) inputRef.current.value = ''
    onChange(null)
  }

  const removeImage = () => {
    if (removalUnsupportedReason) {
      setNotice(removalUnsupportedReason)
      return
    }
    clearImage()
  }

  const selectImage = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return

    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setError('JPG, PNG, WebP 이미지만 등록할 수 있습니다.')
      event.target.value = ''
      return
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('대표 이미지는 5MB 이하로 등록해 주세요.')
      event.target.value = ''
      return
    }

    const reader = new FileReader()
    reader.onload = () => {
      setError('')
      setNotice('')
      if (typeof reader.result === 'string') {
        onChange({ file, previewUrl: reader.result })
      } else {
        onChange(null)
      }
    }
    reader.onerror = () => setError('이미지를 읽지 못했습니다. 다시 선택해 주세요.')
    reader.readAsDataURL(file)
  }

  return (
    <div className="curriculum-image-field">
      <label className="curriculum-image-preview" htmlFor={id}>
        {previewUrl ? <img src={previewUrl} alt="대표 이미지 미리보기" /> : <div><span>IMAGE</span><strong>대표 이미지 등록</strong><small>클릭해 이미지 선택 · 16:9 권장</small></div>}
      </label>
      {/*
        등록·삭제는 눌러야 하는 것으로 보여야 한다 — 예전엔 미리보기 클릭이 유일한 등록 경로였고
        삭제는 ghost(투명 배경·투명 테두리)라 그냥 글자로 읽혔다. 둘 다 테두리 있는 버튼으로 세운다.
      */}
      <div className="curriculum-image-field__actions">
        <input ref={inputRef} id={id} aria-label="대표 이미지 등록" type="file" accept="image/jpeg,image/png,image/webp" onChange={selectImage} />
        <label className="button button--outline" htmlFor={id}>{previewUrl ? '이미지 변경' : '이미지 등록'}</label>
        {previewUrl && <button className="button button--outline button--danger" type="button" onClick={removeImage}>이미지 삭제</button>}
      </div>
      <p>JPG, PNG, WebP · 최대 5MB · 목록과 상세 카드에 사용됩니다.</p>
      {error && <small role="alert">{error}</small>}
      {notice && <small className="curriculum-image-field__notice" role="status">{notice}</small>}
    </div>
  )
}
