# PDF-Toolkit

[![Python Version](https://img.shields.io/badge/python-3.13.14-blue?style=for-the-badge)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green?style=for-the-badge)](LICENSE)

PDF-Toolkit — Программное обеспечение для пакетного сканирования, индексации и обработки документов.

Скачайте готовый исполняемый файл для Windows или установите из исходного кода.  
[Download latest release](https://github.com/9podkir10-cmd/PDF-Toolkit/releases) · [Whats new?](#whats-new) · [Upcoming features](#upcoming-features)

## Быстрый старт

1. Скачайте последнюю версию из раздела [Releases](https://github.com/9podkir10-cmd/PDF-Toolkit/releases).
2. Распакуйте архив в любую папку.
3. Запустите `PDF-Toolkit.exe`.
4. Укажите путь к Tesseract OCR через настройки GUI.

## <a id="whats-new"></a> Что нового в версии v1.0.14?

- `ViewerPage` разделена на `read_mode` и `index_mode`.
- `ReadModeController` и `IndexModeController` теперь владеет своим инструментом (`Tool`) и панелью (`Panel`).
- Кнопки «Рука», «Курсор» и новые «Замок»/«Маркер» объединены в `QButtonGroup` для эксклюзивного переключения.
- Убран выпадающий список (`QComboBox`), оставлены только кнопки `+`, `-` и `Fit Page`.

## Системные требования

- **Windows** (основная платформа), Linux/macOS (не тестировалось).
- **Python 3.9+** (для сборки из исходников).
- Для OCR необходим **Tesseract OCR** 4.0+ (скачать с [GitHub](https://github.com/UB-Mannheim/tesseract/wiki)).
- Для сканирования нужно установить драйвера сканера с поддержкой TWAIN

## <a id="upcoming-features"></a> Планируемые изменения

- Поддержка альтернативных движков OCR.
- Перенос части функционала на C++

## Лицензия

PDF-Toolkit распространяется под лицензией **MIT**. Подробности в файле `LICENSE`.