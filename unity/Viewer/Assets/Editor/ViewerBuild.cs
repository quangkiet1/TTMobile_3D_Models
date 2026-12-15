using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace Object3D.Viewer.Editor
{
    public static class ViewerBuild
    {
        [MenuItem("Object3D/Prepare viewer scene")]
        public static void Prepare()
        {
            const string activityPath = "Assets/Plugins/Android/ScanUnityActivity.java";
            AssetDatabase.ImportAsset(activityPath, ImportAssetOptions.ForceSynchronousImport);
            var importer = AssetImporter.GetAtPath(activityPath) as PluginImporter;
            if (importer == null) throw new BuildFailedException("Java Activity plugin importer missing");
            importer.SetCompatibleWithAnyPlatform(false);
            importer.SetCompatibleWithEditor(false);
            importer.SetCompatibleWithPlatform(BuildTarget.Android, true);
            importer.SaveAndReimport();
            Directory.CreateDirectory("Assets/Scenes");
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            EditorSceneManager.SaveScene(scene, "Assets/Scenes/Viewer.unity");
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene("Assets/Scenes/Viewer.unity", true) };
            PlayerSettings.companyName = "Object3D";
            PlayerSettings.productName = "Object3D Viewer";
            PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android, "com.example.object_3d_scanner");
            PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel26;
            PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevel36;
            PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
            PlayerSettings.Android.applicationEntry = AndroidApplicationEntry.Activity;
            PlayerSettings.SetScriptingBackend(NamedBuildTarget.Android, ScriptingImplementation.IL2CPP);
            PlayerSettings.SetManagedStrippingLevel(NamedBuildTarget.Android, ManagedStrippingLevel.Low);
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
            PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.OpenGLES3 });
            PlayerSettings.colorSpace = ColorSpace.Linear;
            PlayerSettings.defaultInterfaceOrientation = UIOrientation.AutoRotation;
            var shaders = AssetDatabase.FindAssets("t:Shader", new[] { "Packages/com.unity.cloud.gltfast" })
                .Select(AssetDatabase.GUIDToAssetPath).Where(path => path.Contains("/Built-In/"))
                .Select(AssetDatabase.LoadAssetAtPath<Shader>).Where(shader => shader != null).ToArray();
            if (shaders.Length == 0) throw new BuildFailedException("No glTFast built-in shaders resolved");
            var graphics = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/GraphicsSettings.asset")[0]);
            var list = graphics.FindProperty("m_AlwaysIncludedShaders");
            foreach (var shader in shaders)
            {
                bool found = false;
                for (int i = 0; i < list.arraySize; i++) if (list.GetArrayElementAtIndex(i).objectReferenceValue == shader) found = true;
                if (!found) { var index = list.arraySize++; list.GetArrayElementAtIndex(index).objectReferenceValue = shader; }
            }
            graphics.ApplyModifiedPropertiesWithoutUndo();
            AssetDatabase.SaveAssets();
        }

        [MenuItem("Object3D/Export Android library")]
        public static void ExportAndroid()
        {
            Prepare();
            var destination = Environment.GetEnvironmentVariable("OBJECT3D_UNITY_EXPORT");
            if (string.IsNullOrWhiteSpace(destination)) throw new BuildFailedException("Set OBJECT3D_UNITY_EXPORT to a NEW output directory");
            destination = Path.GetFullPath(destination);
            if (Directory.Exists(destination)) throw new BuildFailedException("Export directory exists; choose a new directory");
            EditorUserBuildSettings.exportAsGoogleAndroidProject = true;
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                scenes = new[] { "Assets/Scenes/Viewer.unity" }, target = BuildTarget.Android,
                locationPathName = destination, options = BuildOptions.Development
            });
            if (report.summary.result != BuildResult.Succeeded) throw new BuildFailedException("Unity export failed: " + report.summary.result);
            Debug.Log("OBJECT3D_UNITY_EXPORT_OK " + destination);
        }
    }
}
