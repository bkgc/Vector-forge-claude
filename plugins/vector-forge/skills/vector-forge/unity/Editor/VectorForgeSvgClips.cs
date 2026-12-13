// VectorForge: AnimationClips from the per-frame SVG files (svg/<name>_<anim>_<i>.svg).
//
// The PNG sheet route (VectorForgeImporter.cs) works in every project. When you install Unity's
// Vector Graphics package (Package Manager > + > Add package by name > com.unity.vectorgraphics),
// each .svg imports as a Sprite that stays sharp at any zoom. Select the <name>_sheet.json and run
//   Tools > VectorForge > Build Clips From SVG Frames
// to get <name>_svg_Anim/<anim>.anim and <name>_svg.controller that play those SVG sprites with the
// same frame timing, loops and tags as the sheet. Tip: in the SVG importer pick "Textured Sprite"
// for gradients, or "Vector Sprite" for the lightest meshes.
#if UNITY_EDITOR
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;

namespace VectorForge.EditorTools
{
    internal static class VectorForgeSvgClips
    {
        [MenuItem("Tools/VectorForge/Build Clips From SVG Frames")]
        static void BuildFromSelection()
        {
            string path = AssetDatabase.GetAssetPath(Selection.activeObject);
            if (string.IsNullOrEmpty(path) || !(path.EndsWith("_sheet.json") || path.EndsWith("_sheet.png")))
            {
                EditorUtility.DisplayDialog("VectorForge", "Select a VectorForge <name>_sheet.json (or its _sheet.png) first.", "OK");
                return;
            }
            Build(Path.ChangeExtension(path, ".json"));
        }

        internal static void Build(string jsonPath)
        {
            VFDoc doc = VectorForgePostprocessor.Load(jsonPath);
            if (doc == null || doc.frames == null || doc.meta.frameTags == null)
            {
                EditorUtility.DisplayDialog("VectorForge", "That file is not a VectorForge sheet.", "OK");
                return;
            }
            string dir = Path.GetDirectoryName(jsonPath).Replace('\\', '/');
            string prefix = Path.GetFileNameWithoutExtension(jsonPath);
            prefix = prefix.Substring(0, prefix.Length - "_sheet".Length);
            string svgDir = dir + "/svg";
            if (!AssetDatabase.IsValidFolder(svgDir))
            {
                EditorUtility.DisplayDialog("VectorForge", $"No svg/ folder next to {prefix}_sheet.json. Copy the whole render output.", "OK");
                return;
            }
            string animDir = $"{dir}/{prefix}_svg_Anim";
            if (!AssetDatabase.IsValidFolder(animDir)) AssetDatabase.CreateFolder(dir, prefix + "_svg_Anim");
            string ctrlPath = $"{dir}/{prefix}_svg.controller";
            var ctrl = AssetDatabase.LoadAssetAtPath<AnimatorController>(ctrlPath)
                       ?? AnimatorController.CreateAnimatorControllerAtPath(ctrlPath);
            var sm = ctrl.layers[0].stateMachine;
            int made = 0, missing = 0;
            foreach (VFTag tag in doc.meta.frameTags)
            {
                var keys = new List<ObjectReferenceKeyframe>();
                float t = 0f;
                for (int i = tag.from; i <= tag.to; i++)
                {
                    VFFrame f = doc.frames[i];
                    string svg = $"{svgDir}/{f.filename}.svg";
                    Sprite sp = AssetDatabase.LoadAllAssetsAtPath(svg).OfType<Sprite>().FirstOrDefault();
                    if (sp == null) { missing++; continue; }
                    keys.Add(new ObjectReferenceKeyframe { time = t, value = sp });
                    t += Mathf.Max(1, f.duration) / 1000f;
                }
                if (keys.Count == 0) continue;
                if (keys.Count > 0) keys.Add(new ObjectReferenceKeyframe { time = t, value = keys[keys.Count - 1].value });
                string clipPath = $"{animDir}/{tag.name}.anim";
                var clip = AssetDatabase.LoadAssetAtPath<AnimationClip>(clipPath);
                if (clip == null)
                {
                    clip = new AnimationClip();
                    AssetDatabase.CreateAsset(clip, clipPath);
                }
                clip.frameRate = 60f;
                var binding = EditorCurveBinding.PPtrCurve("", typeof(SpriteRenderer), "m_Sprite");
                AnimationUtility.SetObjectReferenceCurve(clip, binding, keys.ToArray());
                var settings = AnimationUtility.GetAnimationClipSettings(clip);
                settings.loopTime = tag.loop;
                AnimationUtility.SetAnimationClipSettings(clip, settings);
                if (!sm.states.Any(s => s.state.name == tag.name)) sm.AddState(tag.name).motion = clip;
                made++;
            }
            AssetDatabase.SaveAssets();
            if (missing > 0)
                Debug.LogWarning($"VectorForge: {missing} SVG frame(s) did not import as sprites. Install com.unity.vectorgraphics " +
                                 "and set the SVG importer to a Sprite type.");
            Debug.Log($"VectorForge: {made} SVG animation clip(s) for {prefix} in {animDir}");
        }
    }
}
#endif
