using UnityEngine;

namespace RtsDemo
{
    /// <summary>IMGUI overlay: selection box, health bars, help panel, control groups, status messages.</summary>
    public class Hud : MonoBehaviour
    {
        public bool showHelp = true;

        Camera cam;
        GUIStyle label, title, small, center;

        public void Init(Camera camera) => cam = camera;

        public static void DrawRect(Rect rect, Color color)
        {
            Color old = GUI.color;
            GUI.color = color;
            GUI.DrawTexture(rect, Texture2D.whiteTexture);
            GUI.color = old;
        }

        void Update()
        {
            if (Input.GetKeyDown(KeyCode.H)) showHelp = !showHelp;
            if (Input.GetKeyDown(KeyCode.R) && GameBootstrap.Instance.IsFinished) GameBootstrap.Instance.Restart();
        }

        void EnsureStyles()
        {
            if (label != null) return;
            float k = Mathf.Max(1f, Screen.height / 720f);
            label = new GUIStyle(GUI.skin.label) { fontSize = Mathf.RoundToInt(13 * k), richText = true };
            label.normal.textColor = new Color(0.92f, 0.94f, 0.97f);
            small = new GUIStyle(label) { fontSize = Mathf.RoundToInt(12 * k) };
            title = new GUIStyle(label) { fontSize = Mathf.RoundToInt(15 * k), fontStyle = FontStyle.Bold };
            center = new GUIStyle(title) { alignment = TextAnchor.MiddleCenter, fontSize = Mathf.RoundToInt(28 * k) };
        }

        void OnGUI()
        {
            EnsureStyles();
            float k = Mathf.Max(1f, Screen.height / 720f);

            DrawHealthBars(k);
            DrawSelectionBox();
            DrawTopPanel(k);
            if (showHelp) DrawHelp(k);
            DrawGroups(k);
            DrawStatus(k);

            if (GameBootstrap.Instance.IsFinished)
            {
                bool won = GameBootstrap.Instance.PlayerWon;
                var r = new Rect(0, Screen.height * 0.35f, Screen.width, 60 * k);
                DrawRect(r, new Color(0f, 0f, 0f, 0.55f));
                GUI.Label(r, won ? "Victory!  Press R to restart" : "Defeat.  Press R to restart", center);
            }
        }

        void DrawHealthBars(float k)
        {
            foreach (Unit unit in Unit.All)
            {
                bool recentlyHit = Time.time - unit.LastDamagedTime < 3f;
                if (!unit.IsSelected && !recentlyHit && unit.Health >= unit.maxHealth) continue;

                Vector3 sp = cam.WorldToScreenPoint(unit.transform.position + Vector3.up * 2.2f);
                if (sp.z < 0) continue;
                float w = 34f * k, h = 5f * k;
                var r = new Rect(sp.x - w / 2, Screen.height - sp.y - h, w, h);
                DrawRect(new Rect(r.x - 1, r.y - 1, r.width + 2, r.height + 2), new Color(0, 0, 0, 0.7f));
                float pct = unit.Health / unit.maxHealth;
                Color c = pct > 0.6f ? new Color(0.35f, 0.9f, 0.4f) : pct > 0.3f ? new Color(1f, 0.8f, 0.2f) : new Color(1f, 0.3f, 0.25f);
                DrawRect(new Rect(r.x, r.y, r.width * pct, r.height), c);
            }
        }

        void DrawSelectionBox()
        {
            SelectionManager sel = SelectionManager.Instance;
            if (!sel.IsDragging || Vector2.Distance(sel.DragStart, sel.DragEnd) < 8f) return;
            Rect s = SelectionManager.ScreenRect(sel.DragStart, sel.DragEnd);
            var r = new Rect(s.x, Screen.height - s.yMax, s.width, s.height);
            DrawRect(r, new Color(0.4f, 1f, 0.5f, 0.15f));
            Color edge = new Color(0.5f, 1f, 0.55f, 0.9f);
            DrawRect(new Rect(r.x, r.y, r.width, 1.5f), edge);
            DrawRect(new Rect(r.x, r.yMax - 1.5f, r.width, 1.5f), edge);
            DrawRect(new Rect(r.x, r.y, 1.5f, r.height), edge);
            DrawRect(new Rect(r.xMax - 1.5f, r.y, 1.5f, r.height), edge);
        }

