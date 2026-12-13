// VectorForge health / mana / progress bar with a damage trail.
//
// Setup (UI): a 9-slice frame Image (Image Type: Sliced) with two child Images on top of each other,
// both Image Type: Filled, Fill Method: Horizontal, Fill Origin: Left:
//   trail  (white or yellow sprite, drawn first / behind)
//   fill   (the bar colour, drawn on top)
// Call SetValue(current, max). Damage: the fill drops at once and the trail follows after `trailDelay`.
// Healing: the trail jumps up at once and the fill catches up, so gains are visible too.
// Fill amounts are snapped to whole pixels of the bar so the edge never sits on half a pixel.
using UnityEngine;
using UnityEngine.UI;

namespace VectorForge
{
    public class VectorForgeBar : MonoBehaviour
    {
        public Image fill;
        public Image trail;
        [Tooltip("Seconds the trail waits before following the fill")]
        public float trailDelay = 0.35f;
        [Tooltip("Trail speed in bar-widths per second")]
        public float trailSpeed = 1.5f;
        [Tooltip("Speed of the fill when healing, in bar-widths per second")]
        public float healSpeed = 2f;
        [Range(0, 1)] public float startValue = 1f;

        float target, fillValue, trailValue, wait;

        void Awake()
        {
            target = fillValue = trailValue = startValue;
            Apply();
        }

        public void SetValue(float current, float max) => SetNormalized(max > 0 ? current / max : 0f);

        public void SetNormalized(float value)
        {
            value = Mathf.Clamp01(value);
            if (value < target)
            {
                fillValue = value;      // damage: show it immediately
                wait = trailDelay;      // the trail shows how much was lost
            }
            else if (value > target)
            {
                trailValue = value;     // heal: the trail marks the gain, the fill grows into it
            }
            target = value;
            Apply();
        }

        void Update()
        {
            float dt = Time.unscaledDeltaTime;
            if (fillValue < target)
                fillValue = Mathf.MoveTowards(fillValue, target, healSpeed * dt);
            if (trailValue > target)
            {
                if (wait > 0f) wait -= dt;
                else trailValue = Mathf.MoveTowards(trailValue, target, trailSpeed * dt);
            }
            Apply();
        }

        void Apply()
        {
            if (fill) fill.fillAmount = Snap(fill, fillValue);
            if (trail) trail.fillAmount = Snap(trail, Mathf.Max(trailValue, fillValue));
        }

        // round to whole UI pixels of the image's width
        static float Snap(Image img, float v)
        {
            float px = Mathf.Max(1f, Mathf.Round(img.rectTransform.rect.width));
            return Mathf.Round(v * px) / px;
        }
    }
}
