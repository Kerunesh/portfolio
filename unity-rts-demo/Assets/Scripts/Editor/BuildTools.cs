using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace RtsDemo.EditorTools
{
    /// <summary>
    /// One-click project setup and builds (also used from the command line):
    ///   Unity -batchmode -quit -projectPath . -executeMethod RtsDemo.EditorTools.BuildTools.BuildWebGL
    /// </summary>
    public static class BuildTools
    {
        const string ScenePath = "Assets/Scenes/Demo.unity";
        const string MaterialsDir = "Assets/Resources/Materials";

        [MenuItem("RTS Demo/Setup Project")]
        public static void Setup()
        {
            EnsureLayer("Units", 8);
            CreateMaterials();
            CreateScene();

            PlayerSettings.companyName = "Denys Mihulia";
            PlayerSettings.productName = "RTS Controls Demo";
            PlayerSettings.runInBackground = true;
            PlayerSettings.colorSpace = ColorSpace.Linear;
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1600;
            PlayerSettings.defaultScreenHeight = 900;
            PlayerSettings.resizableWindow = true;
            PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled; // GitHub Pages friendly
            PlayerSettings.WebGL.dataCaching = true;
            PlayerSettings.WebGL.template = "PROJECT:Responsive";
            PlayerSettings.SetManagedStrippingLevel(UnityEditor.Build.NamedBuildTarget.WebGL, ManagedStrippingLevel.Medium);
            AssetDatabase.SaveAssets();
            Debug.Log("[RtsDemo] Setup done");
        }

        [MenuItem("RTS Demo/Build WebGL")]
        public static void BuildWebGL() => Build(BuildTarget.WebGL, "Builds/WebGL");

        [MenuItem("RTS Demo/Build Windows")]
        public static void BuildWindows() => Build(BuildTarget.StandaloneWindows64, "Builds/Windows/RtsDemo.exe");

        static void Build(BuildTarget target, string path)
        {
            Setup();
            var options = new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = path,
                target = target,
                options = BuildOptions.None,
            };
            var report = BuildPipeline.BuildPlayer(options);
            Debug.Log($"[RtsDemo] Build {target}: {report.summary.result}, {report.summary.totalSize / 1024 / 1024} MB");
            if (Application.isBatchMode && report.summary.result != UnityEditor.Build.Reporting.BuildResult.Succeeded)
                EditorApplication.Exit(1);
        }

        static void EnsureLayer(string name, int index)
        {
            var tagManager = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TagManager.asset")[0]);
            SerializedProperty layers = tagManager.FindProperty("layers");
            SerializedProperty slot = layers.GetArrayElementAtIndex(index);
            if (slot.stringValue != name)
            {
                slot.stringValue = name;
                tagManager.ApplyModifiedProperties();
            }
        }

        static void CreateMaterials()
        {
            Directory.CreateDirectory(MaterialsDir);
            Lit("Ground", new Color(0.74f, 0.63f, 0.45f), 0.05f);
            Lit("Hill", new Color(0.66f, 0.54f, 0.37f), 0.05f);
            Lit("Rock", new Color(0.42f, 0.39f, 0.37f), 0.15f);
            Lit("PlayerBody", new Color(0.22f, 0.45f, 0.85f), 0.45f);
            Lit("PlayerTurret", new Color(0.14f, 0.28f, 0.55f), 0.45f);
            Lit("EnemyBody", new Color(0.82f, 0.25f, 0.2f), 0.45f);
            Lit("EnemyTurret", new Color(0.5f, 0.13f, 0.1f), 0.45f);
            Unlit("ShellPlayer", new Color(0.7f, 0.9f, 1f));
            Unlit("ShellEnemy", new Color(1f, 0.75f, 0.4f));
            Unlit("Selection", new Color(0.35f, 1f, 0.45f));
            Unlit("MarkerMove", new Color(0.4f, 1f, 0.5f));
            Unlit("MarkerAttack", new Color(1f, 0.3f, 0.25f));
            Unlit("Fx", new Color(1f, 0.7f, 0.3f));
            AssetDatabase.SaveAssets();
        }

        static void Lit(string name, Color color, float smoothness)
        {
            Material m = GetOrCreate(name, Shader.Find("Standard"));
            m.color = color;
            m.SetFloat("_Glossiness", smoothness);
            EditorUtility.SetDirty(m);
        }

        static void Unlit(string name, Color color)
        {
            Material m = GetOrCreate(name, Shader.Find("Unlit/Color"));
            m.color = color;
            EditorUtility.SetDirty(m);
        }

        static Material GetOrCreate(string name, Shader shader)
        {
            string path = $"{MaterialsDir}/{name}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null)
            {
                m = new Material(shader);
                AssetDatabase.CreateAsset(m, path);
            }
            else m.shader = shader;
            return m;
        }

        static void CreateScene()
        {
            Directory.CreateDirectory("Assets/Scenes");
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            new GameObject("Game").AddComponent<GameBootstrap>();
            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        }
    }
}
