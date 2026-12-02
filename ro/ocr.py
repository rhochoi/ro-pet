"""macOS Vision 배치 OCR·이미지 내용 분류·특징점 추출. 원본과 인식 결과는 로컬 프로세스 안에서만 다룬다."""
import base64
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from . import config, fsutil, log
from .extract import MAX_FILE_BYTES

SOURCE = Path(__file__).with_name('ocr_mac.swift')
FEATURE_BYTES = 64 * 4
unavailable_reason = ''

VISION_KO = {
    'sky': '하늘 풍경', 'blue_sky': '하늘 파란하늘 풍경', 'cloud': '구름 하늘', 'cloudy': '구름 하늘',
    'sunset': '노을 석양 하늘 풍경', 'sunrise': '일출 하늘 풍경', 'horizon': '하늘 수평선 풍경',
    'mountain': '산 언덕 풍경 자연', 'hill': '산 언덕 풍경 자연', 'valley': '산 계곡 풍경 자연',
    'nature': '자연 풍경 산 숲', 'landscape': '풍경 산 자연 야외', 'outdoor': '야외 풍경 바깥',
    'tree': '나무 숲 자연 풍경', 'forest': '숲 나무 자연 산 풍경', 'woods': '숲 나무 자연 산',
    'foliage': '나무 숲 초록 식물 자연', 'leaf': '잎 식물 나무', 'plant': '식물 화분 나무 꽃',
    'grass': '잔디 초록 공원 자연 풍경', 'lawn': '잔디 공원 자연', 'green': '초록 숲 자연 산',
    'flower': '꽃 식물 화분', 'blossom': '꽃 봄 식물', 'rose': '꽃 장미',
    'sea': '바다 해변 물 풍경', 'ocean': '바다 해변 물', 'beach': '해변 바다 모래', 'water': '물 바다 강 호수',
    'lake': '호수 물 풍경', 'river': '강 물 풍경',
    'dog': '강아지 개 반려견 동물', 'canine': '강아지 개 반려견', 'puppy': '강아지 개 반려견',
    'cat': '고양이 반려묘 동물', 'feline': '고양이 반려묘', 'kitten': '고양이 반려묘',
    'bird': '새 동물', 'animal': '동물 반려동물',
    'food': '음식 요리 식사', 'meal': '음식 식사 요리', 'dish': '음식 요리 접시',
    'dessert': '디저트 음식 빵 케이크', 'bread': '빵 베이커리 음식', 'fruit': '과일 음식',
    'coffee': '커피 음료 카페 컵', 'espresso': '커피 에스프레소 카페', 'latte': '커피 라떼 카페',
    'tea': '차 음료 컵', 'mug': '컵 머그잔 커피 음료', 'cup': '컵 커피 음료', 'beverage': '음료 커피 컵', 'drink': '음료 커피 컵',
    'document': '문서 종이 영수증 글자 메모', 'paper': '종이 문서 영수증 메모', 'text': '글자 문서 메모 캡처',
    'page': '문서 페이지 종이', 'letter': '문서 편지 종이', 'receipt': '영수증 전표 청구서 문서',
    'invoice': '청구서 인보이스 견적서 영수증 문서', 'form': '양식 문서 서류', 'handwriting': '손글씨 메모 노트 화이트보드',
    'diagram': '차트 그래프 도표 다이어그램 표', 'chart': '차트 그래프 표 통계', 'graph': '그래프 차트 표',
    'plot': '차트 그래프 도표', 'infographic': '차트 인포그래픽 도표', 'illustration': '일러스트 도표 그래픽 차트 그림',
    'graphic_design': '그래픽 디자인 시안 차트 도표', 'art': '그림 그래픽 일러스트', 'sign': '표지판 안내문 글자',
    'table': '표 시트 차트', 'calendar': '달력 일정 표', 'whiteboard': '화이트보드 회의 메모 기획',
    'screenshot': '스크린샷 화면 캡처 모니터', 'display': '화면 모니터 스크린샷 컴퓨터',
    'monitor': '모니터 화면 스크린샷 컴퓨터', 'screen': '화면 스크린샷 모니터 캡처',
    'computer': '컴퓨터 노트북 화면 코드', 'laptop': '노트북 컴퓨터 키보드', 'keyboard': '키보드 노트북 컴퓨터',
    'phone': '휴대폰 스마트폰 화면', 'car': '자동차 차량 차 도로', 'automobile': '자동차 차량 차',
    'vehicle': '차량 자동차 차', 'road': '도로 거리 자동차', 'street': '거리 도로 건물 도시',
    'building': '건물 건축 도시 집', 'architecture': '건축 건물 도시', 'house': '집 건물 실내',
    'indoor': '실내 방 사무실', 'room': '방 실내 사무실', 'office': '사무실 책상 회의 실내',
    'person': '사람 인물 얼굴', 'people': '사람 인물 단체', 'portrait': '인물 얼굴 사진 사람', 'face': '얼굴 인물 사람',
    'book': '책 도서 문서', 'qrcode': '큐알 바코드 qr', 'barcode': '바코드 큐알',
}


