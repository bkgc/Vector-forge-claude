// VectorForge parallax layer: the importer adds it to every <name>_BG.prefab made from a background spec.
//   parallax 1   = farthest (sky): stays with the camera, never seems to move
//   parallax 0.5 = mid layer: scrolls at half the camera speed
//   parallax 0   = gameplay plane: moves with the world
//   parallax < 0 = foreground: scrolls faster than the world
// Vector layers move smoothly (set snapToPixels only if you mix them with a pixel-perfect camera), and repeatX keeps a seamless layer centred on the camera forever (the SpriteRenderer
// is Tiled 3 tiles wide). autoScrollPxPerSec drifts clouds by code: no frame-by-frame animation needed.
using UnityEngine;

namespace VectorForge
{
    [ExecuteAlways]
    public class VectorForgeParallax : MonoBehaviour
    {
        [Range(-1f, 1f)] public float parallax = 0.5f;
        [Tooltip("Vertical parallax; usually less than horizontal (or 1 to keep the horizon still)")]
        [Range(-1f, 1f)] public float parallaxY = 1f;
        public float autoScrollPxPerSec = 0f;
        public float pixelsPerUnit = 16f;
        public bool repeatX = true;
        [Tooltip("Snap to 1 / pixelsPerUnit steps (only useful with a pixel-perfect camera)")]
        public bool snapToPixels = false;
        public Camera targetCamera;

        Vector3 startPos, startCam;
        float scrolled;
        bool started;

        void OnEnable() => started = false;

        void Begin(Camera cam)
        {
            startPos = transform.position;
            startCam = cam.transform.position;
            scrolled = 0f;
            started = true;
        }

        void LateUpdate()
        {
            Camera cam = targetCamera != null ? targetCamera : Camera.main;
            if (cam == null) return;
            if (!started) Begin(cam);
            if (!Application.isPlaying) return; // keep the authored position in the editor

            scrolled += autoScrollPxPerSec / pixelsPerUnit * Time.deltaTime;
            Vector3 camPos = cam.transform.position;
            Vector3 d = camPos - startCam;
            var pos = new Vector3(startPos.x + d.x * parallax + scrolled, startPos.y + d.y * parallaxY, startPos.z);

            var sr = GetComponent<SpriteRenderer>();
            if (repeatX && sr != null && sr.sprite != null)
            {
                float w = sr.sprite.rect.width / sr.sprite.pixelsPerUnit; // one tile; the renderer is 3 wide
                pos.x = camPos.x + Mathf.Repeat(pos.x - camPos.x + w * 0.5f, w) - w * 0.5f;
            }
            Vector3 off = pos - camPos;
            if (snapToPixels)
            {
                off.x = Mathf.Round(off.x * pixelsPerUnit) / pixelsPerUnit;
                off.y = Mathf.Round(off.y * pixelsPerUnit) / pixelsPerUnit;
            }
            transform.position = new Vector3(camPos.x + off.x, camPos.y + off.y, startPos.z);
        }
    }
}
