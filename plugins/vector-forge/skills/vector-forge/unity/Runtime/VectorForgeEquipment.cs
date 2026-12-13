// VectorForge equipment / shadow layer: a child SpriteRenderer that shows the matching frame of a layer
// sheet (<name>_<layer>_sheet.png from a spec with "layers") for whatever frame the body is showing.
// The body keeps its single Animator; swapping a sword or helmet is just swapping this sprites array.
// Created by Tools > VectorForge > Characters > Add Layer Sheet To Selected Character...
using System.Collections.Generic;
using UnityEngine;

namespace VectorForge
{
    [ExecuteAlways]
    [RequireComponent(typeof(SpriteRenderer))]
    public class VectorForgeEquipment : MonoBehaviour
    {
        public SpriteRenderer body;
        [Tooltip("Sprite name prefix of the body sheet, e.g. 'hero'")]
        public string bodyPrefix = "";
        [Tooltip("Sprite name prefix of this layer sheet, e.g. 'hero_sword'")]
        public string layerPrefix = "";
        public Sprite[] sprites;
        [Tooltip("Sorting order relative to the body: +1 for gear in front, -1 for a ground shadow")]
        public int orderOffset = 1;

        SpriteRenderer sr;
        Dictionary<string, Sprite> map;
        Sprite last;

        public void SetSprites(Sprite[] newSprites)
        {
            sprites = newSprites;
            map = null;
            last = null;
        }

        void Build()
        {
            map = new Dictionary<string, Sprite>();
            if (sprites == null) return;
            foreach (Sprite s in sprites)
                if (s != null && s.name.StartsWith(layerPrefix))
                    map[bodyPrefix + s.name.Substring(layerPrefix.Length)] = s; // hero_sword_run_3 -> hero_run_3
        }

        void LateUpdate()
        {
            if (body == null) return;
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            if (map == null) Build();
            if (body.sprite != last)
            {
                last = body.sprite;
                sr.sprite = last != null && map.TryGetValue(last.name, out Sprite s) ? s : null;
            }
            sr.flipX = body.flipX;
            sr.flipY = body.flipY;
            sr.color = body.color;
            sr.sortingLayerID = body.sortingLayerID;
            sr.sortingOrder = body.sortingOrder + orderOffset;
        }
    }
}
