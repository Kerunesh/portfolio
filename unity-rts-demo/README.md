# RTS Controls Demo — Unity / C#

Демо керування військом у стратегії реального часу (RTS) на Unity 6.
Увесь світ збирається з коду з примітивів Unity: жодних куплених моделей чи текстур, тільки C#.

**▶ Грати в браузері:** https://kerunesh.github.io/portfolio/rts/

![Геймплей](docs/demo.gif)

## Що вміє

**Виділення**
- клік або рамка лівою кнопкою миші, `Shift` додає до виділення;
- подвійний клік виділяє всі видимі юніти того ж типу;
- групи: `Ctrl+1..9` призначити, `1..9` вибрати, подвійне натискання наводить камеру на групу.

**Накази**
- ПКМ по землі: рух **строєм**, який розвертається в бік руху; слоти розподіляються так, щоб юніти не перетинали шляхи один одному;
- ПКМ по ворогу: атака, `S`: стоп;
- без наказу юніти самі атакують ворога поруч і відповідають на вогонь.

**Юніти**
- рух через NavMesh: об'їзд скель, підйом на пагорби;
- корпус нахиляється за рельєфом, башта обертається до цілі;
- снаряди, здоров'я, смужки HP і вибухи.

**Камера й інтерфейс**
- RTS-камера: `WASD` / стрілки / край екрана / середня кнопка миші, `Q`/`E` обертання, колесо: зум, межі карти;
- мінікарта на RenderTexture з позначками юнітів і рамкою камери: ЛКМ переносить камеру, ПКМ відправляє туди виділених;
- HUD: лічильники, групи, підказки (`H`), екран перемоги чи поразки з рестартом (`R`).

## Технічно

| | |
|---|---|
| Рушій | Unity 6 (6000.6), Built-in RP, WebGL + Windows |
| Мова | C# |
| Навігація | AI Navigation (NavMeshSurface будується в рантаймі), NavMeshAgent |
| UI | IMGUI (без зовнішніх пакетів) |
| Збірка | `BuildTools` збирає проєкт однією командою, у тому числі з командного рядка |

```
Assets/Scripts/
  GameBootstrap.cs     генерація карти, NavMesh, світло, камера, армії, перевірка перемоги
  Unit.cs              юніт: накази, автоціль, бій, нахил за рельєфом, башта
  SelectionManager.cs  виділення, групи, накази
  Formation.cs         стрій, орієнтований за напрямком руху
  RtsCamera.cs         камера стратегії
  Minimap.cs           мінікарта
  Hud.cs               інтерфейс
  Projectile.cs, Effects.cs, Prefabs.cs
  AutoDemo.cs          сценарій для запису GIF (-autodemo <папка>)
  Editor/BuildTools.cs налаштування проєкту й збірки
```

Збірка з командного рядка:

```
Unity -batchmode -quit -projectPath . -executeMethod RtsDemo.EditorTools.BuildTools.BuildWebGL
```

---

*EN:* RTS unit control demo in Unity 6 / C#: box & click selection, control groups, formation moves,
attack orders with auto-targeting, NavMesh movement with terrain tilt, RTS camera, interactive minimap, HUD.
All content is generated from primitives at runtime — no third-party assets.
