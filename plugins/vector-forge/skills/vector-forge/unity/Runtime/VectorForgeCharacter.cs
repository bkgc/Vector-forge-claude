// VectorForge character driver: put on a character with the generated Animator (the importer builds
// <name>_Character.prefab with it). It sets the Animator parameters the importer created and receives the
// gameplay events baked into the clips.
//   character.Move(rb.linearVelocity, moveSpeed);   // Speed + facing: idle / walk / run and the right direction
//   character.Play("attack");                       // one-shot action (trigger "Attack"), back to idle when done
//   character.SetHold("stun", true);                // looping hold (bool "Stun") until set false
//   character.Die();  character.Revive();           // bool "Dead"
//   character.onEvent.AddListener(e => { if (e == "strike") DealDamage(); });
// Events come from the sheet JSON (meta.events): "strike" at the attack's reach frame, "spawn" on shoot/cast,
// "hit" when hurt starts, "ground" on the last death frame, "takeoff" on jumps, plus any you add in the spec.
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Events;

namespace VectorForge
{
    [Serializable] public class VectorForgeStringEvent : UnityEvent<string> { }

    [RequireComponent(typeof(Animator))]
    public class VectorForgeCharacter : MonoBehaviour
    {
        [Tooltip("Side-view sheets without left clips: flip the sprite when moving left (set by the importer)")]
        public bool flipWithDirection = true;
        [Tooltip("Top-down / isometric sheets: DirX and DirY pick the facing clip (set by the importer)")]
        public bool directional;
        [Tooltip("Below this speed the facing does not change (avoids jitter when stopping)")]
        public float faceDeadZone = 0.05f;
        [Tooltip("Gameplay events from the clips: strike, spawn, hit, ground, takeoff and your own")]
        public VectorForgeStringEvent onEvent = new VectorForgeStringEvent();

        public event Action<string> EventRaised;

        public Vector2 Facing { get; private set; } = Vector2.right;
        public bool IsDead => GetBool("Dead");

        Animator animator;
        SpriteRenderer sr;
        readonly Dictionary<string, AnimatorControllerParameterType> parameters = new Dictionary<string, AnimatorControllerParameterType>();

        void Awake()
        {
            animator = GetComponent<Animator>();
            sr = GetComponent<SpriteRenderer>();
            CacheParameters();
            if (directional) Facing = Vector2.down;
        }

        void CacheParameters()
        {
            parameters.Clear();
            if (animator == null || animator.runtimeAnimatorController == null) return;
            foreach (AnimatorControllerParameter p in animator.parameters) parameters[p.name] = p.type;
        }

        /// <summary>Speed from |velocity| / maxSpeed (0 idle, ~0.1+ walk, 0.6+ run) and facing from the direction.</summary>
        public void Move(Vector2 velocity, float maxSpeed)
        {
            float speed = maxSpeed > 0f ? velocity.magnitude / maxSpeed : velocity.magnitude;
            SetFloat("Speed", speed);
            if (velocity.magnitude > faceDeadZone) Face(velocity);
        }

        /// <summary>Sets Speed directly (0..1).</summary>
        public void SetSpeed(float normalized) => SetFloat("Speed", normalized);

        /// <summary>Turns to face a direction: DirX/DirY for directional sheets, flipX for side-view ones.</summary>
        public void Face(Vector2 dir)
        {
            if (dir.sqrMagnitude < 1e-6f) return;
            dir.Normalize();
            if (directional)
            {
                Facing = dir;
                // sheets with right (or side) clips but no left ones mirror the right clip
                bool mirror = flipWithDirection && dir.x < -1e-3f;
                SetFloat("DirX", mirror ? -dir.x : dir.x);
                SetFloat("DirY", dir.y);
                if (flipWithDirection && sr != null && Mathf.Abs(dir.x) > 1e-3f) sr.flipX = mirror;
                return;
            }
            if (Mathf.Abs(dir.x) < 1e-3f) return;
            Facing = dir.x < 0 ? Vector2.left : Vector2.right;
            SetFloat("DirX", Facing.x);
            if (flipWithDirection && sr != null) sr.flipX = dir.x < 0;
        }

        /// <summary>Plays a one-shot action ("attack", "cast", "hurt"...). Ignored while dead.</summary>
        public bool Play(string action)
        {
            if (IsDead) return false;
            string p = Param(action);
            if (!Has(p, AnimatorControllerParameterType.Trigger)) return false;
            animator.SetTrigger(p);
            return true;
        }

        /// <summary>Enters or leaves a looping hold ("stun", "block"...).</summary>
        public bool SetHold(string hold, bool on)
        {
            string p = Param(hold);
            if (!Has(p, AnimatorControllerParameterType.Bool)) return false;
            animator.SetBool(p, on);
            return true;
        }

        public void Die() => SetBool("Dead", true);
        public void Revive() => SetBool("Dead", false);

        /// <summary>Called by the AnimationEvents the importer adds to each clip.</summary>
        public void VectorForgeEvent(string name)
        {
            onEvent.Invoke(name);
            EventRaised?.Invoke(name);
        }

        /// <summary>"attack" / "heavy_attack" / "Attack" -> "Attack" / "HeavyAttack" (the importer's names).</summary>
        public static string Param(string name)
        {
            if (string.IsNullOrEmpty(name)) return name;
            var parts = name.Split(new[] { '_', '-', ' ' }, StringSplitOptions.RemoveEmptyEntries);
            var sb = new System.Text.StringBuilder();
            foreach (string part in parts) sb.Append(char.ToUpperInvariant(part[0])).Append(part.Substring(1));
            return sb.ToString();
        }

        bool Has(string name, AnimatorControllerParameterType type)
        {
            if (animator == null) return false;
            if (parameters.Count == 0) CacheParameters();
            return parameters.TryGetValue(name, out var t) && t == type;
        }

        void SetFloat(string name, float v) { if (Has(name, AnimatorControllerParameterType.Float)) animator.SetFloat(name, v); }
        void SetBool(string name, bool v) { if (Has(name, AnimatorControllerParameterType.Bool)) animator.SetBool(name, v); }
        bool GetBool(string name) => Has(name, AnimatorControllerParameterType.Bool) && animator.GetBool(name);
    }
}
