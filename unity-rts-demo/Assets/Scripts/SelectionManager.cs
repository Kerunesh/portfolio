using System.Collections.Generic;
using UnityEngine;

namespace RtsDemo
{
    /// <summary>
    /// Unit selection and orders:
    ///  LMB click / drag box — select (Shift adds), double click — all visible units of the same kind;
    ///  RMB on ground — move in formation, RMB on enemy — attack;
    ///  Ctrl+1..9 — assign control group, 1..9 — select it (press twice to focus camera); S — stop.
    /// </summary>
    public class SelectionManager : MonoBehaviour
    {
        public static SelectionManager Instance { get; private set; }

        public float formationSpacing = 3.8f;
        public bool InputEnabled { get; set; } = true;

        public readonly List<Unit> Selected = new List<Unit>();
        readonly Dictionary<int, List<Unit>> groups = new Dictionary<int, List<Unit>>();

        public bool IsDragging { get; private set; }
        public Vector2 DragStart { get; private set; }
        public Vector2 DragEnd { get; private set; }

        public string LastAction { get; private set; } = "";
        public float LastActionTime { get; private set; } = -100f;

        Camera cam;
        float lastClickTime;
        int lastGroupKey = -1;
        float lastGroupTime;

        void Awake() => Instance = this;

        public void Init(Camera camera) => cam = camera;

        void Update()
        {
            Selected.RemoveAll(u => u == null || !u.IsAlive);
            if (!InputEnabled) return;

            Vector2 mouse = Input.mousePosition;
            bool overMinimap = Minimap.Instance.ContainsScreenPoint(mouse);

            if (Input.GetMouseButtonDown(0) && !overMinimap) BeginBox(mouse);
            if (IsDragging && Input.GetMouseButton(0)) UpdateBox(mouse);
            if (IsDragging && Input.GetMouseButtonUp(0)) EndBox(ShiftHeld());

            if (Input.GetMouseButtonDown(1) && !overMinimap) CommandAt(mouse);
            if (Input.GetKeyDown(KeyCode.S)) StopSelected();

            HandleControlGroups();
        }

        static bool ShiftHeld() => Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
        static bool CtrlHeld() => Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl)
                                  || Input.GetKey(KeyCode.LeftCommand);

        // ---------- Selection ----------

        public void BeginBox(Vector2 screenPoint)
        {
            IsDragging = true;
            DragStart = DragEnd = screenPoint;
        }

        public void UpdateBox(Vector2 screenPoint) => DragEnd = screenPoint;

        public void EndBox(bool additive)
        {
            IsDragging = false;
            if (!additive) ClearSelection();

            if (Vector2.Distance(DragStart, DragEnd) < 8f)
            {
                bool doubleClick = Time.unscaledTime - lastClickTime < 0.3f;
                lastClickTime = Time.unscaledTime;
                Unit clicked = UnitAtScreenPoint(DragEnd);
                if (clicked != null && clicked.team == Team.Player)
                {
                    if (doubleClick) SelectAllVisibleOfKind(clicked.kind);
                    else Toggle(clicked, additive);
                }
                return;
            }

            Rect rect = ScreenRect(DragStart, DragEnd);
            foreach (Unit unit in Unit.All)
            {
                if (unit.team != Team.Player || !unit.IsAlive) continue;
                Vector3 sp = cam.WorldToScreenPoint(unit.transform.position);
                if (sp.z > 0 && rect.Contains(sp)) Add(unit);
            }
        }

        public void SelectAllVisibleOfKind(string kind)
        {
            foreach (Unit unit in Unit.All)
            {
                if (unit.team != Team.Player || unit.kind != kind) continue;
                Vector3 vp = cam.WorldToViewportPoint(unit.transform.position);
                if (vp.z > 0 && vp.x is >= 0 and <= 1 && vp.y is >= 0 and <= 1) Add(unit);
            }
        }

        public void Select(IEnumerable<Unit> units)
        {
            ClearSelection();
            foreach (Unit u in units) Add(u);
        }

