using System;
using System.IO;
using System.Security.Cryptography;

namespace Object3D.Viewer
{
    [Serializable]
    public sealed class ViewerRequest
    {
        public string path;
        public string scanId;
        public string sha256;
        public string title;
        public bool isTestData;
        public bool flipUpright;

        // Receives a self-contained GLB only; never a network URL or external resource.
        public byte[] ReadVerified(string allowedRoot)
        {
            if (!Guid.TryParseExact(scanId, "D", out _))
                throw new InvalidDataException("Invalid scan id");
            if (sha256 == null || sha256.Length != 64)
                throw new InvalidDataException("Missing SHA-256");
            var file = Path.GetFullPath(path ?? "");
            var root = Path.GetFullPath(allowedRoot).TrimEnd(Path.DirectorySeparatorChar)
                + Path.DirectorySeparatorChar;
            if (!file.StartsWith(root, StringComparison.Ordinal) ||
                !file.EndsWith(".glb", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("GLB must be inside app storage");
            var length = new FileInfo(file).Length;
            if (length < 20 || length > 250L * 1024 * 1024)
                throw new InvalidDataException("Invalid GLB size");
            var bytes = File.ReadAllBytes(file);
            if (BitConverter.ToUInt32(bytes, 0) != 0x46546C67 ||
                BitConverter.ToUInt32(bytes, 4) != 2 ||
                BitConverter.ToUInt32(bytes, 8) != bytes.Length)
                throw new InvalidDataException("Invalid GLB header");
            using (var hash = SHA256.Create())
            {
                var actual = BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
                if (!string.Equals(actual, sha256, StringComparison.Ordinal))
                    throw new InvalidDataException("GLB checksum mismatch");
            }
            return bytes;
        }
    }
}
