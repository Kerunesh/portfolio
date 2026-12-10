using UnityEngine;

namespace RtsDemo
{
    /// <summary>
    /// Minimap: a top-down orthographic camera renders the map into a RenderTexture,
    /// unit dots and the main camera position are drawn on top.
    /// LMB on the minimap moves the camera, RMB sends selected units there.
    /// </summary>
    public class Minimap : MonoBehaviour
    {
        public static Minimap Instance { get; private set; }

        public int sizePx = 210;
        public int marginPx = 14;

        Camera mapCam;
        RenderTexture texture;
        float halfSize;

        void Awake() => Instance = this;

        public void Init(float mapHalfSize)
        {
            halfSize = mapHalfSize;
            texture = new RenderTexture(256, 256, 16) { name = "Minimap" };

            var go = new GameObject("Minimap Camera");
            go.transform.SetParent(transform, false);
            go.transform.SetPositionAndRotation(new Vector3(0f, 120f, 0f), Quaternion.Euler(90f, 0f, 0f));
            mapCam = go.AddComponent<Camera>();
            mapCam.orthographic = true;
            mapCam.orthographicSize = halfSize;
            mapCam.clearFlags = CameraClearFlags.SolidColor;
            mapCam.backgroundColor = new Color(0.1f, 0.1f, 0.12f);
            mapCam.targetTexture = texture;
            mapCam.farClipPlane = 300f;

        }

        /// <summary>Minimap rect in screen coordinates (origin bottom-left, like Input.mousePosition).</summary>
        public Rect ScreenRect { get { float s = Mathf.Min(sizePx * Mathf.Max(1f, Screen.height / 900f), Screen.height * 0.3f, Screen.width * 0.3f); return new Rect(Screen.width - s - marginPx, marginPx, s, s); } }

        public bool ContainsScreenPoint(Vector2 p) => ScreenRect.Contains(p);

        void Update()
        {
            if (!SelectionManager.Instance.InputEnabled) return;
            Vector2 mouse = Input.mousePosition;
            if (!ContainsScreenPoint(mouse)) return;

            if (Input.GetMouseButton(0)) GameBootstrap.Instance.RtsCamera.FocusOn(ScreenToWorld(mouse), instant: true);
            if (Input.GetMouseButtonDown(1)) SelectionManager.Instance.MoveSelected(ScreenToWorld(mouse));
        }

        public Vector3 ScreenToWorld(Vector2 screenPoint)
        {
            Rect r = ScreenRect;
            float u = (screenPoint.x - r.x) / r.width;
            float v = (screenPoint.y - r.y) / r.height;
            return new Vector3(Mathf.Lerp(-halfSize, halfSize, u), 0f, Mathf.Lerp(-halfSize, halfSize, v));
        }

        Vector2 WorldToGui(Vector3 world)
        {
            Rect r = ScreenRect;
            float u = Mathf.InverseLerp(-halfSize, halfSize, world.x);
            float v = Mathf.InverseLerp(-halfSize, halfSize, world.z);
            return new Vector2(r.x + u * r.width, Screen.height - (r.y + v * r.height));
        }

        void OnGUI()
        {
            if (texture == null) return;
            Rect r = ScreenRect;
            var guiRect = new Rect(r.x, Screen.height - r.y - r.height, r.width, r.height);

            Hud.DrawRect(new Rect(guiRect.x - 3, guiRect.y - 3, guiRect.width + 6, guiRect.height + 6), new Color(0f, 0f, 0f, 0.6f));
            GUI.DrawTexture(guiRect, texture);

            foreach (Unit unit in Unit.All)
            {
                Vector2 p = WorldToGui(unit.transform.position);
                Color c = unit.team == Team.Player
                    ? (unit.IsSelected ? new Color(0.5f, 1f, 0.55f) : new Color(0.35f, 0.65f, 1f))
                    : new Color(1f, 0.35f, 0.3f);
                Hud.DrawRect(new Rect(p.x - 3, p.y - 3, 6, 6), c);
            }

            // Main camera position marker
            Transform rig = GameBootstrap.Instance.RtsCamera.transform;
            Vector2 cp = WorldToGui(rig.position);
            float s = GameBootstrap.Instance.RtsCamera.Cam.orthographicSize / halfSize * r.width * 0.5f;
            DrawFrame(new Rect(cp.x - s * 1.6f, cp.y - s, s * 3.2f, s * 2f), new Color(1f, 1f, 1f, 0.8f));
        }

        void DrawFrame(Rect rect, Color c)
        {
            Hud.DrawRect(new Rect(rect.x, rect.y, rect.width, 1.5f), c);
            Hud.DrawRect(new Rect(rect.x, rect.yMax, rect.width, 1.5f), c);
            Hud.DrawRect(new Rect(rect.x, rect.y, 1.5f, rect.height), c);
            Hud.DrawRect(new Rect(rect.xMax, rect.y, 1.5f, rect.height), c);
        }
    }
}
