using System;
using System.IO;
using System.Security.Cryptography;
using NUnit.Framework;

namespace Object3D.Viewer.Tests
{
    public class ViewerRequestTests
    {
        string root;
        ViewerRequest request;
        [SetUp] public void Setup()
        {
            root = Path.Combine(Path.GetTempPath(), "object3d-unity-test-" + Guid.NewGuid());
            Directory.CreateDirectory(root);
            var data = new byte[20];
            Array.Copy(BitConverter.GetBytes(0x46546c67), 0, data, 0, 4);
            Array.Copy(BitConverter.GetBytes(2), 0, data, 4, 4);
            Array.Copy(BitConverter.GetBytes(data.Length), 0, data, 8, 4);
            var path = Path.Combine(root, "model.glb"); File.WriteAllBytes(path, data);
            using (var sha = SHA256.Create()) request = new ViewerRequest {
                path = path, scanId = Guid.NewGuid().ToString(),
                sha256 = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant()
            };
        }
        [TearDown] public void Cleanup() { Directory.Delete(root, true); }
        [Test] public void AcceptsExpectedBytes() { Assert.AreEqual(20, request.ReadVerified(root).Length); }
        [Test] public void RejectsWrongHash() { request.sha256 = new string('0',64); Assert.Throws<InvalidDataException>(() => request.ReadVerified(root)); }
        [Test] public void RejectsOutsideRoot() { Assert.Throws<InvalidDataException>(() => request.ReadVerified(Path.Combine(root,"other"))); }
        [Test] public void RejectsMissingFile() { File.Delete(request.path); Assert.Throws<FileNotFoundException>(() => request.ReadVerified(root)); }
        [Test] public void RejectsInvalidHeader() { var data = File.ReadAllBytes(request.path); data[0]=0; File.WriteAllBytes(request.path,data); Assert.Throws<InvalidDataException>(()=>request.ReadVerified(root)); }
        [Test] public void RejectsInvalidScanId() { request.scanId="../../other"; Assert.Throws<InvalidDataException>(()=>request.ReadVerified(root)); }
    }
}
