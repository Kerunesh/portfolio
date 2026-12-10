using UnityEngine;

namespace RtsDemo
{
    /// <summary>Tiny procedural effects (no particle assets): scaling/fading spheres and rings.</summary>
    public class Effects : MonoBehaviour
    {
        float lifetime;
        float age;
        Vector3 startScale;
        Vector3 endScale;

        public static void Explosion(Vector3 at) => Spawn(at + Vector3.up * 0.8f, Prefabs.Fx, 0.5f, 0.6f, 4.5f);
        public static void Hit(Vector3 at) => Spawn(at, Prefabs.Fx, 0.18f, 0.2f, 1.1f);
        public static void MuzzleFlash(Vector3 at) => Spawn(at, Prefabs.Fx, 0.08f, 0.25f, 0.5f);

        public static void MoveMarker(Vector3 at)
        {
            GameObject ring = Prefabs.CreateRing(at + Vector3.up * 0.08f, Prefabs.MarkerMove, 1.8f);
            var fx = ring.AddComponent<Effects>();
            fx.Init(0.45f, new Vector3(2.2f, 1f, 2.2f), new Vector3(0.4f, 1f, 0.4f));
        }

        public static void AttackMarker(Unit target)
        {
            GameObject ring = Prefabs.CreateRing(target.transform.position + Vector3.up * 0.1f, Prefabs.MarkerAttack, 3f);
            ring.transform.SetParent(target.transform, true);
            var fx = ring.AddComponent<Effects>();
            fx.Init(0.5f, new Vector3(4.2f, 1f, 4.2f), new Vector3(2.6f, 1f, 2.6f));
        }

        static void Spawn(Vector3 at, Material mat, float life, float from, float to)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            Destroy(go.GetComponent<Collider>());
            go.transform.position = at;
            go.GetComponent<Renderer>().sharedMaterial = mat;
            var fx = go.AddComponent<Effects>();
            fx.Init(life, Vector3.one * from, Vector3.one * to);
        }

        void Init(float life, Vector3 from, Vector3 to)
        {
            lifetime = life;
            startScale = from;
            endScale = to;
            transform.localScale = from;
        }

        void Update()
        {
            age += Time.deltaTime;
            float t = Mathf.Clamp01(age / lifetime);
            transform.localScale = Vector3.Lerp(startScale, endScale, 1f - (1f - t) * (1f - t));
            if (t >= 1f) Destroy(gameObject);
        }
    }
}
