# Этап №34 — Standalone UNIGINE Release Lab (исправление и приёмка)

Статус: **ACCEPTED** — нативные кадры получены и лично просмотрены.

## Фактическая причина белых кадров
Здание создавалось только при приходе новой команды, а рендер приостанавливался
при потере фокуса окна. При самостоятельном запуске (без активного драйвера либо
с потерей фокуса) приложение показывало пустую сцену. Самодельный расчёт
кватерниона камеры (`camera_quat`) был хрупким.

## Исправления
- Нативное автокадрирование по `getWorldBoundSphere()` + `Node::setWorldDirection`
  (расчёт кватерниона удалён); пресеты 3/4, front, side, top; камера фиксируется
  для одинакового кадра A/B/A.
- `Engine::setBackgroundUpdate(BACKGROUND_UPDATE_RENDER_ALWAYS)` — рендер без фокуса.
- Здание строится при init из последнего меша (сцена никогда не пуста).
- Per-corner экспорт из Blender сохраняет UV-развёртку и corner normals; в UNIGINE
  `createTangents()`/`createBounds()`.
- Ожидание готовности кадра (settling + mtime PNG) до записи статуса; удаление
  устаревших cmd/status; автоотклонение пустых/однотонных PNG (PIL std).

## Штатные инструменты SDK
Mesh API (`addSurface/addVertex/addNormal/addTexCoord0/addIndex`, `createTangents`,
`createBounds`), `ObjectMeshDynamic`, `Materials::loadMaterial`,
`Node::setWorldDirection`, `Object::getWorldBoundSphere`,
`Engine::setBackgroundUpdate`, `WindowManager::getMainWindow()->screenshot`.
Изучены примеры orbit_camera_controller, camera_zoom, cad_like_view.

## Результаты A/B/A (один процесс, без Editor/MCPBridge)
416 / 512 / 416 трис (native == export). cook ~2.5 s, update ~2.0 s.
Все 6 кадров valid (std 13–20), здание полностью в кадре, материалы/тени/UV/нормали
корректны; B отличается парапетом и восточными балконами; A восстановлен; дубликатов нет.
Рендер без фокуса подтверждён отдельным кадром. Приложение оставлено открытым (PID 11372).

## PNG (лично просмотрены)
`artifacts/stage34/slfix6/standalone_{A,B,A}_34_{1,2,3}.png`,
`standalone_A_{front,side,top}_{4,5,6}.png`, `unfocused_check.png`.

## Ограничения
Разрешение 2378×1291 (DPI-масштаб, не строго 1920×1080 — допустимо). Диагностические
UV/normal/cutout-режимы в standalone не переносились (только PBR-ключи).

Commit: `research/stage34-live-bridge` (этот отчёт + standalone_src + standalone.py).
