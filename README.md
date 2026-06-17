# ETF Compare Lab

미국 ETF 일봉 데이터를 MySQL에 저장하고, React 웹앱에서 기간별 수익률을 겹쳐 비교하는 로컬 대시보드입니다.

## 현재 범위

- ETF 단품 비교만 지원합니다.
- 전략 조합, 리밸런싱, 레버리지 매수 룰은 아직 넣지 않았습니다.
- 가격 데이터는 `(source, ticker, price_date)` 기준으로 저장합니다.
- 기본 소스는 `yfinance`입니다.

## 구조

```text
backend/
  app/
    main.py              FastAPI API
    models.py            MySQL 테이블 모델
    analytics.py         CAGR, MDD, volatility 계산
  scripts/
    import_yfinance.py   yfinance -> MySQL import
  schema.sql             Workbench에서 실행 가능한 스키마
  .env.example           MySQL 접속 설정 예시

frontend/
  src/
    App.tsx              ETF 비교 화면
    styles.css           차분한 제품톤 CSS
```

## MySQL 설정

Workbench에서 아래 파일을 열어 실행합니다.

```text
backend/schema.sql
```

그 다음 `.env.example`을 참고해 `backend/.env`를 만듭니다.

```text
MYSQL_URL=mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/etf_lab?charset=utf8mb4
```

## 데이터 import

```bash
cd backend
python3 scripts/import_yfinance.py
```

기본 티커:

```text
SPY, QQQ, XLK, VGT, SMH, SOXX, QLD, TQQQ, BIL, SGOV, SCHD
```

특정 티커만 가져오려면:

```bash
python3 scripts/import_yfinance.py --tickers QQQ,SMH,SPY --start 1999-01-01
```

## 백엔드 실행

```bash
cd backend
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

확인:

```text
http://127.0.0.1:8000/api/health
```

## 프론트 실행

```bash
cd frontend
npm run dev
```

접속:

```text
http://127.0.0.1:5173
```

## API

```text
GET /api/instruments?source=yfinance
GET /api/compare?tickers=QQQ,SMH,SPY&source=yfinance&start=2015-01-01&normalize=100&common_period=true
GET /api/sources
GET /api/health
```

