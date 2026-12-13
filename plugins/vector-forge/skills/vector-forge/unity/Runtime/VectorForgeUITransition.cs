// VectorForge menu transition: snappy open/close for panels and dialogs.
//
// Put it on the panel's RectTransform and call Show() / Hide() (or Toggle()).
// The motion runs for `frames` steps at `fps` (default 9 frames at 60 fps = 150 ms) with a fast start and a
// soft landing, an optional overshoot, and a quick fade (vector art can blend; turn `fade` off for hard cuts).
//   Unfold     : grows vertically from the centre (a line that opens into the window)
//   UnfoldBoth : grows from the centre in both directions
//   SlideLeft/Right/Top/Bottom : slides in from that screen edge
//   Blinds     : opens in horizontal bands (shutter); uses a RectMask2D on the panel
using System.Collections;
using UnityEngine;
using UnityEngine.UI;

namespace VectorForge
{
    [RequireComponent(typeof(RectTransform))]
    public class VectorForgeUITransition : MonoBehaviour
    {
        public enum Mode { Unfold, UnfoldBoth, SlideLeft, SlideRight, SlideTop, SlideBottom, Blinds }

        public Mode mode = Mode.Unfold;
        [Range(2, 30)] public int frames = 9;
        public float fps = 60f;
        [Tooltip("Pixels of overshoot on the last-but-one step (0 = none)")]
        public int overshootPx = 2;
        public bool startHidden = true;
        public bool fade = true;

        RectTransform rt;
        CanvasGroup group;
        Vector2 homePos;
        Coroutine running;

        void Awake()
        {
            rt = (RectTransform)transform;
            homePos = rt.anchoredPosition;
            group = GetComponent<CanvasGroup>();
            if (group == null) group = gameObject.AddComponent<CanvasGroup>(); // not ??: Unity's fake null
            if (startHidden) SetT(0f);
        }

        public void Show() => Play(true);
        public void Hide() => Play(false);
        public void Toggle() => Play(group.alpha < 0.5f);

        void Play(bool show)
        {
            if (!isActiveAndEnabled) gameObject.SetActive(true);
            if (running != null) StopCoroutine(running);
            running = StartCoroutine(Run(show));
        }

        IEnumerator Run(bool show)
        {
            group.interactable = group.blocksRaycasts = false;
            var step = new WaitForSecondsRealtime(1f / fps);
            for (int i = 1; i <= frames; i++)
            {
                float t = (float)i / frames;
                float eased = show ? 1f - (1f - t) * (1f - t) : 1f - t * t; // fast start, soft landing
                SetT(eased, show && i == frames - 1 ? overshootPx : 0);
                yield return step;
            }
            SetT(show ? 1f : 0f);
            group.interactable = group.blocksRaycasts = show;
            running = null;
        }

        // t: 0 hidden .. 1 shown; extra: overshoot in pixels
        void SetT(float t, int extra = 0)
        {
            Vector2 size = rt.rect.size;
            group.alpha = fade ? Mathf.Clamp01(t * 1.6f) : (t <= 0f ? 0f : 1f);
            rt.localScale = Vector3.one;
            rt.anchoredPosition = homePos;
            var mask = GetComponent<RectMask2D>();
            if (mask) mask.padding = Vector4.zero;
            switch (mode)
            {
                case Mode.Unfold:
                    rt.localScale = new Vector3(1f, PixelScale(t, size.y, extra), 1f);
                    break;
                case Mode.UnfoldBoth:
                    rt.localScale = new Vector3(PixelScale(t, size.x, extra), PixelScale(t, size.y, extra), 1f);
                    break;
                case Mode.SlideLeft:
                    rt.anchoredPosition = homePos + new Vector2(-Offset(t, size.x, extra), 0f);
                    break;
                case Mode.SlideRight:
                    rt.anchoredPosition = homePos + new Vector2(Offset(t, size.x, extra), 0f);
                    break;
                case Mode.SlideTop:
                    rt.anchoredPosition = homePos + new Vector2(0f, Offset(t, size.y, extra));
                    break;
                case Mode.SlideBottom:
                    rt.anchoredPosition = homePos + new Vector2(0f, -Offset(t, size.y, extra));
                    break;
                case Mode.Blinds:
                    if (!mask) mask = gameObject.AddComponent<RectMask2D>();
                    float hidden = Mathf.Round(size.y * (1f - t) * 0.5f);
                    mask.padding = new Vector4(0f, hidden, 0f, hidden);
                    break;
            }
        }

        // scale that keeps the panel an integer number of pixels tall/wide
        static float PixelScale(float t, float sizePx, int extra)
        {
            if (sizePx <= 0f) return t;
            float px = Mathf.Round(sizePx * t) + extra;
            return Mathf.Max(0f, px / sizePx);
        }

        static float Offset(float t, float sizePx, int extra) => Mathf.Round(sizePx * (1f - t)) - extra;
    }
}
