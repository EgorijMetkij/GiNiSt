# GiNiSt

Автономный голосовой AI-агент для Termux (Android) и десктопа.
Локальный Whisper STT + Silero TTS, Gemini API через sing-box,
файловый менеджер, управление медиа, изолированная SQLite-память.

## Запуск

    python3 bin/sys run

Нужен `GEMINI_API_KEY` (env или ~/.env) и sing-box на 127.0.0.1:10808.

## Команды супервизора

| Команда | Что делает |
|---|---|
| `sys run` | запуск агента с wake-lock |
| `sys build` | статическая проверка синтаксиса всех модулей |
| `sys test` | smoke-тесты (вложения, роутер, опасные команды) |
| `sys commit "..."` | коммит с авто-проверкой |
| `sys verify` | закрепить HEAD как тег stable |
| `sys rollback` | откат на stable |
| `sys log` / `sys bisect` | история / поиск сломанного коммита |

## Внутри агента

ENTER — запись голоса, `/help` — шпаргалка, `/status` — диагностика,
`/vpn` — туннель, `/fm` — файловый менеджер, `Запомни ...` — память.

## Структура

    bin/sys        супервизор (git-обвязка)
    core/          agent, voice_ui, memory_engine, tool_router
    services/      vpn_manager, web_server
    skills/        device_control, fs_bridge, net_autonomy

## Статус

Прототип, проекту неделя. Известные долги: монолитный `agent.py`,
второй путь к shell без проверки, нет whitelist инструментов.
