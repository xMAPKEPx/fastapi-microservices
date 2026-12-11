# FastAPI Microservices: ToDo + Short URL

Учебный проект из двух независимых FastAPI-сервисов. Оба сервиса используют SQLite, создают таблицы при старте и сохраняют файл базы данных в `/app/data`, который подключается к именованному Docker-томy.

## Структура проекта

```text
fastapi-microservices/
├── todo_app/
│   ├── main.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
├── shorturl_app/
│   ├── main.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
├── docker-compose.yml
├── REPORT_TEMPLATE.md
└── README.md
```

## 1. Локальный запуск без Docker

Нужен Python 3.10+ (в Docker используется Python 3.12).

### ToDo-сервис

Linux/macOS:

```bash
cd todo_app
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data
TODO_DATABASE_PATH=./data/todo.db uvicorn main:app --reload --port 8000
```

Windows PowerShell:

```powershell
cd todo_app
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
New-Item -ItemType Directory -Force data
$env:TODO_DATABASE_PATH = "./data/todo.db"
uvicorn main:app --reload --port 8000
```

Документация: <http://127.0.0.1:8000/docs>.

### Short URL-сервис

В отдельном терминале:

Linux/macOS:

```bash
cd shorturl_app
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data
SHORTURL_DATABASE_PATH=./data/shorturl.db uvicorn main:app --reload --port 8001
```

Windows PowerShell:

```powershell
cd shorturl_app
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
New-Item -ItemType Directory -Force data
$env:SHORTURL_DATABASE_PATH = "./data/shorturl.db"
uvicorn main:app --reload --port 8001
```

Документация: <http://127.0.0.1:8001/docs>.

## 2. Запуск через Docker

Из корневой директории проекта соберите образы:

```bash
docker build -t fastapi-todo:1.0.0 ./todo_app
docker build -t fastapi-shorturl:1.0.0 ./shorturl_app
```

Создайте именованные тома (Docker также умеет создавать их автоматически при `docker run -v`, но здесь создание показано явно):

```bash
docker volume create todo_data
docker volume create shorturl_data
```

Запустите контейнеры:

```bash
docker run -d --name fastapi-todo -p 8000:80 -v todo_data:/app/data fastapi-todo:1.0.0
docker run -d --name fastapi-shorturl -p 8001:80 -v shorturl_data:/app/data fastapi-shorturl:1.0.0
```

Проверить состояние контейнеров:

```bash
docker ps
docker logs fastapi-todo
docker logs fastapi-shorturl
```

Остановить и удалить контейнеры (тома и данные при этом сохраняются):

```bash
docker rm -f fastapi-todo fastapi-shorturl
```

Повторный запуск тех же образов с теми же томами восстановит данные.

### Альтернатива: Docker Compose

Из корня проекта:

```bash
docker compose up --build -d
```

Остановка без удаления томов:

```bash
docker compose down
```

## 3. Проверка API

Примеры ниже используют запущенные Docker-контейнеры. Для локального запуска без Docker адреса те же.

### ToDo-сервис (`http://localhost:8000`)

Создать задачу:

```bash
curl -X POST http://localhost:8000/items \
  -H "Content-Type: application/json" \
  -d '{"title":"Подготовить проект","description":"FastAPI и Docker","completed":false}'
```

Получить все задачи:

```bash
curl http://localhost:8000/items
```

Получить задачу с ID `1`:

```bash
curl http://localhost:8000/items/1
```

Полностью обновить задачу с ID `1` (для `PUT` передаются все поля):

```bash
curl -X PUT http://localhost:8000/items/1 \
  -H "Content-Type: application/json" \
  -d '{"title":"Проект готов","description":"Проверен локально","completed":true}'
```

Удалить задачу с ID `1`:

```bash
curl -i -X DELETE http://localhost:8000/items/1
```

### Short URL-сервис (`http://localhost:8001`)

Создать короткую ссылку:

```bash
curl -X POST http://localhost:8001/shorten \
  -H "Content-Type: application/json" \
  -d '{"url":"https://www.example.com/some/long/path"}'
```

