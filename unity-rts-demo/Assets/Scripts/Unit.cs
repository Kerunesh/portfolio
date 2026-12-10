using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace RtsDemo
{
    public enum Team { Player, Enemy }

    /// <summary>
    /// A combat unit driven by a NavMeshAgent: move orders, attack orders,
    /// auto-targeting when idle, turret aiming and alignment with the terrain slope.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class Unit : MonoBehaviour
    {
        public static readonly List<Unit> All = new List<Unit>();

        [Header("Identity")]
        public Team team = Team.Player;
        public string kind = "Tank";

        [Header("Combat")]
        public float maxHealth = 100f;
        public float damage = 20f;
        public float attackRange = 9f;
        public float aggroRange = 12f;
        public float fireCooldown = 1.1f;

        [Header("Visuals")]
        public Transform visualModel;
        public Transform turret;
        public Transform muzzle;
        public GameObject selectionRing;
        public float tiltSpeed = 10f;

        public float Health { get; private set; }
        public bool IsAlive => Health > 0f;
        public bool IsSelected { get; private set; }
        public Unit Target { get; private set; }
        public float LastDamagedTime { get; private set; } = -100f;

        NavMeshAgent agent;
        bool hasMoveOrder;
        float nextFireTime;
        float nextRepathTime;

        void Awake()
        {
            agent = GetComponent<NavMeshAgent>();
            Health = maxHealth;
        }

        /// <summary>Call after changing maxHealth from code.</summary>
        public void ResetHealth() => Health = maxHealth;

        void OnEnable() => All.Add(this);
        void OnDisable() => All.Remove(this);

        void Update()
        {
            if (!IsAlive) return;

            if (hasMoveOrder && !agent.pathPending && agent.remainingDistance <= agent.stoppingDistance + 0.2f)
                hasMoveOrder = false;

            if (Target != null && !Target.IsAlive) Target = null;
            if (Target == null && !hasMoveOrder) Target = FindClosestEnemy(aggroRange);
            if (Target != null) UpdateAttack();

            AlignWithTerrain();
            AimTurret();
        }

        // ---------- Orders ----------

        public void SetSelected(bool selected)
        {
            IsSelected = selected;
            if (selectionRing != null) selectionRing.SetActive(selected);
        }

        public void MoveTo(Vector3 destination)
        {
            Target = null;
            hasMoveOrder = true;
            agent.isStopped = false;
            agent.SetDestination(destination);
        }

        public void Attack(Unit enemy)
        {
            if (enemy == null || enemy.team == team) return;
            hasMoveOrder = false;
            Target = enemy;
            nextRepathTime = 0f;
        }

        public void Stop()
        {
            hasMoveOrder = false;
            Target = null;
            agent.ResetPath();
        }

        // ---------- Combat ----------

        void UpdateAttack()
        {
            float distance = Vector3.Distance(transform.position, Target.transform.position);
            if (distance > attackRange)
            {
                agent.isStopped = false;
                if (Time.time >= nextRepathTime)
                {
                    agent.SetDestination(Target.transform.position);
                    nextRepathTime = Time.time + 0.25f;
                }
                return;
            }

            agent.isStopped = true;
            FaceTowards(Target.transform.position);

            if (Time.time >= nextFireTime && IsTurretAimed())
            {
                nextFireTime = Time.time + fireCooldown * Random.Range(0.9f, 1.1f);
                Projectile.Spawn(this, Target);
            }
        }

        public void TakeDamage(float amount)
        {
            if (!IsAlive) return;
            Health = Mathf.Max(0f, Health - amount);
            LastDamagedTime = Time.time;

            // Fight back if idle.
            if (Target == null && !hasMoveOrder)
            {
                Unit attacker = FindClosestEnemy(aggroRange * 1.5f);
                if (attacker != null) Target = attacker;
            }

            if (!IsAlive) Die();
        }

        void Die()
        {
            SetSelected(false);
            Effects.Explosion(transform.position);
            gameObject.SetActive(false);
            Destroy(gameObject, 0.1f);
        }

        Unit FindClosestEnemy(float radius)
        {
            Unit best = null;
            float bestSqr = radius * radius;
            foreach (Unit other in All)
            {
                if (other.team == team || !other.IsAlive) continue;
                float sqr = (other.transform.position - transform.position).sqrMagnitude;
                if (sqr < bestSqr)
                {
                    bestSqr = sqr;
                    best = other;
                }
            }
            return best;
        }

        // ---------- Visuals ----------

        void FaceTowards(Vector3 point)
        {
            Vector3 dir = point - transform.position;
            dir.y = 0f;
            if (dir.sqrMagnitude < 0.01f) return;
            transform.rotation = Quaternion.RotateTowards(
                transform.rotation, Quaternion.LookRotation(dir), agent.angularSpeed * 0.5f * Time.deltaTime);
        }

        void AimTurret()
        {
            if (turret == null) return;
            Vector3 dir = Target != null ? Target.transform.position - turret.position : transform.forward;
            dir.y = 0f;
            if (dir.sqrMagnitude < 0.01f) return;
            turret.rotation = Quaternion.RotateTowards(turret.rotation, Quaternion.LookRotation(dir, Vector3.up), 240f * Time.deltaTime);
        }

        bool IsTurretAimed()
        {
            if (turret == null) return true;
            Vector3 dir = Target.transform.position - turret.position;
            dir.y = 0f;
            return Vector3.Angle(turret.forward, dir) < 8f;
        }

        /// <summary>Tilts the visual model to match the ground normal (hills, ramps).</summary>
        void AlignWithTerrain()
        {
            if (visualModel == null) return;

            Vector3 rayStart = transform.position + Vector3.up * 1.5f;
            if (Physics.Raycast(rayStart, Vector3.down, out RaycastHit hit, 4f, GameBootstrap.GroundMask) && hit.normal.y > 0.75f)
            {
                Vector3 forward = Vector3.ProjectOnPlane(transform.forward, hit.normal).normalized;
                if (forward != Vector3.zero)
                {
                    Quaternion target = Quaternion.LookRotation(forward, hit.normal);
                    visualModel.rotation = Quaternion.Lerp(visualModel.rotation, target, Time.deltaTime * tiltSpeed);
                }
            }
        }
    }
}
