// VectorForge VFX player: put on a VectorForge VFX prefab (the importer does it for specs with a "vfx" block).
// On enable it restarts the animation and any child ParticleSystems (sparks, smoke), then when the effect
// ends it destroys itself, disables itself (for pools) or keeps looping.
//   VectorForgeVFX.Spawn(explosionPrefab, hitPoint);   // fire-and-forget at the exact collision frame
// Magic sheets hold one row per element. Pick one when spawning, or switch later:
//   var nova = VectorForgeVFX.Spawn(novaPrefab, pos, "ice");            // one-shot: plays the "ice" row
//   var bolt = VectorForgeVFX.Spawn(boltPrefab, muzzle, "fire");        // phased: intro, then loops
//   bolt.End();                                                         // on hit: impact clip, then removed
using UnityEngine;

namespace VectorForge
{
    public class VectorForgeVFX : MonoBehaviour
    {
        public enum EndAction { Destroy, Disable, Loop }

        public EndAction onEnd = EndAction.Destroy;
        [Tooltip("Effect length in seconds (set by the importer from the frame durations)")]
        public float duration = 0.5f;
        [Tooltip("Random horizontal flip for variety (good for impacts, dust and explosions)")]
        public bool randomFlipX = true;

        [Header("Magic sheets")]
        [Tooltip("Element row to play (\"fire\", \"ice\"...). Empty plays the controller's default state")]
        public string element = "";
        [Tooltip("Intro, loop and end clips: plays <element>_initial (which flows into <element>_loop) until End()")]
        public bool phased;
        [Tooltip("Name of the end phase: \"end\" for vortex and portal, \"impact\" for projectiles")]
        public string endPhase = "end";
        [Tooltip("Length of the end clip in seconds (set by the importer)")]
        public float endDuration = 0.4f;
        [Tooltip("What happens after End(): Destroy, or Disable for pools")]
        public EndAction afterEnd = EndAction.Destroy;

        float timer;
        bool ending;
        Animator animator;
        SpriteRenderer sr;

        public static VectorForgeVFX Spawn(VectorForgeVFX prefab, Vector3 position, Transform parent = null)
        {
            var fx = Instantiate(prefab, position, Quaternion.identity, parent);
            if (!fx.phased) fx.onEnd = EndAction.Destroy;
            return fx;
        }

        public static VectorForgeVFX Spawn(VectorForgeVFX prefab, Vector3 position, string element, Transform parent = null)
        {
            var fx = Spawn(prefab, position, parent);
            fx.PlayElement(element);
            return fx;
        }

        void Awake()
        {
            animator = GetComponent<Animator>();
            sr = GetComponent<SpriteRenderer>();
        }

        void OnEnable()
        {
            timer = 0f;
            ending = false;
            if (phased) onEnd = EndAction.Loop;
            PlayCurrent();
            if (sr != null && randomFlipX)
                sr.flipX = Random.value < 0.5f;
            foreach (var ps in GetComponentsInChildren<ParticleSystem>())
            {
                ps.Clear(true);
                ps.Play(true);
            }
        }

        /// Switch to another element row and restart the effect (its intro, for phased spells).
        public void PlayElement(string newElement)
        {
            element = newElement ?? "";
            timer = 0f;
            ending = false;
            if (phased) onEnd = EndAction.Loop;
            PlayCurrent();
        }

        /// Phased spells: play the end (or impact) clip, then destroy or disable. Others: remove now.
        public void End()
        {
            if (ending) return;
            ending = true;
            timer = 0f;
            onEnd = afterEnd == EndAction.Loop ? EndAction.Destroy : afterEnd;
            string state = element + "_" + endPhase;
            if (phased && !string.IsNullOrEmpty(element) && HasState(state))
            {
                animator.Play(state, 0, 0f);
                duration = endDuration;
            }
            else
            {
                duration = 0f;
            }
        }

        void PlayCurrent()
        {
            if (animator == null || animator.runtimeAnimatorController == null) return;
            if (!string.IsNullOrEmpty(element))
            {
                string state = phased ? element + "_initial" : element;
                if (phased && !HasState(state)) state = element + "_loop";
                if (HasState(state))
                {
                    animator.Play(state, 0, 0f);
                    return;
                }
                Debug.LogWarning($"VectorForgeVFX: no state '{state}' on {name}; playing the default state.", this);
            }
            animator.Play(0, 0, 0f);
        }

        bool HasState(string state) =>
            animator != null && animator.HasState(0, Animator.StringToHash(state));

        void Update()
        {
            if (onEnd == EndAction.Loop) return;
            timer += Time.deltaTime;
            if (timer < duration) return;
            foreach (var ps in GetComponentsInChildren<ParticleSystem>())
                if (ps.IsAlive(true)) return; // let sparks finish
            if (onEnd == EndAction.Destroy) Destroy(gameObject);
            else gameObject.SetActive(false);
        }
    }
}