def expand_tags(raw_tags, ocr_text=''):
    """Vision 영문 분류 라벨과 OCR 단서를 한국어·영어 검색 태그 문자열로 펼친다."""
    tokens = []
    seen = set()

    def add(word):
        w = word.strip().casefold()
        if w and w not in seen and log.redact(w) == w:
            seen.add(w)
            tokens.append(w)

    for raw in raw_tags or ():
        if not isinstance(raw, str):
            continue
        ident = raw.strip().casefold()
        if not ident:
            continue
        add(ident.replace('_', ' '))
        for part in ident.split('_'):
            add(part)
            for ko in VISION_KO.get(part, '').split():
                add(ko)
        for ko in VISION_KO.get(ident, '').split():
            add(ko)
    lowered = (ocr_text or '').casefold()
    if re.search(r'receipt|영수증|합계|부가세|승인번호|카드매출', lowered):
        for w in ('영수증', 'receipt', '문서', '전표'):
            add(w)
    if re.search(r'\bchart\b|\bgraph\b|\brevenue\b|차트|그래프|매출', lowered):
        for w in ('차트', '그래프', '표', 'chart', 'graph'):
            add(w)
    if re.search(r'^\$\s+\w+|\bgit\s+status\b|\btraceback\b|\bdef\s+\w+', lowered, re.M):
        for w in ('스크린샷', '터미널', '코드', '화면', 'screenshot'):
            add(w)
    return ' '.join(tokens)


def _binary(home, timeout_s):
    prebuilt = os.environ.get('RO_OCR_BIN')
    if prebuilt:
        p = Path(prebuilt)
        if not p.is_symlink() and p.is_file() and os.access(p, os.X_OK):
            return p
    directory = Path(home).expanduser().absolute() / 'cache'
    if any(p.is_symlink() for p in (directory, *directory.parents)):
        raise ValueError('OCR 캐시 경로는 심볼릭 링크일 수 없습니다.')
    if any((p / '.git').exists() for p in (directory, *directory.parents)):
        raise ValueError('OCR 캐시는 저장소 밖에만 저장할 수 있습니다.')
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:20]
    binary = directory / ('ocr-' + digest)
    fsutil.ensure_dir(directory)
    os.chmod(directory, 0o700)
    if binary.is_symlink():
        raise ValueError('OCR 바이너리는 심볼릭 링크일 수 없습니다.')
    if binary.is_file():
        os.chmod(binary, 0o700)
        return binary
    compiler = shutil.which('swiftc')
    if not compiler:
        raise ValueError('swiftc 없음')
    fd, temporary = tempfile.mkstemp(prefix='ocr-build-', dir=directory)
    os.close(fd)
    try:
        result = subprocess.run([compiler, '-O', str(SOURCE), '-o', temporary,
                                 '-framework', 'Vision', '-framework', 'PDFKit', '-framework', 'AppKit'],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout_s)
        if result.returncode:
            raise ValueError('swiftc 빌드 실패')
        os.chmod(temporary, 0o700)
        os.replace(temporary, binary)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return binary


def _prepare(home, timeout_s):
    global unavailable_reason
    try:
        binary = _binary(home, timeout_s)
    except subprocess.TimeoutExpired:
        unavailable_reason = 'swiftc 빌드 시간 초과'
    except ValueError as error:
        unavailable_reason = str(error)
    except OSError:
        unavailable_reason = 'OCR 빌드 또는 캐시 접근 불가'
    else:
        unavailable_reason = ''
        return binary
    return None


def available(*, home=config.HOME, timeout_s=120):
    """사용 가능 여부. 실패 이유는 unavailable_reason에 내용 없이 남긴다."""
    return _prepare(home, timeout_s) is not None


def safe_input(path):
    """호출측 허용 목록 검사에 더해 다운로드·링크·크기를 다시 막는다."""
    try:
        p = Path(path)
        st = p.lstat()
        return (stat.S_ISREG(st.st_mode) and not any(parent.is_symlink() for parent in p.parents)
                and not getattr(st, 'st_flags', 0) & 0x40000000 and st.st_size <= MAX_FILE_BYTES)
    except OSError:
        return False


def ocr_batch(paths, timeout_s=120, *, home=config.HOME):
    if not math.isfinite(timeout_s) or timeout_s < 0:
        raise ValueError('timeout은 0 이상이어야 합니다.')
    start = time.monotonic()
    selected = {str(Path(p).absolute()): p for p in paths if safe_input(p)}
    if not selected or timeout_s == 0:
        return {}
    binary = _prepare(home, timeout_s)
    remaining = timeout_s - (time.monotonic() - start)
    if binary is None or remaining <= 0:
        return {}
    # 빌드 동안 파일 상태가 달라졌을 수 있다.
    selected = {p: raw for p, raw in selected.items() if safe_input(p)}
    if not selected:
        return {}
    try:
        process = subprocess.Popen([str(binary), *selected], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        global unavailable_reason
        unavailable_reason = 'OCR 프로세스 실행 불가'
        return {}
    try:
        try:
            output, _ = process.communicate(timeout=max(0, timeout_s - (time.monotonic() - start)))
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    results = {}
    for line in output.splitlines():
        try:
            row = json.loads(line)
            if (not isinstance(row, dict) or row.get('path') not in selected
                    or not isinstance(row.get('text'), str) or not isinstance(row.get('error'), str)
                    or type(row.get('pages')) is not int or row['pages'] < 0):
                continue
            raw_tags = row.get('tags')
            tags = [t for t in raw_tags if isinstance(t, str)][:20] if isinstance(raw_tags, list) else []
            feature = b''
            raw_feat = row.get('feature')
            if isinstance(raw_feat, str) and raw_feat:
                try:
                    decoded = base64.b64decode(raw_feat, validate=True)
                    if len(decoded) == FEATURE_BYTES:
                        feature = decoded
                except ValueError:
                    feature = b''
            results[selected[row['path']]] = {'text': row['text'], 'pages': row['pages'],
                                             'tags': tags, 'feature': feature,
                                             'unsupported': 'OCR 미지원 또는 인식 실패' if row['error'] else ''}
        except (ValueError, TypeError):
            continue
    return results