        void Toggle(Unit unit, bool additive)
        {
            if (additive && Selected.Contains(unit))
            {
                Selected.Remove(unit);
                unit.SetSelected(false);
            }
            else Add(unit);
        }

        void Add(Unit unit)
        {
            if (unit == null || !unit.IsAlive || Selected.Contains(unit)) return;
            Selected.Add(unit);
            unit.SetSelected(true);
        }

        public void ClearSelection()
        {
            foreach (Unit unit in Selected)
                if (unit != null) unit.SetSelected(false);
            Selected.Clear();
        }

        // ---------- Orders ----------

        public void CommandAt(Vector2 screenPoint)
        {
            if (Selected.Count == 0) return;

            Unit clicked = UnitAtScreenPoint(screenPoint);
            if (clicked != null && clicked.team != Team.Player)
            {
                AttackWithSelected(clicked);
                return;
            }

            Ray ray = cam.ScreenPointToRay(screenPoint);
            if (Physics.Raycast(ray, out RaycastHit hit, 1000f, GameBootstrap.GroundMask))
                MoveSelected(hit.point);
        }

        public void MoveSelected(Vector3 point)
        {
            if (Selected.Count == 0) return;
            Vector3 from = Formation.Centroid(Selected);
            List<Vector3> slots = Formation.Grid(point, from, Selected.Count, formationSpacing);

            // Assign slots so units do not cross paths: sort both by the lateral axis.
            Vector3 right = Vector3.Cross(Vector3.up, (point - from).normalized);
            var units = new List<Unit>(Selected);
            units.Sort((a, b) => Vector3.Dot(a.transform.position, right).CompareTo(Vector3.Dot(b.transform.position, right)));
            slots.Sort((a, b) => Vector3.Dot(a, right).CompareTo(Vector3.Dot(b, right)));

            for (int i = 0; i < units.Count; i++) units[i].MoveTo(slots[i]);
            Effects.MoveMarker(point);
            Announce($"Move: {units.Count} units");
        }

        public void AttackWithSelected(Unit enemy)
        {
            foreach (Unit unit in Selected) unit.Attack(enemy);
            Effects.AttackMarker(enemy);
            Announce($"Attack: {Selected.Count} units");
        }

        public void StopSelected()
        {
            foreach (Unit unit in Selected) unit.Stop();
            if (Selected.Count > 0) Announce("Stop");
        }

        // ---------- Control groups ----------

        void HandleControlGroups()
        {
            for (int i = 1; i <= 9; i++)
            {
                if (!Input.GetKeyDown(KeyCode.Alpha0 + i)) continue;
                if (CtrlHeld()) AssignGroup(i);
                else SelectGroup(i);
            }
        }

        public void AssignGroup(int index)
        {
            groups[index] = new List<Unit>(Selected);
            Announce($"Group {index} assigned ({Selected.Count})");
        }

        public void SelectGroup(int index)
        {
            if (!groups.TryGetValue(index, out List<Unit> group)) return;
            group.RemoveAll(u => u == null || !u.IsAlive);
            if (group.Count == 0) return;

            bool doubleTap = lastGroupKey == index && Time.unscaledTime - lastGroupTime < 0.35f;
            lastGroupKey = index;
            lastGroupTime = Time.unscaledTime;

            Select(group);
            if (doubleTap) GameBootstrap.Instance.RtsCamera.FocusOn(Formation.Centroid(group));
            Announce($"Group {index}");
        }

        public int GroupCount(int index) =>
            groups.TryGetValue(index, out List<Unit> g) ? g.FindAll(u => u != null && u.IsAlive).Count : 0;

        // ---------- Helpers ----------

        Unit UnitAtScreenPoint(Vector2 screenPoint)
        {
            Ray ray = cam.ScreenPointToRay(screenPoint);
            if (Physics.Raycast(ray, out RaycastHit hit, 1000f))
                return hit.collider.GetComponentInParent<Unit>();
            return null;
        }

        public static Rect ScreenRect(Vector2 a, Vector2 b) =>
            Rect.MinMaxRect(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y), Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y));

        void Announce(string text)
        {
            LastAction = text;
            LastActionTime = Time.unscaledTime;
        }
    }
}
