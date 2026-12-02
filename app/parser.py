from pathlib import Path
import sys
import fitz  # pymupdf


def extract_pages(pdf_path: str | Path) -> list[dict]:
    """PDF에서 페이지 번호와 텍스트를 추출한다."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF 파일을 찾을 수 없습니다: {path}")

    pages = []
    with fitz.open(path) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if text:
                pages.append({"source": path.name, "page": i, "text": text})
    return pages


def load_data_dir(data_dir: str | Path = "data") -> list[dict]:
    """data/ 폴더 안의 모든 PDF를 읽어 페이지 목록을 반환한다."""
    pages = []
    for pdf in sorted(Path(data_dir).glob("*.pdf")):
        pages.extend(extract_pages(pdf))
    return pages


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python -m app.parser data/파일명.pdf")
        sys.exit(1)
    result = extract_pages(sys.argv[1])
    print(f"총 {len(result)}페이지 추출 완료")
    if result:
        print(f"--- 1페이지 미리보기 ---\n{result[0]['text'][:500]}")