        void DrawTopPanel(float k)
        {
            int player = 0, enemy = 0;
            foreach (Unit u in Unit.All)
            {
                if (!u.IsAlive) continue;
                if (u.team == Team.Player) player++; else enemy++;
            }
            var r = new Rect(12 * k, 12 * k, 300 * k, 50 * k);
            DrawRect(r, new Color(0.05f, 0.06f, 0.09f, 0.75f));
            GUI.Label(new Rect(r.x + 10 * k, r.y + 5 * k, r.width, 22 * k), "RTS Controls Demo  <color=#b8c0d0>· Unity · C#</color>", title);
            GUI.Label(new Rect(r.x + 10 * k, r.y + 26 * k, r.width, 20 * k),
                $"<color=#6fb0ff>Your units: {player}</color>    <color=#ff6b5e>Enemy: {enemy}</color>    Selected: {SelectionManager.Instance.Selected.Count}", small);
        }

        void DrawHelp(float k)
        {
            string[] lines =
            {
                "<b>LMB</b> click / drag - select  (<b>Shift</b> adds)",
                "<b>Double click</b> - all visible units of a kind",
                "<b>RMB</b> ground - move in formation",
                "<b>RMB</b> enemy - attack",
                "<b>Ctrl+1..9</b> - set group, <b>1..9</b> - select (x2 - focus)",
                "<b>S</b> - stop    <b>WASD</b> / arrows / <b>MMB</b> drag - pan",
                "<b>Q/E</b> - rotate    <b>Wheel</b> - zoom",
                "<b>Minimap</b>: LMB - jump, RMB - move    <b>H</b> - hide help",
            };
            float lh = 18f * k;
            var r = new Rect(12 * k, 70 * k, 330 * k, lines.Length * lh + 12 * k);
            DrawRect(r, new Color(0.05f, 0.06f, 0.09f, 0.65f));
            for (int i = 0; i < lines.Length; i++)
                GUI.Label(new Rect(r.x + 10 * k, r.y + 6 * k + i * lh, r.width, lh), lines[i], small);
        }

        void DrawGroups(float k)
        {
            float x = 12 * k;
            float y = Screen.height - 40 * k;
            for (int i = 1; i <= 9; i++)
            {
                int count = SelectionManager.Instance.GroupCount(i);
                if (count == 0) continue;
                var r = new Rect(x, y, 52 * k, 28 * k);
                DrawRect(r, new Color(0.1f, 0.3f, 0.6f, 0.8f));
                GUI.Label(new Rect(r.x + 7 * k, r.y + 4 * k, r.width, r.height), $"<b>{i}</b>  ×{count}", label);
                x += 58 * k;
            }
        }

        void DrawStatus(float k)
        {
            SelectionManager sel = SelectionManager.Instance;
            float age = Time.unscaledTime - sel.LastActionTime;
            if (age > 1.8f || string.IsNullOrEmpty(sel.LastAction)) return;
            Color old = GUI.color;
            GUI.color = new Color(1, 1, 1, Mathf.Clamp01(1.8f - age) * 1.5f);
            var r = new Rect(Screen.width / 2f - 160 * k, 14 * k, 320 * k, 30 * k);
            DrawRect(r, new Color(0.05f, 0.06f, 0.09f, 0.7f));
            var st = new GUIStyle(title) { alignment = TextAnchor.MiddleCenter };
            GUI.Label(r, sel.LastAction, st);
            GUI.color = old;
        }
    }
}
