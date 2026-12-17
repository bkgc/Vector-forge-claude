// VectorForge hurtbox and hitboxes: the importer puts this on <name>_Character.prefab with the boxes measured
// from each frame of the sheet (frames[].hurtbox / hitbox in the JSON).
//   - body (BoxCollider2D) follows the hurtbox of the frame on screen, mirrored with flipX: that is what
//     enemies' hits overlap.
//   - On attack frames the hitbox is checked with Physics2D.OverlapBox against targetLayers, and onHit fires
//     once per collider per swing (the swing ends when a frame without a hitbox shows).
//   hitboxes.onHit.AddListener(c => c.GetComponentInParent<Health>()?.Damage(10));
// The strike frame also raises the "strike" AnimationEvent, if you prefer to deal damage from code.
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Events;

namespace VectorForge
{
    [Serializable] public class VectorForgeHitEvent : UnityEvent<Collider2D> { }

    [RequireComponent(typeof(SpriteRenderer))]
    public class VectorForgeHitboxes : MonoBehaviour
    {
        [Tooltip("Collider that follows the body (hurtbox) of each frame")]
        public BoxCollider2D body;
        [Tooltip("Layers the attack hitbox can hit")]
        public LayerMask targetLayers = ~0;
        [Tooltip("Ignore colliders on this GameObject and its children")]
        public bool ignoreSelf = true;
        [Tooltip("Called once per collider per swing when the hitbox overlaps it")]
        public VectorForgeHitEvent onHit = new VectorForgeHitEvent();

        [Header("Measured by the importer (cell pixels, top-left origin)")]
        public string[] frameNames = new string[0];
        public Rect[] hurtboxes = new Rect[0];
        public Rect[] hitboxes = new Rect[0];

        public event Action<Collider2D> Hit;
        /// <summary>The hitbox of the frame on screen in world space, if this frame attacks.</summary>
        public bool TryGetHitbox(out Vector2 center, out Vector2 size)
        {
            center = size = Vector2.zero;
            if (current < 0 || hitboxes[current].width <= 0) return false;
            ToWorld(hitboxes[current], out center, out size);
            return true;
        }

        SpriteRenderer sr;
        Dictionary<string, int> index;
        Sprite lastSprite;
        int current = -1;
        readonly HashSet<Collider2D> struck = new HashSet<Collider2D>();
        readonly Collider2D[] results = new Collider2D[16];

        void Awake()
        {
            sr = GetComponent<SpriteRenderer>();
            index = new Dictionary<string, int>(frameNames.Length);
            for (int i = 0; i < frameNames.Length; i++) index[frameNames[i]] = i;
        }

        void LateUpdate()
        {
            Sprite sp = sr.sprite;
            if (sp != lastSprite)
            {
                lastSprite = sp;
                current = sp != null && index.TryGetValue(sp.name, out int i) ? i : -1;
                if (body != null && current >= 0 && hurtboxes[current].width > 0)
                {
                    ToLocal(hurtboxes[current], out Vector2 c, out Vector2 s);
                    body.offset = c;
                    body.size = s;
                }
                if (current < 0 || hitboxes[current].width <= 0) struck.Clear(); // the swing is over
            }
            if (current >= 0 && hitboxes[current].width > 0) CheckHits();
        }

        void CheckHits()
        {
            ToWorld(hitboxes[current], out Vector2 center, out Vector2 size);
            var filter = new ContactFilter2D { useLayerMask = true, layerMask = targetLayers, useTriggers = true };
            int n = Physics2D.OverlapBox(center, size, transform.eulerAngles.z, filter, results);
            for (int i = 0; i < n; i++)
            {
                Collider2D c = results[i];
                if (c == null || (ignoreSelf && c.transform.IsChildOf(transform)) || !struck.Add(c)) continue;
                onHit.Invoke(c);
                Hit?.Invoke(c);
            }
        }

        // cell pixels (top-left) -> local units around the sprite pivot, mirrored when flipped
        void ToLocal(Rect r, out Vector2 center, out Vector2 size)
        {
            Sprite sp = sr.sprite;
            float ppu = sp.pixelsPerUnit;
            float h = sp.rect.height;
            float cx = (r.x + r.width / 2f - sp.pivot.x) / ppu;
            float cy = (h - r.y - r.height / 2f - sp.pivot.y) / ppu;
            if (sr.flipX) cx = -cx;
            if (sr.flipY) cy = -cy;
            center = new Vector2(cx, cy);
            size = new Vector2(r.width / ppu, r.height / ppu);
        }

        void ToWorld(Rect r, out Vector2 center, out Vector2 size)
        {
            ToLocal(r, out Vector2 c, out Vector2 s);
            center = transform.TransformPoint(c);
            Vector3 ls = transform.lossyScale;
            size = new Vector2(s.x * Mathf.Abs(ls.x), s.y * Mathf.Abs(ls.y));
        }

        void OnDrawGizmosSelected()
        {
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            if (sr == null || sr.sprite == null) return;
            int i = Array.IndexOf(frameNames, sr.sprite.name);
            if (i < 0) return;
            if (hurtboxes[i].width > 0) { ToWorld(hurtboxes[i], out Vector2 c, out Vector2 s); Gizmos.color = Color.green; Gizmos.DrawWireCube(c, s); }
            if (hitboxes[i].width > 0) { ToWorld(hitboxes[i], out Vector2 c, out Vector2 s); Gizmos.color = Color.red; Gizmos.DrawWireCube(c, s); }
        }
    }
}
