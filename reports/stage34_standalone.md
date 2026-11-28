# Этап №34 — Standalone UNIGINE Release Lab (без Editor/MCPBridge)

Статус: **ACCEPTED** (фактический Release-рендер и обновление A→B→A доказаны).

## Что реализовано
Минимальное самостоятельное Release-приложение на базе существующего проекта
RealCityPCG (double precision). В `source/AppWorldLogic.cpp` добавлена файловая
автоматизация: чтение `data/stage34/sl_cmd.txt` + `sl_mesh.bin`, построение меша
через **Mesh API** (`addSurface/addVertex/addNormal/addTexCoord0/addIndex`,
`createTangents/createBounds`, `ObjectMeshDynamic`), привязка нативных материалов
`stage34/materials/*.mat` по ключам, камера `PlayerSpectator`, захват
`WindowManager::getMainWindow()->screenshot()`. Обновление меша в одном процессе
без перезапуска; дубликатов нет (старый узел `deleteLater`). Editor-based путь
(MCPBridge) сохранён как резерв; редактор использует свою логику и не затронут.

## Исходники
- `lab/stage34/standalone_src/AppWorldLogic.cpp` (+ копия в проекте `source/`).
- `lab/stage34/standalone_src/build_standalone.bat` (CMake + VS2022 BuildTools).
- `lab/stage34/standalone.py` — драйвер: cook A/B существующим `blender_cook.py`,
  конвертация canonical→бинарный меш, cmd, запуск exe, опрос status, PNG/метрики.
- Переиспользованы планы fixture A/B, материалы и настройки сцены этапа 34.

## Доказательство независимости от редактора
Во время прогона список процессов: только `RealCityPCG_x64` (PID 28160),
`Editor_double` отсутствует (`artifacts/stage34/sl3_processes.txt`).
GPU: NVIDIA RTX 4060, 3436 MiB, utilization 100% — фактический GPU-рендер.
Сборка: MSVC 19.44 (VS2022 BuildTools), CMake 4.3, Release, `UNIGINE_DOUBLE=1`.

## Измерения (sl3, один процесс)
| Вариант | native tris | cook | update | PNG |
|---|---|---|---|---|
| A | 416 | 2.59 s | 0.40 s | 573440 B |
| B | 512 | 2.47 s | 0.40 s | 540672 B |
| A | 416 | 2.44 s | 0.40 s | 589824 B |

Native counts совпадают с экспортом Blender (416/512). Update 0.40 с против
~0.07 с у editor-лаборатории (разница — ожидание settling-кадров, не ускорение
цель). Full HD 1920×1080, одинаковая камера/свет для A/B.

## PNG (просмотрены агентом)
`artifacts/stage34/sl2/standalone_A_1.png`, `standalone_B_2.png` — одно здание,
PBR-материалы, тени; B отличается парапетом (0.9 vs 0.5) и балконами восточного
фасада. Гео/семантика — в sidecar `*.meta.json` (double anchor EPSG:32637).

## Запуск
`lab/stage34/standalone_src/build_standalone.bat`, затем
`uv run python lab/stage34/standalone.py --launch --run-id <id>`.

## Ограничения
- Один подход (Mesh API); runtime FBX-импорт не исследовался (не нужен).
- Материалы грузятся по пути `.mat`; диагностические режимы (UV/normal/cutout)
  в standalone не переносились — только PBR-ключи.
- Editor-лаборатория остаётся основным инструментом авторинга и диагностики.

Commit: см. `research/stage34-live-bridge` (этот отчёт + standalone_src + standalone.py).
