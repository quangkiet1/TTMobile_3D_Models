using System;
using System.Text;
using System.Threading.Tasks;
using GLTFast;
using UnityEngine;
using UnityEngine.Rendering;

namespace Object3D.Viewer
{
    public sealed class RuntimeViewer : MonoBehaviour
    {
        [Serializable] sealed class Resource { public string uri; }
        [Serializable] sealed class Resources { public Resource[] buffers; public Resource[] images; }

        static void RequireEmbeddedResources(byte[] data)
        {
            if (data.Length < 20 || BitConverter.ToUInt32(data,16) != 0x4E4F534A)
                throw new Exception("Missing GLB JSON chunk");
            var length = BitConverter.ToUInt32(data,12);
            if (length > data.Length - 20) throw new Exception("Truncated GLB JSON");
            var resources = JsonUtility.FromJson<Resources>(Encoding.UTF8.GetString(data,20,(int)length));
            foreach (var list in new[] { resources.buffers, resources.images })
                if (list != null) foreach (var resource in list)
                    if (resource != null && !string.IsNullOrEmpty(resource.uri))
                        throw new Exception("Only self-contained GLB resources are allowed");
        }
        Camera view;
        GltfImport imported;
        GameObject model;
        Vector3 center;
        float radius = 1, distance = 4, yaw = 0, pitch = 15;
        float fittedDistance;
        bool busy;
        bool ready;
        string message = "Dang tai GLB...";
        string title = "Mo hinh 3D";
        string scanId = "";
        bool testData;
        int generation;
        Rect toolbar;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Bootstrap()
        {
            if (FindFirstObjectByType<RuntimeViewer>() != null) return;
            new GameObject("RuntimeViewer").AddComponent<RuntimeViewer>();
        }

