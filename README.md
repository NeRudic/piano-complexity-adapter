# Piano Complexity Adapter

Конвертирует ноты (PDF) в три адаптированные версии — Easy, Medium, Hard — с
аппликатурой. На выходе: MusicXML + MIDI.

```bash
python main.py path/to/sheet.pdf
```

## Pipeline

```
PDF → [Vision LLM] → JSON → [Analyst LLM] → Strategy
                                    ↓
              ┌─────────────────────┼─────────────────────┐
              ↓                     ↓                     ↓
         [Adapter: Easy]      [Adapter: Medium]      [Adapter: Hard]
              ↓                     ↓                     ↓
         JSON + fingering      JSON + fingering      JSON + fingering
              ↓                     ↓                     ↓
         MusicXML + MIDI       MusicXML + MIDI       MusicXML + MIDI
```

## Установка

```bash
pip install -r requirements.txt
cp .env.example .env   # заполнить API-ключи
```

**Зависимости:** Python 3.11+, PyMuPDF, music21, Pydantic, Mistral SDK, OpenAI SDK.

## Конфигурация

Всё в `config/settings.py` и `.env`:

| Переменная | Назначение |
|---|---|
| `MISTRAL_API_KEY` | Ключ Mistral Vision API |
| `DEEPSEEK_API_KEY` | Ключ DeepSeek API |
| `VISION_MODEL` | Модель для распознавания (по умолчанию `mistral-large`) |
| `TEXT_MODEL` | Модель для анализа/адаптации (по умолчанию `deepseek-v4-flash`) |
| `SIMPLIFICATION_MODE` | `preserve` — сохранить динамики, `simplify` — упростить |

## Уровни сложности

| Уровень | Что делает | Для кого |
|---|---|---|
| **Easy** | Существенное упрощение: меньше нот, проще ритмы, позиционная аппликатура | Начинающие |
| **Medium** | Умеренное упрощение: структура сохранена, сглажены технические трудности | Средний уровень |
| **Hard** | Минимальные изменения: близко к оригиналу, концертная аппликатура | Продвинутые |

## Структура

```
├── main.py                  # CLI, оркестратор пайплайна
├── agents/
│   ├── vision.py            # PDF → JSON (Mistral Vision)
│   ├── analyst.py           # JSON → стратегия (DeepSeek)
│   └── adapter.py           # Адаптация + аппликатура (DeepSeek)
├── converter/
│   └── music21_converter.py # JSON → MusicXML + MIDI
├── models/
│   └── schema.py            # Pydantic-модели
├── config/
│   ├── settings.py          # Параметры, API-ключи
│   └── prompts.py           # Промпты LLM
├── logs/                    # Логи агентов
└── output/                  # Сгенерированные файлы
    └── [название_пьесы]/
        ├── easy.xml  / easy.mid
        ├── medium.xml / medium.mid
        └── hard.xml  / hard.mid
```

## Особенности

- **Смена моделей через конфиг** — без правки кода агентов
- **Параллельная адаптация** — три уровня обрабатываются одновременно
- **Graceful degradation** — если один уровень упал, остальные продолжают
- **Retry x2** — при невалидном JSON от LLM ошибка отправляется обратно для исправления
- **Анатомическая валидация аппликатуры** — проверка пальцев (1–5) и растяжки руки
