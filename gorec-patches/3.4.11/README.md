# Кастомные правки GorecVPN для Remnawave 3.4.11

Здесь собраны наши собственные правки панели Remnawave **3.4.11**, которые сейчас работают на сервере панели.
Оригинальные файлы репозитория не меняются: всё лежит только в этой папке `gorec-patches/3.4.11/`.

Сейчас в панели два кастомных изменения, оба подключаются через read-only bind-mount в `docker-compose.yml`
(см. [`docker-compose.mounts.example.yml`](docker-compose.mounts.example.yml)):

| Правка | Что меняет | Файлы на сервере | Mount в контейнер `remnawave` |
|---|---|---|---|
| [Плоский VLESS `settings`](#1-плоский-vless-settings-в-подписках-xray_json) | Формат VLESS outbound в подписках `XRAY_JSON` | `backend-custom-3.4.11/{app,processors,scheduler}.js` | `/opt/app/dist/{app,processors,scheduler}.js` |
| [Sessions Explorer](#2-sessions-explorer-фильтр-выше-лимита-устройств) | Фильтр «Выше лимита устройств» в Sessions Explorer | `frontend-custom-3.4.11/` (собранный фронтенд) | `/opt/app/frontend` |

Других кастомных mount'ов у контейнера панели нет. База данных, шаблоны подписок и настройки в БД этими правками не меняются.

Собранные файлы (бандлы бэкенда ~3,6 МБ каждый и фронтенд ~84 МБ) в репозиторий не кладём: здесь лежат
исходные патчи и скрипты, которые **побайтно** воспроизводят то, что работает на сервере.

---

## 1. Плоский VLESS `settings` в подписках `XRAY_JSON`

**Зачем.** Новые версии Xray-core убрали поддержку старого формата VLESS outbound `settings.vnext[...]`.
Клиенты на свежем Xray (проверено на Xray 26.12.22) не могли загрузить конфиг подписки `XRAY_JSON`.
Remnawave 3.4.11 генерирует именно старый формат, поэтому генератор переведён на новый плоский `settings`.

**Что изменено.** В функции `buildProtocolSettings` трёх собранных файлов бэкенда
(`/opt/app/dist/app.js`, `processors.js`, `scheduler.js`) ветка `vless`:

```js
// было (Remnawave 3.4.11)
case"vless":return{vnext:[{address:(t=e).address,port:t.port,users:[{id:t.protocolOptions.id,encryption:t.protocolOptions.encryption||"none",flow:t.protocolOptions.flow}]}]};

// стало (GorecVPN)
case"vless":return{address:(t=e).address,port:t.port,id:t.protocolOptions.id,encryption:t.protocolOptions.encryption||"none",flow:t.protocolOptions.flow};
```

То есть `settings: { vnext: [ { address, port, users: [ { id, encryption, flow } ] } ] }` превращается в
`settings: { address, port, id, encryption, flow }`. Остальные протоколы не тронуты.
Точный diff: [`vless-flat-settings/vless-flat-settings.diff`](vless-flat-settings/vless-flat-settings.diff).

Это то же изменение, которое уже есть в upstream: коммит `91eb330b`
«refactor: use simplified VLESS outbound settings (#215)» в `remnawave/backend` (ветка `dev`).

### Применение

```bash
cd /opt/remnawave

# 1. Бэкап compose
mkdir -p backups/gorec-patches
cp -a docker-compose.yml backups/gorec-patches/docker-compose.yml.before-vless-flat

# 2. Достаём ОРИГИНАЛЬНЫЕ бандлы из образа (в работающем контейнере они могут быть уже подменены mount'ом)
cid=$(docker create remnawave/backend:3.4.11)
mkdir -p backups/gorec-patches/dist-original
for f in app.js processors.js scheduler.js; do docker cp "$cid:/opt/app/dist/$f" backups/gorec-patches/dist-original/; done
docker rm "$cid"

# 3. Патчим (скрипт проверяет SHA-256 входа и результата)
python3 gorec-patches/3.4.11/vless-flat-settings/apply.py \
    backups/gorec-patches/dist-original backend-custom-3.4.11

# 4. Добавляем 3 mount'а в сервис remnawave (см. docker-compose.mounts.example.yml), затем:
docker compose config -q
docker compose up -d --no-deps remnawave
```

### Проверка

- В выдаче подписки `XRAY_JSON` у VLESS outbound нет `vnext`, а есть плоские `address`, `port`, `id`, `encryption`, `flow`.
- Конфиг проходит `xray run -test -c config.json` на свежем Xray-core.
- `docker ps` показывает `remnawave` healthy; Sessions Explorer на месте.

### Откат

Убрать 3 строки mount'ов `backend-custom-3.4.11` из `docker-compose.yml` (или вернуть бэкап compose) и пересоздать контейнер:

```bash
cd /opt/remnawave
cp -a backups/gorec-patches/docker-compose.yml.before-vless-flat docker-compose.yml
docker compose up -d --no-deps remnawave
```

---

## 2. Sessions Explorer: фильтр «Выше лимита устройств»

**Что добавлено** во фронтенд (виджет Dashboard → Sessions Explorer):

- переключатель **«Только выше лимита устройств»** и карточка-метрика **«Выше лимита устройств»** с количеством таких пользователей;
- пользователь считается превысившим лимит, если число **подсетей**, активных за последние **90 секунд**, больше его `hwidDeviceLimit`;
  IP из одной подсети `/24` (IPv6 `/64`) считаются одним устройством;
- карточка такого пользователя обводится красным, показывает бейдж `подсети/лимит` и список активных IP,
  сгруппированных по подсетям, с нодой и временем «N с назад»;
- лимиты берутся из `GET /api/users` (постранично, по 500); если у пользователя лимит не задан или равен 0, он не помечается;
- переводы добавлены в `en`, `ru`, `fa`, `zh`.

Изменены 8 файлов исходников фронтенда `remnawave/frontend` тега `3.4.11`:
4 файла в `src/widgets/dashboard/sessions-explorer/sessions-explorer-widget/`
(`sessions-explorer-card.tsx`, `sessions-explorer.module.css`, `sessions-explorer.widget.tsx`, `use-sessions-explorer.ts`)
и переводы `public/locales/{en,fa,ru,zh}/remnawave.json`.
Патч: [`sessions-explorer/sessions-explorer.patch`](sessions-explorer/sessions-explorer.patch).

### Сборка и применение

Нужны `git`, `node` (22+) и `npm`; образ `remnawave/backend:3.4.11` должен быть скачан локально.

```bash
cd /opt/remnawave
gorec-patches/3.4.11/sessions-explorer/apply.sh /opt/remnawave/frontend-custom-3.4.11
```

Скрипт клонирует `remnawave/frontend` тега `3.4.11`, накладывает патч, собирает фронтенд (`npm ci && npm run start:build`)
и докладывает в `assets/` файлы редактора из образа (`main.wasm`, `wasm_exec.js`, `*.schema*.json`),
которых нет в результате сборки фронтенда, но которые есть в штатном фронтенде образа.
Результат побайтно совпадает с фронтендом, который сейчас работает на сервере.

Затем в `docker-compose.yml` у сервиса `remnawave` должен быть mount
`./frontend-custom-3.4.11:/opt/app/frontend:ro`, после чего:

```bash
docker compose up -d --no-deps remnawave
```

### Откат

Убрать mount `frontend-custom-3.4.11` из `docker-compose.yml` и выполнить `docker compose up -d --no-deps remnawave` —
панель вернётся к штатному фронтенду из образа.

---

## При обновлении Remnawave

Обе правки привязаны к файлам версии **3.4.11**. Перед сменой образа:

1. **Плоский VLESS `settings`.** Убрать 3 mount'а `backend-custom-3.4.11`, иначе в новый контейнер попадут старые бандлы 3.4.11.
   Если новая версия уже содержит upstream-коммит `91eb330b` («use simplified VLESS outbound settings (#215)»),
   патч больше не нужен. Если не содержит — повторить патч на бандлах нового образа
   (строка в минифицированном коде может отличаться, скрипт специально откажется работать с другим SHA-256).
2. **Sessions Explorer.** Перенести патч на исходники новой версии фронтенда (`git apply`, при конфликтах — вручную),
   пересобрать и заменить mount на новый каталог. Не оставлять mount со старой сборкой 3.4.11 на новой версии панели.
3. После обновления проверить: подписка `XRAY_JSON` открывается в свежем Xray, фильтр «Выше лимита устройств» работает,
   контейнер `remnawave` healthy.
