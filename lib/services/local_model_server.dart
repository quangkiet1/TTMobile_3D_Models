import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

/// Serves only the verified GLB, bundled renderer and fixed page on loopback.
class LocalModelServer {
  LocalModelServer._(
    this._server,
    this.modelPath,
    this._script,
    this.flipUpright,
  );
  final HttpServer _server;
  final String modelPath;
  final Uint8List _script;
  final bool flipUpright;
  Future<void>? _closing;
  late final Uri address = Uri.parse('http://127.0.0.1:${_server.port}/');

  static Future<LocalModelServer> start(
    String modelPath, {
    Future<Uint8List> Function()? scriptLoader,
    bool flipUpright = false,
  }) async {
    final script = scriptLoader == null
        ? (await rootBundle.load(
            'packages/model_viewer_plus/assets/model-viewer.min.js',
          )).buffer.asUint8List()
        : await scriptLoader();
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final local = LocalModelServer._(server, modelPath, script, flipUpright);
    server.listen(local._serve);
    return local;
  }

  Future<void> _serve(HttpRequest request) async {
    final response = request.response;
    try {
      if (request.method != 'GET' && request.method != 'HEAD') {
        response.statusCode = HttpStatus.methodNotAllowed;
      } else {
        switch (request.uri.path) {
          case '/':
            final bytes = utf8.encode(
              viewerHtml.replaceFirst(
                '<!-- orientation -->',
                flipUpright
                    ? 'orientation="180deg 0deg 0deg"'
                    : 'orientation="0deg 0deg 0deg"',
              ),
            );
            response.headers.contentType = ContentType.html;
            response.contentLength = bytes.length;
            if (request.method == 'GET') response.add(bytes);
          case '/model-viewer.min.js':
            response.headers.contentType = ContentType(
              'application',
              'javascript',
              charset: 'utf-8',
            );
            response.contentLength = _script.length;
            if (request.method == 'GET') response.add(_script);
          case '/model.glb':
            final file = File(modelPath);
            response.headers.contentType = ContentType('model', 'gltf-binary');
            response.contentLength = await file.length();
            if (request.method == 'GET') {
              await response.addStream(file.openRead());
            }
          default:
            response.statusCode = HttpStatus.notFound;
        }
      }
      await response.close();
    } catch (_) {
      // Closing a viewer while WebView is reading may close its socket first.
      try {
        await response.close();
      } catch (_) {
        /* Already closed. */
      }
    }
  }

  Future<void> close() =>
      _closing ??= _server.close(force: true).then<void>((_) {});
}

const viewerHtml = r'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<style>html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#edf3ef}
model-viewer{width:100%;height:100%;touch-action:none;--progress-bar-color:#176b59}</style>
<script type="module" src="/model-viewer.min.js"></script></head><body>
<model-viewer id="scan-model" src="/model.glb" camera-controls touch-action="none" <!-- orientation -->
 interaction-prompt="none" camera-orbit="0deg 75deg 105%" min-camera-orbit="auto 0deg 10%"
 max-camera-orbit="auto 180deg 400%" shadow-intensity="0.5" exposure="1"
 alt="Mô hình dựng từ bộ ảnh của phiên đã chọn"></model-viewer>
<script>
const model = document.getElementById('scan-model');
let loaded = false, lastCamera = 0;
function emit(type, values = {}) {
  if (window.ViewerEvents) ViewerEvents.postMessage(JSON.stringify({type, ...values}));
}
function camera() {
  const o = model.getCameraOrbit();
  return {theta:o.theta, phi:o.phi, radius:o.radius, orientation:model.orientation};
}
function ready() {
  if (loaded) return;
  loaded = true;
  requestAnimationFrame(() => requestAnimationFrame(() => emit('ready', camera())));
}
model.addEventListener('load', ready);
model.addEventListener('error', () => emit('error'));
model.addEventListener('camera-change', () => {
  if (loaded && performance.now() - lastCamera > 100) {
    lastCamera = performance.now(); emit('camera', camera());
  }
});
window.scanView = {
  async upright(value) {
    try {
      model.orientation=value?'180deg 0deg 0deg':'0deg 0deg 0deg';
      await model.updateComplete;
      await model.updateFraming();
      model.cameraTarget='auto auto auto'; model.cameraOrbit='0deg 75deg 105%';
      await model.updateComplete;
      model.jumpCameraToGoal(); emit('orientation', {upright:value});
    } catch (_) { emit('error'); }
  },
  zoom(factor) { if (!loaded) return; const o=camera(); model.cameraOrbit=`${o.theta}rad ${o.phi}rad ${o.radius*factor}m`; model.jumpCameraToGoal(); },
  rotate(delta) { if (!loaded) return; const o=camera(); model.cameraOrbit=`${o.theta+delta}rad ${o.phi}rad ${o.radius}m`; model.jumpCameraToGoal(); },
  reset() { if (!loaded) return; model.cameraTarget='auto auto auto'; model.cameraOrbit='0deg 75deg 105%'; model.fieldOfView='auto'; model.jumpCameraToGoal(); }
};
customElements.whenDefined('model-viewer').then(() => { if (model.loaded) ready(); });
</script></body></html>''';
