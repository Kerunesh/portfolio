using UnityEngine;

namespace RtsDemo
{
    /// <summary>
    /// Classic RTS camera on a rig: WASD / arrows / screen-edge pan, Q/E rotation,
    /// mouse wheel zoom (orthographic), middle-mouse drag, map bounds and smooth focus.
    /// </summary>
    public class RtsCamera : MonoBehaviour
    {
        [Header("Movement")]
        public float panSpeed = 28f;
        public float panBorderThickness = 12f;
        public bool enableEdgeScrolling = true;
        public float mapHalfSize = 55f;

        [Header("Zoom")]
        public float zoomSpeed = 6f;
        public float minZoom = 8f;
        public float maxZoom = 30f;

        [Header("Rotation")]
        public float rotationSpeed = 90f;

        public Camera Cam { get; private set; }
        public bool InputEnabled { get; set; } = true;

        float targetZoom;
        Vector3? focusTarget;

        public void Init(Camera cam)
        {
            Cam = cam;
            targetZoom = cam.orthographicSize;
        }

        void Update()
        {
            if (InputEnabled)
            {
                if (Application.isFocused && !Minimap.Instance.ContainsScreenPoint(Input.mousePosition))
                    MoveCamera();
                RotateCamera();
                ZoomCamera();
            }

            if (focusTarget.HasValue)
            {
                transform.position = Vector3.Lerp(transform.position, focusTarget.Value, 8f * Time.deltaTime);
                if ((transform.position - focusTarget.Value).sqrMagnitude < 0.01f) focusTarget = null;
            }

            Cam.orthographicSize = Mathf.Lerp(Cam.orthographicSize, targetZoom, 10f * Time.deltaTime);
            ClampToMap();
        }

        public void FocusOn(Vector3 worldPoint, bool instant = false)
        {
            worldPoint.y = 0f;
            if (instant)
            {
                transform.position = worldPoint;
                focusTarget = null;
            }
            else focusTarget = worldPoint;
        }

        public void SetZoom(float size) => targetZoom = Mathf.Clamp(size, minZoom, maxZoom);

        void MoveCamera()
        {
            Vector3 move = Vector3.zero;
            Vector3 mouse = Input.mousePosition;
            // Edge scrolling is off in the editor and in WebGL: a browser keeps reporting the last cursor
            // position after the mouse leaves the canvas, which would scroll the camera forever.
            bool edge = enableEdgeScrolling && !Application.isEditor && Application.platform != RuntimePlatform.WebGLPlayer
                        && mouse.x >= 0 && mouse.y >= 0 && mouse.x <= Screen.width && mouse.y <= Screen.height;

            if (Input.GetKey(KeyCode.W) || Input.GetKey(KeyCode.UpArrow) || (edge && mouse.y >= Screen.height - panBorderThickness)) move += transform.forward;
            if (Input.GetKey(KeyCode.S) || Input.GetKey(KeyCode.DownArrow) || (edge && mouse.y <= panBorderThickness)) move -= transform.forward;
            if (Input.GetKey(KeyCode.A) || Input.GetKey(KeyCode.LeftArrow) || (edge && mouse.x <= panBorderThickness)) move -= transform.right;
            if (Input.GetKey(KeyCode.D) || Input.GetKey(KeyCode.RightArrow) || (edge && mouse.x >= Screen.width - panBorderThickness)) move += transform.right;

            // Middle-mouse drag
            if (Input.GetMouseButton(2))
            {
                move -= transform.right * Input.GetAxis("Mouse X") * 3f;
                move -= transform.forward * Input.GetAxis("Mouse Y") * 3f;
            }

            if (move != Vector3.zero)
            {
                focusTarget = null;
                float zoomFactor = Cam.orthographicSize / 15f;
                transform.position += move * panSpeed * zoomFactor * Time.deltaTime;
            }
        }

        void RotateCamera()
        {
            if (Input.GetKey(KeyCode.Q)) transform.Rotate(Vector3.up, rotationSpeed * Time.deltaTime, Space.World);
            if (Input.GetKey(KeyCode.E)) transform.Rotate(Vector3.up, -rotationSpeed * Time.deltaTime, Space.World);
        }

        void ZoomCamera()
        {
            float scroll = Input.mouseScrollDelta.y;
            if (Mathf.Abs(scroll) > 0.01f) SetZoom(targetZoom - scroll * zoomSpeed * 0.5f);
        }

        void ClampToMap()
        {
            Vector3 p = transform.position;
            p.x = Mathf.Clamp(p.x, -mapHalfSize, mapHalfSize);
            p.z = Mathf.Clamp(p.z, -mapHalfSize, mapHalfSize);
            transform.position = p;
        }
    }
}
