using System;
using System.Collections;
using System.IO;
using UnityEngine;

namespace RtsDemo
{
    /// <summary>
    /// Scripted showcase used to record the README GIF: run the player with
    /// <c>-autodemo &lt;folder&gt;</c> and it drives the same public API a player uses
    /// (box select, control group, formation move, attack) while saving frames.
    /// </summary>
    public class AutoDemo : MonoBehaviour
    {
        const int CaptureFps = 15;
        const int SimFps = 30;

        string outDir;
        int frame;
        int captured;
        Vector2 cursor;
        bool showCursor;

        public static bool Requested(out string dir)
        {
            dir = null;
            string[] args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-autodemo") dir = args[i + 1];
            return dir != null;
        }

        public void Init(string dir)
        {
            outDir = dir;
            Directory.CreateDirectory(Path.Combine(outDir, "frames"));
            Time.captureFramerate = SimFps;
            SelectionManager.Instance.InputEnabled = false;
            GameBootstrap.Instance.RtsCamera.InputEnabled = false;
            StartCoroutine(Run());
        }

        void LateUpdate()
        {
            frame++;
            if (frame % (SimFps / CaptureFps) == 0)
                ScreenCapture.CaptureScreenshot(Path.Combine(outDir, "frames", $"f{captured++:0000}.png"));
        }

        IEnumerator Wait(float seconds)
        {
            int frames = Mathf.RoundToInt(seconds * SimFps);
            for (int i = 0; i < frames; i++) yield return null;
        }

        IEnumerator MoveCursor(Vector2 to, float seconds)
        {
            showCursor = true;
            Vector2 from = cursor;
            int frames = Mathf.Max(1, Mathf.RoundToInt(seconds * SimFps));
            for (int i = 1; i <= frames; i++)
            {
                float t = Mathf.SmoothStep(0f, 1f, i / (float)frames);
                cursor = Vector2.Lerp(from, to, t);
                if (SelectionManager.Instance.IsDragging) SelectionManager.Instance.UpdateBox(cursor);
                yield return null;
            }
        }

        Vector2 Screen(Vector3 world) => GameBootstrap.Instance.RtsCamera.Cam.WorldToScreenPoint(world);

        IEnumerator Run()
        {
            RtsCamera rtsCam = GameBootstrap.Instance.RtsCamera;
            SelectionManager sel = SelectionManager.Instance;
            yield return null;

            cursor = new Vector2(UnityEngine.Screen.width * 0.55f, UnityEngine.Screen.height * 0.6f);
            rtsCam.FocusOn(new Vector3(-34f, 0f, -30f), instant: true);
            rtsCam.SetZoom(16f);
            yield return Wait(0.8f);

            // 1. Box-select the army.
            Vector2 min = new Vector2(float.MaxValue, float.MaxValue), max = new Vector2(float.MinValue, float.MinValue);
            foreach (Unit u in Unit.All)
            {
                if (u.team != Team.Player) continue;
                Vector2 p = Screen(u.transform.position);
                min = Vector2.Min(min, p);
                max = Vector2.Max(max, p);
            }
            Vector2 a = min - new Vector2(40f, 40f), b = max + new Vector2(40f, 50f);
            Vector2 start = new Vector2(a.x, b.y), end = new Vector2(b.x, a.y);
            yield return MoveCursor(start, 0.6f);
            sel.BeginBox(start);
            yield return MoveCursor(end, 0.9f);
            yield return Wait(0.15f);
            sel.EndBox(false);
            yield return Wait(0.4f);

            sel.AssignGroup(1);
            yield return Wait(0.6f);

            // 2. Formation move over the hill.
            Vector3 moveTarget = new Vector3(-5f, 0f, -5f);
            yield return MoveCursor(Screen(moveTarget), 0.6f);
            sel.MoveSelected(moveTarget);
            for (int i = 0; i < 4 * SimFps; i++)
            {
                rtsCam.FocusOn(Formation.Centroid(sel.Selected));
                cursor = Screen(moveTarget);
                yield return null;
            }

            // 3. Attack the nearest enemy squad.
            Unit target = null;
            float best = float.MaxValue;
            foreach (Unit u in Unit.All)
            {
                if (u.team != Team.Enemy) continue;
                float d = (u.transform.position - moveTarget).sqrMagnitude;
                if (d < best) { best = d; target = u; }
            }
            if (target != null)
            {
                yield return MoveCursor(Screen(target.transform.position), 0.6f);
                sel.AttackWithSelected(target);
            }
            for (int i = 0; i < 11 * SimFps; i++)
            {
                if (sel.Selected.Count > 0) rtsCam.FocusOn(Formation.Centroid(sel.Selected) + new Vector3(4f, 0f, 6f));
                if (target != null) cursor = Screen(target.transform.position);
                yield return null;
            }

            showCursor = false;
            yield return Wait(0.5f);
            Application.Quit();
        }

        void OnGUI()
        {
            if (!showCursor) return;
            float x = cursor.x, y = UnityEngine.Screen.height - cursor.y;
            // Simple arrow cursor made of rectangles.
            for (int i = 0; i < 16; i++)
            {
                Hud.DrawRect(new Rect(x - 1, y + i - 1, i * 0.62f + 2, 1.6f), Color.black);
                Hud.DrawRect(new Rect(x, y + i, i * 0.62f, 1f), Color.white);
            }
        }
    }
}
