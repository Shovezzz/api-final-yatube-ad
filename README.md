# API для Yatube

REST API социальной сети Yatube: публикации с изображениями и группами,
комментарии и подписки на авторов. Посты, группы и комментарии доступны
для публичного чтения. Создавать контент и подписки могут пользователи
с JWT; изменять и удалять посты и комментарии может только их автор.
Список подписок и поиск по нему доступны только владельцу подписок.

Стек: Python 3.10, Django 3.2.16, Django REST Framework 3.12.4,
SimpleJWT 4.7.2, SQLite. Версии зависимостей закреплены в requirements.txt.
Проект предназначен для локального запуска и учебной проверки.

## Установка и запуск

Клонируйте свою копию репозитория и перейдите в её корневую директорию.
В Windows PowerShell создайте и активируйте окружение с Python 3.10:

```powershell
py -3.10 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python yatube_api/manage.py migrate
python yatube_api/manage.py createsuperuser
python yatube_api/manage.py runserver
```

В Linux/macOS первые две команды:

```bash
python3.10 -m venv venv
source venv/bin/activate
```

Если активация окружения недоступна, вызывайте его интерпретатор напрямую:
`venv\Scripts\python.exe` в Windows или `venv/bin/python` в Linux/macOS.

Документация: http://127.0.0.1:8000/redoc/.
Админка: http://127.0.0.1:8000/admin/.
Пользователей и группы создавайте через админку; регистрация пользователей
через API не предусмотрена. Локальная база и изображения не входят в Git.
Для развёртывания вне локальной машины необходимо настроить Django отдельно,
в том числе задать переменную окружения `DJANGO_SECRET_KEY`.

## JWT и авторизация

Все примеры ниже используют базовый адрес `http://127.0.0.1:8000`.
Логин, пароль и токены в примерах — условные значения.

Получение токенов: `POST /api/v1/jwt/create/`, JSON:

```json
{"username": "example_user", "password": "<password>"}
```

Ответ содержит `access` и `refresh`. Для защищённых запросов передавайте
заголовки:

```text
Authorization: Bearer <access_token>
Content-Type: application/json
```

Обновление токена: `POST /api/v1/jwt/refresh/` с телом
`{"refresh": "<refresh_token>"}`. Ответ содержит новый `access`.
Проверка токена: `POST /api/v1/jwt/verify/` с телом
`{"token": "<access_token>"}`. Успешный ответ — `200` и `{}`.

## Примеры запросов

Публичное чтение:

```http
GET /api/v1/posts/
GET /api/v1/posts/1/
GET /api/v1/groups/
GET /api/v1/groups/1/
GET /api/v1/posts/1/comments/
```

Создание публикации: `POST /api/v1/posts/` с JWT и телом:

```json
{"text": "Новая публикация", "group": 1}
```

Группа необязательна; указанный идентификатор должен существовать.
Ответ `201` содержит `id`, `author` (username), `text`, `pub_date`, `image`
и `group`. Для изображения используйте `multipart/form-data` с полями
`text`, `image` и при необходимости `group`.

Добавление комментария: `POST /api/v1/posts/1/comments/` с JWT и телом:

```json
{"text": "Комментарий к публикации"}
```

Ответ `201` содержит `id`, `author`, `post`, `text` и `created`.
Автор и родительский пост назначаются сервером.
Изменение собственного контента — `PUT` или `PATCH` по адресу объекта,
например `PATCH /api/v1/posts/1/` с `{"text": "Исправленный текст"}`.
Ответ содержит изменённый объект. Удаление — `DELETE` по тому же адресу,
успешный ответ `204` без тела. Изменение чужого контента возвращает `403`.
Группы доступны только для чтения.

Подписка: `POST /api/v1/follow/` с JWT и телом:

```json
{"following": "another_user"}
```

Ответ `201`:

```json
{"user": "example_user", "following": "another_user"}
```

`GET /api/v1/follow/` возвращает подписки текущего пользователя.
`GET /api/v1/follow/?search=another` ищет среди них по имени автора.
Повторная подписка, подписка на себя или неизвестного пользователя — `400`.
Изменение и удаление подписок через API не предусмотрены.

## Пагинация

`GET /api/v1/posts/` без параметров возвращает массив публикаций.
`GET /api/v1/posts/?limit=10&offset=20` возвращает объект с полями
`count`, `next`, `previous`, `results`: до десяти публикаций после первых
двадцати. Списки групп, комментариев и подписок остаются массивами.

## Проверки

В корневой директории репозитория с активным окружением:

```text
python -m pip install flake8
python -m pytest
python -m flake8 .
python yatube_api/manage.py check
python yatube_api/manage.py makemigrations --check --dry-run
python -m pip check
```

Предоставленные тесты находятся в `tests/`; дополнительные проверки
изоляции данных, прав, вложенных URL и пагинации — в
`tests/test_api_regressions.py`.

Коллекция Postman: `postman_collection/API_for_yatube.postman_collection.json`.
Инструкции и тестовые данные описаны в `postman_collection/README.md`.
Запускайте коллекцию на отдельной тестовой базе: скрипт подготовки из
коллекции выполняет очистку базы и не подходит для базы с нужными данными.
Коллекция дополняет автотесты, но не заменяет их.
