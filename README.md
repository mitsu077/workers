# SupportXMR Worker Monitor

Десктопная программа с графическим интерфейсом (GUI), которая периодически
опрашивает пул [supportxmr.com](https://www.supportxmr.com/) по адресу
кошелька Monero, отслеживает всех воркеров и показывает, какие появились, а
какие пропали.

A cross-platform desktop GUI that periodically polls the
[supportxmr.com](https://www.supportxmr.com/) pool for a Monero wallet address,
tracks every worker over time, and highlights workers that appear or disappear.

## Возможности / Features

- **Периодический опрос** пула с настраиваемым интервалом (5–3600 с) и кнопкой
  «Refresh now».
- **Список воркеров** с колонками: статус, имя, текущая скорость, всего хэшей,
  время последней доли, с какого момента отслеживается.
- **Отслеживание изменений**: новые воркеры подсвечиваются зелёным (`NEW`),
  пропавшие — красным (`GONE`), простаивающие/нулевые — жёлтым (`IDLE`).
- **Лог событий**: появление, возврат и исчезновение воркеров с отметкой времени.
- **Общая скорость** (сумма по онлайн-воркерам) и скорость, заявленная пулом.
- **Фильтр** по имени воркера и по статусу.
- **Сортировка** по любой колонке (клик по заголовку переключает направление).
- **Сохранение истории** между запусками (на каждый адрес — свой файл состояния
  в `~/.supportxmr_monitor/`).

## Требования / Requirements

- Python **3.8+** со стандартной библиотекой и **Tkinter**.
  - Зависимостей из PyPI **нет**.
  - В большинстве сборок Python Tkinter уже включён. На некоторых дистрибутивах
    Linux его нужно доустановить: `sudo apt install python3-tk`.

## Запуск / Run

```bash
python3 monitor.py
```

или как модуль:

```bash
python3 -m supportxmr_monitor
```

Адрес-пример уже подставлен в поле ввода. Укажите свой адрес кошелька, при
необходимости измените интервал и нажмите **Start**.

## Тесты / Tests

```bash
python3 -m unittest discover -s tests -v
```

Для ручной визуальной проверки GUI есть локальный мок-сервер, который меняет
набор воркеров на каждом опросе (демонстрирует появление/исчезновение):

```bash
python3 tests/mock_server.py 8765 &
SUPPORTXMR_BASE_URL=http://127.0.0.1:8765 python3 monitor.py
```

## Структура / Project layout

```
monitor.py                     # лаунчер
supportxmr_monitor/
  api.py                       # HTTP-клиент и парсинг JSON пула
  tracker.py                   # логика сравнения снимков (new/gone/idle) + сохранение
  poller.py                    # фоновый поток опроса
  formatting.py                # форматирование скорости/времени/XMR
  gui.py                       # интерфейс на Tkinter
tests/                         # юнит-тесты + мок-сервер
```

## API пула / Pool API used

- `GET /api/miner/{address}/stats` — агрегированная статистика (общая скорость).
- `GET /api/miner/{address}/stats/allWorkers` — статистика по каждому воркеру.

Базовый URL можно переопределить переменной окружения `SUPPORTXMR_BASE_URL`
(удобно для тестов и локального мока).
