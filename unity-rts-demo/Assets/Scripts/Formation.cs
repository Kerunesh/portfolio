using System.Collections.Generic;
using UnityEngine;

namespace RtsDemo
{
    /// <summary>Grid formation that faces the direction of travel.</summary>
    public static class Formation
    {
        public static List<Vector3> Grid(Vector3 center, Vector3 fromPosition, int count, float spacing)
        {
            var result = new List<Vector3>(count);
            if (count == 0) return result;

            Vector3 forward = center - fromPosition;
            forward.y = 0f;
            forward = forward.sqrMagnitude > 0.01f ? forward.normalized : Vector3.forward;
            Vector3 right = Vector3.Cross(Vector3.up, forward);

            int columns = Mathf.CeilToInt(Mathf.Sqrt(count));
            int rows = Mathf.CeilToInt((float)count / columns);

            for (int i = 0; i < count; i++)
            {
                int row = i / columns;
                int col = i % columns;
                int inThisRow = row == rows - 1 ? count - row * columns : columns;   // centre the last row
                float x = (col - (inThisRow - 1) / 2f) * spacing;
                float z = ((rows - 1) / 2f - row) * spacing;
                result.Add(center + right * x + forward * z);
            }
            return result;
        }

        public static Vector3 Centroid(IReadOnlyList<Unit> units)
        {
            Vector3 sum = Vector3.zero;
            int n = 0;
            foreach (Unit u in units)
            {
                if (u == null) continue;
                sum += u.transform.position;
                n++;
            }
            return n > 0 ? sum / n : Vector3.zero;
        }
    }
}
