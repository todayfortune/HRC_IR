# 증권시장 동향 V1

표 중심 업무보고서 UI와 KIS/Telegram 조회 전용 수집기입니다. 주문·매매 기능과 AI 생성 기능은 포함하지 않습니다.

## 구성

- `app/main.py`: 로컬 웹/API 서버
- `app/services/`: 시장·Telegram·날짜별 보고서 저장 서비스
- `web/`: A4형 보고서 UI와 Excel TSV 복사
- `config/`: 종목·Telegram 채널·뉴스 키워드 설정
- `integrations/kis.py`: KIS OAuth 및 조회 전용 시세 API
- `scripts/`: 각 연결을 직접 확인하는 CLI
- `tests/`: 외부 API 호출 없는 단위 테스트

## 보안

`.env`, Telegram 세션, KIS 토큰 캐시는 Git에서 제외됩니다. 연결 스크립트는 키/토큰/세션 값을 출력하지 않습니다.

Telegram을 처음 사용하는 경우 `python scripts/create_telegram_session.py`로 대화형 인증을 마친 뒤 조회 스크립트를 실행합니다.

수집 채널, 발췌 길이, 마감시황 키워드는 `config/telegram_channels.json`에서 관리합니다. Telegram 분류는 관심종목명과 설정 문자열의 단순 포함 검색만 사용하며 AI API를 호출하지 않습니다.

## 실행

`python -m app.main` 실행 후 `http://127.0.0.1:8000`을 엽니다. Telegram 채널은 `config/telegram_channels.json`에 `{ "source": "표시명", "username": "channel" }` 형태로 추가합니다.

상시 서버 자동 실행 템플릿은 `deploy/`에 있습니다. `telegram-update.timer`가 한국시간 기준 30분마다 수집하며, 서버에서 Telegram 세션을 최초 1회 인증해야 합니다.

## 일일 보고서 갱신

- 로컬에서 의존성을 설치한 뒤 `deploy/install-daily.ps1`을 실행하면 Windows 작업 스케줄러에 `StockView-Daily-Market`이 등록됩니다. 한국 시간대 PC의 현재 사용자 로그인 세션에서 07:40, 15:35, 16:00, 18:20에 실행합니다. PC가 꺼져 있으면 정시 실행은 보장되지 않습니다. 수동 실행은 `python scripts/refresh_report.py`입니다. 로그는 `logs/daily-refresh.log`에 남습니다.
- `scripts/update_market.py`는 평일 KIS 지수와 국내 주식을, `scripts/update_daily.py`는 해외 시세·시총·금리를 수집합니다. 15:35 이후 `scripts/update_exchange.py`가 하나은행의 당일 15:30:00 이후 최초 매매기준율을 수집합니다. JPY 원본은 100엔 단위이며 표에서는 1엔 단위입니다. 이전 고시가 있으면 같은 날 재조회 시 고정합니다.
- `web/reference.json`에는 표시 순서와 이름, 종목 코드만 저장합니다. `market_latest.json`, `exchange_latest.json`, `daily_latest.json`은 독립적으로 갱신합니다. 화면은 2분마다 파일을 다시 읽습니다. GitHub Pages에서는 기존 외부 호출과 매일 16:00 KST GitHub Actions 예약으로 KIS 워크플로가 해외 시세·시총·금리도 갱신합니다. 로컬 예약 작업은 GitHub에 업로드하지 않습니다.
- 시총 출처는 국내 네이버 시장별 주식 합계(ETF·ETN 제외), 항생 AASTOCKS 구성기업 전체 시총 합계(복수 상장 기업의 홍콩 상장분 외 주식도 포함 가능), 닛케이 공식 Total Market Cap, S&P 500 Slickcharts 합계, 나스닥 종합 공식 지수와 제수의 곱입니다. 거래일과 시총일이 다르면 날짜를 별도 표시합니다. S&P 500은 조회일 기준입니다. 해외 주가는 Yahoo Finance, 개별 해외 주식 시총은 Stock Analysis입니다. 현지 장중에는 잠정값입니다.
- 금리는 CME Term SOFR 6개월(Global-Rates), Euribor 6개월(Euribor-rates.eu), 한국신용평가의 무보증 공모 회사채 AA 3개월(KIS자산평가)입니다. 금리 증감은 %p입니다. 전월·전년 대비는 직전 월말 및 연말의 마지막 관측값을 사용합니다. 금리 이력은 최대 400일 보관하며 이력이 부족하면 빈 값으로 둡니다. 수집 실패한 보조 데이터는 이전 기준일을 보존하고 오류 목록에 표시합니다.