        async void Start()
        {
            Application.targetFrameRate = 30;
            view = new GameObject("ViewerCamera").AddComponent<Camera>();
            view.clearFlags = CameraClearFlags.SolidColor;
            view.backgroundColor = new Color(0.09f, 0.12f, 0.15f);
            view.fieldOfView = 45;
            UpdateViewport();
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = Color.white * 0.8f;
            var light = new GameObject("KeyLight").AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 1.1f;
            light.transform.rotation = Quaternion.Euler(40, -35, 0);
            try
            {
#if UNITY_ANDROID && !UNITY_EDITOR
                using (var unity = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
                using (var activity = unity.GetStatic<AndroidJavaObject>("currentActivity"))
                {
                    await LoadRequest(activity.Call<string>("getViewerRequest"), activity.Call<string>("getViewerRoot"));
                }
#else
                // Explicit editor-only input. Nothing is bundled as a scan result.
                var request = Environment.GetEnvironmentVariable("OBJECT3D_VIEWER_REQUEST");
                var root = Environment.GetEnvironmentVariable("OBJECT3D_VIEWER_ROOT");
                if (string.IsNullOrEmpty(request)) throw new Exception("Set OBJECT3D_VIEWER_REQUEST and OBJECT3D_VIEWER_ROOT to test a real GLB");
                await LoadRequest(request, root);
#endif
            }
            catch (Exception error) { Fail(error); }
        }

        public async Task LoadRequest(string json, string allowedRoot)
        {
            if (busy) throw new InvalidOperationException("A model is already loading");
            var token = ++generation;
            busy = true;
            ready = false;
            ClearModel();
            GltfImport candidate = null;
            GameObject holder = null;
            try
            {
                var request = JsonUtility.FromJson<ViewerRequest>(json);
                if (request == null) throw new Exception("Missing GLB request");
                var data = await Task.Run(() => request.ReadVerified(allowedRoot));
                if (this == null || token != generation) return;
                RequireEmbeddedResources(data);
                scanId = request.scanId;
                title = string.IsNullOrWhiteSpace(request.title) ? "Mo hinh 3D" : request.title;
                testData = request.isTestData;
                candidate = new GltfImport();
                if (!await candidate.Load(data, new Uri(request.path))) throw new Exception("glTFast could not load GLB");
                if (this == null || token != generation) return;
                holder = new GameObject("LoadedScan_" + scanId);
                if (!await candidate.InstantiateMainSceneAsync(holder.transform)) throw new Exception("GLB has no usable scene");
                if (this == null || token != generation) return;
                if (request.flipUpright) holder.transform.rotation = Quaternion.Euler(180, 0, 0);
                var renderers = holder.GetComponentsInChildren<Renderer>();
                if (renderers.Length == 0) throw new Exception("GLB contains no visible mesh");
                var bounds = renderers[0].bounds;
                foreach (var renderer in renderers) bounds.Encapsulate(renderer.bounds);
                center = bounds.center;
                radius = bounds.extents.magnitude;
                if (!float.IsFinite(radius) || radius < 0.00001f) throw new Exception("Invalid model bounds");
                model = holder; holder = null;
                imported = candidate; candidate = null;
                ResetView();
                ready = true;
                message = "Keo de xoay - chum/tach hai ngon de zoom";
                Debug.Log("OBJECT3D_VIEWER_READY " + scanId + " renderers=" + renderers.Length);
                Report("ready", scanId);
            }
            catch (Exception error) { if (this != null && token == generation) Fail(error); }
            finally
            {
                if (holder != null) Destroy(holder);
                candidate?.Dispose();
                busy = false;
            }
        }

        void Fail(Exception error)
        {
            ready = false;
            message = "Khong mo duoc GLB. Quay lai de kiem tra/thu lai.";
            Debug.LogError("OBJECT3D_VIEWER_ERROR " + error.Message);
            Report("error", error.Message);
        }

        static void Report(string status, string detail)
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            using (var unity = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
            using (var activity = unity.GetStatic<AndroidJavaObject>("currentActivity"))
                activity.Call("reportViewerState", status, detail);
#endif
        }

        void ResetView()
        {
            yaw = 0; pitch = 15;
            UpdateViewport();
            fittedDistance = FramingDistance();
            distance = fittedDistance;
            MoveCamera();
        }

        float FramingDistance()
        {
            var halfFov = Mathf.Min(view.fieldOfView, 2 * Mathf.Atan(Mathf.Tan(view.fieldOfView * Mathf.Deg2Rad / 2) * view.aspect) * Mathf.Rad2Deg) / 2;
            return radius / Mathf.Sin(halfFov * Mathf.Deg2Rad) * 1.15f;
        }

        float UiScale() => Mathf.Max(1, Mathf.Min(Screen.width, Screen.height) / 500f);

        bool UpdateViewport()
        {
            var safe = Screen.safeArea;
            var controls = 130 * UiScale();
            toolbar = new Rect(0, 0, Screen.width, Screen.height - safe.yMax + controls);
            var content = new Rect(safe.x, safe.y, safe.width, Mathf.Max(1, safe.height - controls));
            if (view.pixelRect == content) return false;
            view.pixelRect = content;
            return true;
        }

        void Update()
        {
            if (view != null && UpdateViewport() && ready)
            {
                var zoom = fittedDistance > 0 ? distance / fittedDistance : 1;
                fittedDistance = FramingDistance();
                distance = fittedDistance * zoom;
            }
            if (Input.GetKeyDown(KeyCode.Escape)) Close();
            if (!ready) return;
            if (Input.touchCount == 2)
            {
                var a = Input.GetTouch(0); var b = Input.GetTouch(1);
                var before = ((a.position - a.deltaPosition) - (b.position - b.deltaPosition)).magnitude;
                var after = (a.position - b.position).magnitude;
                if (before > 1 && after > 1) distance *= before / after;
            }
            else if (Input.touchCount == 1)
            {
                var touch = Input.GetTouch(0);
                if (touch.phase == TouchPhase.Moved && touch.position.y < Screen.height - toolbar.height)
                {
                    yaw += touch.deltaPosition.x * 0.25f;
                    pitch -= touch.deltaPosition.y * 0.25f;
                }
            }
#if UNITY_EDITOR || UNITY_STANDALONE
            if (Input.GetMouseButton(0) && Input.mousePosition.y < Screen.height - toolbar.height)
            { yaw += Input.GetAxis("Mouse X") * 3; pitch -= Input.GetAxis("Mouse Y") * 3; }
            distance *= Mathf.Exp(-Input.mouseScrollDelta.y * 0.1f);
#endif
            distance = Mathf.Clamp(distance, radius * 1.05f, radius * 20);
            pitch = Mathf.Clamp(pitch, -85, 85);
            MoveCamera();
        }

        void MoveCamera()
        {
            view.transform.position = center + Quaternion.Euler(pitch, yaw, 0) * new Vector3(0, 0, -distance);
            view.transform.LookAt(center);
            view.nearClipPlane = Mathf.Max(radius * 0.001f, 0.0001f);
            view.farClipPlane = Mathf.Max(distance + radius * 3, view.nearClipPlane + 1);
        }

        void OnGUI()
        {
            var scale = UiScale();
            GUI.skin.label.fontSize = Mathf.RoundToInt(16 * scale);
            GUI.skin.button.fontSize = Mathf.RoundToInt(16 * scale);
            var top = Screen.height - Screen.safeArea.yMax;
            toolbar = new Rect(0, 0, Screen.width, top + 130 * scale);
            GUI.Box(toolbar, "");
            GUILayout.BeginArea(new Rect(12 * scale, top, Screen.width - 24 * scale, 130 * scale));
            GUILayout.Label(title + (testData ? " [DU LIEU THU - SCEAUX]" : ""));
            GUILayout.Label(message);
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("Quay lai", GUILayout.Height(40 * scale))) Close();
            GUI.enabled = ready;
            if (GUILayout.Button("Dat lai goc nhin", GUILayout.Height(40 * scale))) ResetView();
            GUI.enabled = true;
            GUILayout.EndHorizontal();
            GUILayout.EndArea();
        }

        void Close()
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            using (var unity = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
            using (var activity = unity.GetStatic<AndroidJavaObject>("currentActivity")) activity.Call("closeViewer");
#else
            Application.Quit();
#endif
        }
        void ClearModel()
        { if (model != null) Destroy(model); model = null; imported?.Dispose(); imported = null; }
        void OnDestroy() { generation++; ClearModel(); }
    }
}
