using UnityEngine;
using UnityEngine.AI;

namespace RtsDemo
{
    /// <summary>
    /// Builds all game objects from Unity primitives at runtime, so the demo has no art assets.
    /// Materials live in Resources/Materials (created by the editor setup script).
    /// </summary>
    public static class Prefabs
    {
        public static Material Ground, Hill, Rock, PlayerBody, PlayerTurret, EnemyBody, EnemyTurret,
            ShellPlayer, ShellEnemy, Selection, MarkerMove, MarkerAttack, Fx;

        public static void LoadMaterials()
        {
            Ground = Load("Ground");
            Hill = Load("Hill");
            Rock = Load("Rock");
            PlayerBody = Load("PlayerBody");
            PlayerTurret = Load("PlayerTurret");
            EnemyBody = Load("EnemyBody");
            EnemyTurret = Load("EnemyTurret");
            ShellPlayer = Load("ShellPlayer");
            ShellEnemy = Load("ShellEnemy");
            Selection = Load("Selection");
            MarkerMove = Load("MarkerMove");
            MarkerAttack = Load("MarkerAttack");
            Fx = Load("Fx");
        }

        static Material Load(string name)
        {
            var m = Resources.Load<Material>("Materials/" + name);
            if (m == null) Debug.LogError("Missing material " + name);
            return m;
        }

        public static GameObject Primitive(PrimitiveType type, Transform parent, Vector3 localPos, Vector3 scale,
            Material mat, bool keepCollider = false)
        {
            GameObject go = GameObject.CreatePrimitive(type);
            if (!keepCollider) Object.Destroy(go.GetComponent<Collider>());
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().sharedMaterial = mat;
            return go;
        }

        public static Unit CreateTank(Team team, Vector3 position, Quaternion rotation)
        {
            bool player = team == Team.Player;
            var root = new GameObject(player ? "Player Tank" : "Enemy Tank");
            root.transform.SetPositionAndRotation(position, rotation);

            var col = root.AddComponent<BoxCollider>();
            col.center = new Vector3(0f, 0.6f, 0f);
            col.size = new Vector3(1.8f, 1.2f, 2.4f);

            var agent = root.AddComponent<NavMeshAgent>();
            agent.radius = 1.3f;
            agent.height = 1.4f;
            agent.speed = player ? 7f : 6f;
            agent.angularSpeed = 300f;
            agent.acceleration = 24f;
            agent.stoppingDistance = 0.2f;
            agent.avoidancePriority = Random.Range(30, 70);

            var model = new GameObject("Model").transform;
            model.SetParent(root.transform, false);

            Material body = player ? PlayerBody : EnemyBody;
            Material turretMat = player ? PlayerTurret : EnemyTurret;
            Primitive(PrimitiveType.Cube, model, new Vector3(0f, 0.45f, 0f), new Vector3(1.6f, 0.55f, 2.2f), body);
            Primitive(PrimitiveType.Cube, model, new Vector3(-0.75f, 0.3f, 0f), new Vector3(0.3f, 0.45f, 2.4f), turretMat);
            Primitive(PrimitiveType.Cube, model, new Vector3(0.75f, 0.3f, 0f), new Vector3(0.3f, 0.45f, 2.4f), turretMat);

            var turret = new GameObject("Turret").transform;
            turret.SetParent(model, false);
            turret.localPosition = new Vector3(0f, 0.85f, -0.1f);
            Primitive(PrimitiveType.Cylinder, turret, Vector3.zero, new Vector3(1.0f, 0.2f, 1.0f), turretMat);
            Primitive(PrimitiveType.Cube, turret, new Vector3(0f, 0.05f, 0.85f), new Vector3(0.18f, 0.18f, 1.3f), turretMat);
            var muzzle = new GameObject("Muzzle").transform;
            muzzle.SetParent(turret, false);
            muzzle.localPosition = new Vector3(0f, 0.05f, 1.55f);

            GameObject ring = CreateRing(position + Vector3.up * 0.12f, Selection, 3.0f, 0.13f);
            ring.transform.SetParent(root.transform, true);
            ring.SetActive(false);

            var unit = root.AddComponent<Unit>();
            unit.team = team;
            unit.visualModel = model;
            unit.turret = turret;
            unit.muzzle = muzzle;
            unit.selectionRing = ring;
            if (!player)
            {
                unit.maxHealth = 90f;
                unit.damage = 14f;
                unit.aggroRange = 11f;
            }
            unit.ResetHealth();
            return unit;
        }

        public static GameObject CreateShell(Vector3 position, Team team)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            Object.Destroy(go.GetComponent<Collider>());
            go.transform.position = position;
            go.transform.localScale = Vector3.one * 0.38f;
            go.GetComponent<Renderer>().sharedMaterial = team == Team.Player ? ShellPlayer : ShellEnemy;
            return go;
        }

        /// <summary>Flat circle outline (LineRenderer, radius 0.5 so that scale == diameter).</summary>
        public static GameObject CreateRing(Vector3 position, Material mat, float size, float width = 0.14f)
        {
            var go = new GameObject("Ring");
            go.transform.position = position;
            go.transform.localScale = new Vector3(size, 1f, size);
            var line = go.AddComponent<LineRenderer>();
            line.useWorldSpace = false;
            line.loop = true;
            line.sharedMaterial = mat;
            line.widthMultiplier = width;
            line.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            line.receiveShadows = false;
            const int segments = 40;
            line.positionCount = segments;
            for (int i = 0; i < segments; i++)
            {
                float a = i * Mathf.PI * 2f / segments;
                line.SetPosition(i, new Vector3(Mathf.Cos(a) * 0.5f, 0f, Mathf.Sin(a) * 0.5f));
            }
            return go;
        }
    }
}
