using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RtsDemo
{
    /// <summary>
    /// Entry point. Builds the whole demo at runtime: terrain with hills and rocks, NavMesh,
    /// lighting, RTS camera rig, minimap, HUD and two armies. The scene only contains this component.
    /// </summary>
    public class GameBootstrap : MonoBehaviour
    {
        public static GameBootstrap Instance { get; private set; }
        public static int UnitsLayer { get; private set; }
        public static int GroundMask { get; private set; }

        public const float MapHalfSize = 60f;

        public RtsCamera RtsCamera { get; private set; }
        public bool IsFinished { get; private set; }
        public bool PlayerWon { get; private set; }

        float nextCheck;

        void Awake()
        {
            Instance = this;
            Application.targetFrameRate = 60;
            UnitsLayer = LayerMask.NameToLayer("Units");
            if (UnitsLayer < 0) UnitsLayer = 2; // fallback: Ignore Raycast
            GroundMask = ~((1 << UnitsLayer) | (1 << 2));

            Random.InitState(7);
            Prefabs.LoadMaterials();
            BuildLighting();
            Transform environment = BuildEnvironment();
            BuildNavMesh(environment);
            Camera cam = BuildCamera();

            gameObject.AddComponent<Minimap>().Init(MapHalfSize);
            gameObject.AddComponent<SelectionManager>().Init(cam);
            gameObject.AddComponent<Hud>().Init(cam);

            SpawnArmies();

            if (AutoDemo.Requested(out string outDir))
                gameObject.AddComponent<AutoDemo>().Init(outDir);
        }

        void Update()
        {
            if (IsFinished || Time.time < nextCheck) return;
            nextCheck = Time.time + 0.5f;

            int player = 0, enemy = 0;
            foreach (Unit u in Unit.All)
            {
                if (!u.IsAlive) continue;
                if (u.team == Team.Player) player++; else enemy++;
            }
            if (enemy == 0 || player == 0)
            {
                IsFinished = true;
                PlayerWon = enemy == 0;
            }
        }

        public void Restart() => SceneManager.LoadScene(SceneManager.GetActiveScene().buildIndex);

        // ---------- World ----------

        void BuildLighting()
        {
            var lightGo = new GameObject("Sun");
            lightGo.transform.rotation = Quaternion.Euler(52f, -35f, 0f);
            var sun = lightGo.AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.intensity = 1.15f;
            sun.color = new Color(1f, 0.96f, 0.88f);
            sun.shadows = LightShadows.Soft;
            sun.shadowStrength = 0.6f;

            RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.62f, 0.66f, 0.75f);
            RenderSettings.ambientEquatorColor = new Color(0.5f, 0.47f, 0.42f);
            RenderSettings.ambientGroundColor = new Color(0.3f, 0.27f, 0.22f);
        }

        Transform BuildEnvironment()
        {
            var env = new GameObject("Environment").transform;

            GameObject ground = Prefabs.Primitive(PrimitiveType.Plane, env, Vector3.zero,
                new Vector3(MapHalfSize / 5f, 1f, MapHalfSize / 5f), Prefabs.Ground, keepCollider: true);
            ground.name = "Ground";

            // Hills: flattened, half-buried spheres with mesh colliders so units climb and tilt.
            AddHill(env, new Vector3(-8f, -1.4f, -12f), new Vector3(26f, 5.5f, 20f));
            AddHill(env, new Vector3(18f, -1.6f, 30f), new Vector3(22f, 6f, 26f));
            AddHill(env, new Vector3(-34f, -1.5f, 24f), new Vector3(20f, 5f, 16f));
            AddHill(env, new Vector3(30f, -1.4f, -38f), new Vector3(18f, 4.5f, 22f));

            // Rocks: obstacles the NavMesh routes around.
            for (int i = 0; i < 16; i++)
            {
                Vector3 pos = new Vector3(Random.Range(-50f, 50f), 0f, Random.Range(-50f, 50f));
                if (Vector3.Distance(pos, new Vector3(-36f, 0f, -32f)) < 14f) continue; // keep spawn clear
                float s = Random.Range(2.5f, 5.5f);
                GameObject rock = Prefabs.Primitive(PrimitiveType.Cube, env, pos + Vector3.up * s * 0.3f,
                    new Vector3(s, s * Random.Range(0.6f, 1.1f), s * Random.Range(0.8f, 1.4f)), Prefabs.Rock, keepCollider: true);
                rock.transform.rotation = Quaternion.Euler(Random.Range(-8f, 8f), Random.Range(0f, 360f), Random.Range(-8f, 8f));
                rock.name = "Rock";
            }
            return env;
        }

        static void AddHill(Transform parent, Vector3 pos, Vector3 scale)
        {
            GameObject hill = Prefabs.Primitive(PrimitiveType.Sphere, parent, pos, scale, Prefabs.Hill);
            hill.name = "Hill";
            hill.AddComponent<MeshCollider>().sharedMesh = hill.GetComponent<MeshFilter>().sharedMesh;
        }

        static void BuildNavMesh(Transform environment)
        {
            var surface = environment.gameObject.AddComponent<NavMeshSurface>();
            surface.collectObjects = CollectObjects.Children;
            surface.useGeometry = UnityEngine.AI.NavMeshCollectGeometry.PhysicsColliders;
            surface.BuildNavMesh();
        }

        Camera BuildCamera()
        {
            var rig = new GameObject("Camera Rig");
            rig.transform.SetPositionAndRotation(new Vector3(-28f, 0f, -24f), Quaternion.Euler(0f, 20f, 0f));

            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            camGo.transform.SetParent(rig.transform, false);
            camGo.transform.localPosition = new Vector3(0f, 52f, -44f);
            camGo.transform.localRotation = Quaternion.Euler(50f, 0f, 0f);
            var cam = camGo.AddComponent<Camera>();
            cam.orthographic = true;
            cam.orthographicSize = 17f;
            cam.nearClipPlane = 1f;
            cam.farClipPlane = 250f;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.16f, 0.15f, 0.14f);

            RtsCamera = rig.AddComponent<RtsCamera>();
            RtsCamera.mapHalfSize = MapHalfSize - 5f;
            RtsCamera.Init(cam);
            return cam;
        }

        void SpawnArmies()
        {
            // Player: 12 tanks in a loose block near the south-west corner.
            for (int i = 0; i < 12; i++)
            {
                var pos = new Vector3(-42f + (i % 4) * 4f, 0f, -38f + (i / 4) * 4.2f);
                Spawn(Team.Player, pos, Quaternion.Euler(0f, 35f, 0f));
            }

            // Enemy squads guarding the hills.
            for (int i = 0; i < 5; i++)
                Spawn(Team.Enemy, new Vector3(4f + (i % 3) * 4f, 0f, 10f + (i / 3) * 4f), Quaternion.Euler(0f, 210f, 0f));
            for (int i = 0; i < 4; i++)
                Spawn(Team.Enemy, new Vector3(36f + (i % 2) * 4f, 0f, -14f + (i / 2) * 4f), Quaternion.Euler(0f, 240f, 0f));
            for (int i = 0; i < 4; i++)
                Spawn(Team.Enemy, new Vector3(-20f + (i % 2) * 4f, 0f, 40f + (i / 2) * 4f), Quaternion.Euler(0f, 170f, 0f));
        }

        static void Spawn(Team team, Vector3 pos, Quaternion rot)
        {
            if (UnityEngine.AI.NavMesh.SamplePosition(pos, out UnityEngine.AI.NavMeshHit hit, 6f, UnityEngine.AI.NavMesh.AllAreas))
                pos = hit.position;
            Unit unit = Prefabs.CreateTank(team, pos, rot);
            SetLayerRecursive(unit.gameObject, UnitsLayer);
        }

        static void SetLayerRecursive(GameObject go, int layer)
        {
            go.layer = layer;
            foreach (Transform child in go.transform) SetLayerRecursive(child.gameObject, layer);
        }
    }
}
