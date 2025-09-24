## Локальный FAISS-поисковик по резюме

### 1) Установка

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Если есть GPU и установлен CUDA, можно ускорить "sentence-transformers" автоматически; в этом проекте используется CPU-вариант FAISS.

### 2) Подготовка данных

Положите файл `data/database.xlsx` (создайте папку `data/`). По умолчанию сервис возьмёт все текстовые колонки.
Индекс FAISS строится автоматически при старте API. Если в `data/index_api/` уже есть сохранённый индекс, он будет
загружен вместо пересборки.

### 3) Поиск

Поиск доступен через HTTP API (см. ниже) и через Telegram‑бота. Отдельного CLI‑скрипта для индексации или поиска в проекте нет.

### Примечания
- Модель эмбеддингов по умолчанию: `cointegrated/rubert-tiny2`.
- Индекс и предпросмотр первых 100 строк сохраняются в папке `index/`.

## API и Docker

### Локальный запуск API

```bash
uvicorn app.main:app --reload --port 8000
```

Эндпоинты:
- GET `/health`
- POST `/search`
  Пример тела:
  ```json
  {"query": "python разработчик", "top_k": 5, "user_region": "Москва", "weight_text": 0.7, "weight_geo": 0.3}
  ```
- GET `/metrics` — метрики Prometheus

### Docker

```bash
docker compose up --build
```

После запуска: `http://localhost:8000/docs` для Swagger и `http://localhost:8000/metrics` для метрик.

## Telegram-бот

Требуется токен бота: создайте у `@BotFather` и задайте переменную окружения `TELEGRAM_TOKEN`.

### Локально
```bash
set TELEGRAM_TOKEN=123:abc
set API_BASE=http://localhost:8000
python -m app.bot
```

### Docker Compose
```bash
$env:TELEGRAM_TOKEN="123:abc"   # PowerShell
docker compose up --build
```

Команда в чате:
```
/find python backend | Москва | 5
```

## Окружение и секреты

- Шаблон переменных: `env.example`. Скопируйте его в `local.env` или `.env` и заполните значения:
  - `ENV` — окружение (`development`/`production`)
  - `API_BASE` — база URL API (локально `http://localhost:8000`, в Docker Compose — `http://api:8000`)
  - `DATA_PATH`, `INDEX_DIR`, `MODEL_NAME`
  - `TELEGRAM_TOKEN` — токен бота (не коммитить)
- Docker Compose автоматически подхватывает `local.env`:
  ```bash
  docker compose up --build
  ```
- Локально можно указать путь к env через переменную `ENV_FILE`:
  ```powershell
  setx ENV_FILE ".env"
  uvicorn app.main:app --port 8000
  ```

## Git ignore

В `.gitignore` уже исключены `.env`, `*.env`, `local.env`, кэш индекса `data/index_api/`, артефакты и окружения. Данные `data/database.xlsx` при необходимости также можно исключить.

### Структура проекта

```text
app/                # код сервиса
  main.py           # FastAPI
  indexer.py        # индексация FAISS
data/               # данные и артефакты
  database.xlsx     # исходная база
  index_api/        # сохранённый индекс (кэш)
notebooks/          # ноутбуки для EDA/демо
  FAISS DB.ipynb
```

