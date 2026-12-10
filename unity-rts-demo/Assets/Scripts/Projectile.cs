using UnityEngine;

namespace RtsDemo
{
    /// <summary>Simple homing shell: flies to the target and applies damage on arrival.</summary>
    public class Projectile : MonoBehaviour
    {
        const float Speed = 28f;

        Unit target;
        float damage;
        Vector3 lastTargetPos;

        public static void Spawn(Unit shooter, Unit target)
        {
            Vector3 start = shooter.muzzle != null ? shooter.muzzle.position : shooter.transform.position + Vector3.up;
            GameObject go = Prefabs.CreateShell(start, shooter.team);
            var p = go.AddComponent<Projectile>();
            p.target = target;
            p.damage = shooter.damage;
            p.lastTargetPos = target.transform.position + Vector3.up * 0.6f;
            Effects.MuzzleFlash(start);
        }

        void Update()
        {
            if (target != null && target.IsAlive)
                lastTargetPos = target.transform.position + Vector3.up * 0.6f;

            transform.position = Vector3.MoveTowards(transform.position, lastTargetPos, Speed * Time.deltaTime);
            if ((transform.position - lastTargetPos).sqrMagnitude < 0.04f)
            {
                if (target != null && target.IsAlive) target.TakeDamage(damage);
                Effects.Hit(transform.position);
                Destroy(gameObject);
            }
        }
    }
}
