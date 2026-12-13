// VectorForge Rule Tiles for Unity (2021.3 LTS or newer). Lives next to VectorForgeImporter.cs in an Editor folder.
//
// VectorForge atlases (<name>_atlas.json) and blob tilesets (<name>_tileset.json) carry "rule_tiles" in their
// meta: one definition per floor, wall and border. After the sprites are imported this builds one Rule Tile
// asset per definition in <folder>/<prefix>_RuleTiles/<rule name>.asset, ready to paint with the Tile Palette:
//   floor  -> one rule, random among the floor's variants
//   wall   -> top row where nothing is above, baseboard row where nothing is below, rows in between counted
//             from the top, the plain face for anything taller
//   blob   -> the 47-tile room border / ceiling (or any blob tileset): one rule per neighbour mask
//
// Rule Tiles come from the "2D Tilemap Extras" package (com.unity.2d.tilemap.extras, included in the 2D
// templates). The type is looked up at run time, so this file compiles without the package; when it is
// missing the sprites still import and a warning says what to install. Existing assets are updated in
// place (same GUID), so palettes and scenes keep their references after a re-render.

#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace VectorForge.EditorTools
{
    internal static class VectorForgeRuleTiles
    {
        static bool warned;

        static Type RuleTileType()
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                Type t = asm.GetType("UnityEngine.RuleTile", false);
                if (t != null && typeof(ScriptableObject).IsAssignableFrom(t)) return t;
            }
            return null;
        }

        internal static void Build(string texturePath)
        {
            VFInfo info = VectorForgePostprocessor.Identify(texturePath);
            if (info == null || info.doc.meta.rule_tiles == null || info.doc.meta.rule_tiles.Length == 0) return;
            Type ruleTileType = RuleTileType();
            if (ruleTileType == null)
            {
                if (!warned)
                    Debug.LogWarning("VectorForge: install \"2D Tilemap Extras\" (com.unity.2d.tilemap.extras) from the " +
                                     "Package Manager to get Rule Tiles for VectorForge floors, walls and borders. " +
                                     "The sprites are imported already; reimport the atlas after installing.");
                warned = true;
                return;
            }

            Dictionary<string, Sprite> sprites = AssetDatabase.LoadAllAssetRepresentationsAtPath(texturePath)
                .OfType<Sprite>().GroupBy(s => s.name).ToDictionary(g => g.Key, g => g.First());
            if (sprites.Count == 0) return;

            string dir = (Path.GetDirectoryName(texturePath) ?? "Assets").Replace('\\', '/');
            string folderName = info.prefix + "_RuleTiles";
            string outDir = $"{dir}/{folderName}";
            if (!AssetDatabase.IsValidFolder(outDir)) AssetDatabase.CreateFolder(dir, folderName);

            int made = 0;
            foreach (VFRuleTile def in info.doc.meta.rule_tiles)
            {
                if (def == null || string.IsNullOrEmpty(def.name)) continue;
                string path = $"{outDir}/{def.name}.asset";
                ScriptableObject tile = AssetDatabase.LoadAssetAtPath(path, ruleTileType) as ScriptableObject;
                bool isNew = tile == null;
                if (isNew) tile = ScriptableObject.CreateInstance(ruleTileType);
                if (!Fill(tile, def, sprites, path)) continue;
                if (isNew) AssetDatabase.CreateAsset(tile, path);
                else EditorUtility.SetDirty(tile);
                made++;
            }
            if (made > 0) AssetDatabase.SaveAssets();
        }

        static bool Fill(ScriptableObject tile, VFRuleTile def, Dictionary<string, Sprite> sprites, string path)
        {
            var so = new SerializedObject(tile);
            SerializedProperty defaultSprite = so.FindProperty("m_DefaultSprite");
            SerializedProperty rules = so.FindProperty("m_TilingRules");
            if (defaultSprite == null || rules == null)
            {
                Debug.LogWarning($"VectorForge: this version of 2D Tilemap Extras has an unexpected RuleTile layout; skipped {path}.");
                return false;
            }
            if (!string.IsNullOrEmpty(def.@default) && sprites.TryGetValue(def.@default, out Sprite ds))
                defaultSprite.objectReferenceValue = ds;
            SerializedProperty collider = so.FindProperty("m_DefaultColliderType");
            if (collider != null) collider.enumValueIndex = def.kind == "floor" ? 0 : 1; // None for floors, Sprite otherwise

            var defs = def.rules ?? new VFRule[0];
            rules.arraySize = defs.Length;
            for (int i = 0; i < defs.Length; i++)
            {
                VFRule r = defs[i];
                SerializedProperty rule = rules.GetArrayElementAtIndex(i);
                SetInt(rule, "m_Id", i);

                var list = (r.sprites ?? new string[0]).Where(n => sprites.ContainsKey(n)).Select(n => sprites[n]).ToList();
                if (list.Count == 0 && !string.IsNullOrEmpty(def.@default) && sprites.ContainsKey(def.@default))
                    list.Add(sprites[def.@default]);
                SerializedProperty sp = rule.FindPropertyRelative("m_Sprites");
                if (sp != null)
                {
                    sp.arraySize = list.Count;
                    for (int k = 0; k < list.Count; k++) sp.GetArrayElementAtIndex(k).objectReferenceValue = list[k];
                }
                // TilingRuleOutput.OutputSprite: Single = 0, Random = 1, Animation = 2
                SetInt(rule, "m_Output", r.output == "random" && list.Count > 1 ? 1 : 0);
                SerializedProperty perlin = rule.FindPropertyRelative("m_PerlinScale");
                if (perlin != null) perlin.floatValue = 0.5f;
                SerializedProperty col = rule.FindPropertyRelative("m_ColliderType");
                if (col != null) col.enumValueIndex = def.kind == "floor" ? 0 : 1;
                SetInt(rule, "m_RuleTransform", 0); // Fixed: VectorForge draws every orientation itself

                int[] nb = r.neighbors ?? new int[0];
                int n = nb.Length / 3;
                SerializedProperty types = rule.FindPropertyRelative("m_Neighbors");
                SerializedProperty positions = rule.FindPropertyRelative("m_NeighborPositions");
                if (types == null || positions == null)
                {
                    Debug.LogWarning($"VectorForge: RuleTile neighbours not found; {path} keeps sprites without rules.");
                    continue;
                }
                types.arraySize = n;
                positions.arraySize = n;
                for (int k = 0; k < n; k++)
                {
                    // neighbours use Unity's tilemap axes (y up); 1 = This, 2 = NotThis
                    positions.GetArrayElementAtIndex(k).vector3IntValue = new Vector3Int(nb[k * 3], nb[k * 3 + 1], 0);
                    types.GetArrayElementAtIndex(k).intValue = nb[k * 3 + 2];
                }
            }
            so.ApplyModifiedPropertiesWithoutUndo();
            return true;
        }

        static void SetInt(SerializedProperty parent, string name, int value)
        {
            SerializedProperty p = parent.FindPropertyRelative(name);
            if (p == null) return;
            if (p.propertyType == SerializedPropertyType.Enum) p.enumValueIndex = value;
            else p.intValue = value;
        }
    }
}
#endif
