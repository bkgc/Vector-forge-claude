// VectorForge idle micro-animation for UI: a whole-pixel bob (notification icons, cursors, "press start")
// and an optional blink. Moves the RectTransform by integer UI pixels only, so it never blurs.
using UnityEngine;

namespace VectorForge
{
    [RequireComponent(typeof(RectTransform))]
    public class VectorForgeBob : MonoBehaviour
    {
        [Tooltip("Offset in UI pixels for each step of the cycle (e.g. 0,1,1,0 = float up 1px)")]
        public Vector2[] steps = { Vector2.zero, Vector2.up, Vector2.up, Vector2.zero };
        [Tooltip("Seconds per step")]
        public float stepTime = 0.18f;
        [Tooltip("Hide the graphic on these step indices (blink); empty = never")]
        public int[] hiddenSteps = new int[0];

        RectTransform rt;
        CanvasGroup group;
        Vector2 home;
        float timer;
        int index;

        void Awake()
        {
            rt = (RectTransform)transform;
            home = rt.anchoredPosition;
            if (hiddenSteps.Length > 0)
            {
                group = GetComponent<CanvasGroup>();
                if (group == null) group = gameObject.AddComponent<CanvasGroup>();
            }
        }

        void OnDisable()
        {
            if (rt) rt.anchoredPosition = home;
        }

        void Update()
        {
            if (steps.Length == 0) return;
            timer += Time.unscaledDeltaTime;
            if (timer < stepTime) return;
            timer -= stepTime;
            index = (index + 1) % steps.Length;
            Vector2 s = steps[index];
            rt.anchoredPosition = home + new Vector2(Mathf.Round(s.x), Mathf.Round(s.y));
            if (group) group.alpha = System.Array.IndexOf(hiddenSteps, index) >= 0 ? 0f : 1f;
        }
    }
}