В ответе будут `short_id`, `short_url` и `full_url`. Скопируйте значение `short_id` из ответа для следующих запросов.

Перейти по короткой ссылке (параметр `-L` включает автоматическое следование редиректу):

```bash
curl -i http://localhost:8001/ВАШ_SHORT_ID
curl -L http://localhost:8001/ВАШ_SHORT_ID
```

Получить JSON-файл со статистикой:

```bash
curl -OJ http://localhost:8001/stats/ВАШ_SHORT_ID
```

Документация OpenAPI доступна по адресу `http://localhost:8001/docs`.

## 4. Проверка сохранения данных после перезапуска

1. Создайте хотя бы одну задачу и одну короткую ссылку.
2. Удалите только контейнеры, не удаляя Docker-тома:

   ```bash
   docker rm -f fastapi-todo fastapi-shorturl
   ```

3. Запустите контейнеры повторно с теми же томами:

   ```bash
   docker run -d --name fastapi-todo -p 8000:80 -v todo_data:/app/data fastapi-todo:1.0.0
   docker run -d --name fastapi-shorturl -p 8001:80 -v shorturl_data:/app/data fastapi-shorturl:1.0.0
   ```

4. Повторите `GET http://localhost:8000/items` и запрос редиректа/статистики для ранее созданного `short_id`. Данные должны сохраниться.

**Важно:** не выполняйте `docker volume rm todo_data shorturl_data`, если нужно сохранить базы данных.

## 5. Публикация на Docker Hub

Создайте два публичных репозитория в Docker Hub, например `fastapi-todo` и `fastapi-shorturl`. Замените `DOCKERHUB_USERNAME` на свой логин Docker Hub:

```bash
docker login

docker build -t DOCKERHUB_USERNAME/fastapi-todo:1.0.0 ./todo_app
docker build -t DOCKERHUB_USERNAME/fastapi-shorturl:1.0.0 ./shorturl_app

docker push DOCKERHUB_USERNAME/fastapi-todo:1.0.0
docker push DOCKERHUB_USERNAME/fastapi-shorturl:1.0.0
```

После публикации итоговые страницы образов будут иметь вид:

- `https://hub.docker.com/r/DOCKERHUB_USERNAME/fastapi-todo`
- `https://hub.docker.com/r/DOCKERHUB_USERNAME/fastapi-shorturl`

Запуск опубликованных образов:

```bash
docker volume create todo_data
docker volume create shorturl_data

docker run -d --name fastapi-todo -p 8000:80 -v todo_data:/app/data DOCKERHUB_USERNAME/fastapi-todo:1.0.0
docker run -d --name fastapi-shorturl -p 8001:80 -v shorturl_data:/app/data DOCKERHUB_USERNAME/fastapi-shorturl:1.0.0
```

## 6. Публикация исходного кода на GitHub

1. Создайте на GitHub новый **Public**-репозиторий, например `fastapi-microservices` (не добавляйте автоматически README, чтобы избежать конфликта при первом push).
2. В корневой директории проекта выполните:

   ```bash
   git init
   git add .
   git commit -m "Add FastAPI ToDo and Short URL microservices"
   git branch -M main
   git remote add origin https://github.com/GITHUB_USERNAME/fastapi-microservices.git
   git push -u origin main
   ```

3. Проверьте, что в публичном репозитории отображаются обе директории, Dockerfile, requirements.txt, `main.py` и README.

## Реализованные маршруты

| Сервис | Метод и путь | Назначение |
|---|---|---|
| ToDo | `POST /items` | Создать задачу |
| ToDo | `GET /items` | Получить все задачи |
| ToDo | `GET /items/{item_id}` | Получить задачу по ID |
| ToDo | `PUT /items/{item_id}` | Полностью обновить задачу |
| ToDo | `DELETE /items/{item_id}` | Удалить задачу |
| Short URL | `POST /shorten` | Создать короткую ссылку |
| Short URL | `GET /{short_id}` | Перенаправить на исходный URL |
| Short URL | `GET /stats/{short_id}` | Скачать JSON со сведениями о ссылке |

Оба сервиса также предоставляют `GET /health` и автоматически генерируют Swagger UI по адресу `/docs`.
