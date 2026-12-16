// Inspect a localhost preview in a fresh headless Chrome profile, using CDP.
// No browser packages or user profile are used. Run preview.py first.
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {setTimeout: sleep} = require('node:timers/promises');

async function main() {
  const url = new URL(process.argv[2]);
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1') throw Error('Expected loopback preview URL');
  const output = path.resolve(process.argv[3]);
  const evidence = path.resolve(__dirname, '../../local_data/test_runs');
  if (!output.startsWith(evidence + path.sep)) throw Error('Output must be under local_data/test_runs');
  fs.mkdirSync(output); // Never overwrite earlier evidence/profile.
  const profile = path.join(output, 'profile');
  const log = fs.openSync(path.join(output, 'chrome.log'), 'wx');
  const chrome = spawn(process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', [
    '--headless=new', '--no-first-run', '--disable-background-networking', '--disable-component-update', '--disable-sync',
    '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars', '--window-size=1280,1000',
    '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0', '--user-data-dir=' + profile,
    'about:blank',
  ], {windowsHide: true, stdio: ['ignore', 'ignore', log]});
  let ws;
  let client;
  let id = 0;
  const pending = new Map();
  const call = (method, params={}) => new Promise((resolve, reject) => {
    const key = ++id;
    const timer = setTimeout(() => {pending.delete(key); reject(Error('CDP timeout: ' + method));}, 15000);
    pending.set(key, {resolve, reject, timer});
    ws.send(JSON.stringify({id:key, method, params}));
  });
  try {
    const activePort = path.join(profile, 'DevToolsActivePort');
    const start = Date.now();
    while (!fs.existsSync(activePort)) {
      if (Date.now()-start > 15000) throw Error('Chrome did not expose a debugging port');
      await sleep(100);
    }
    const port = fs.readFileSync(activePort, 'utf8').split('\n')[0];
    const page = await (await fetch(`http://127.0.0.1:${port}/json/new?${encodeURIComponent(url.href)}`, {method:'PUT'})).json();
    ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve,reject) => {ws.onopen=resolve; ws.onerror=reject;});
    ws.onmessage = ({data}) => {
      const reply=JSON.parse(data), task=pending.get(reply.id);
      if (!task) return;
      pending.delete(reply.id); clearTimeout(task.timer);
      reply.error ? task.reject(Error(reply.error.message)) : task.resolve(reply.result);
    };
    client=call;
    await call('Page.enable');
    const evaluate = async expression => (await call('Runtime.evaluate', {expression, returnByValue:true})).result.value;
    const deadline=Date.now()+45000;
    let loaded;
    while (Date.now()<deadline) {
      loaded=await evaluate('document.body?.dataset.modelLoaded');
      if (loaded==='true') break;
      if (loaded==='false') throw Error('Renderer rejected model');
      await sleep(300);
    }
    if (loaded!=='true') throw Error('Renderer did not finish within 45 seconds');
    for (const [name, angle] of [['front',0],['side',90],['back',180]]) {
      await evaluate(`document.querySelector('model-viewer').cameraOrbit='${angle}deg 75deg auto'`);
      await sleep(1000);
      const screen=await call('Page.captureScreenshot', {format:'png'});
      fs.writeFileSync(path.join(output, name+'.png'),Buffer.from(screen.data,'base64'));
    }
    const result={loaded:true,renderer:'Chrome headless / model-viewer 4.4.0',url:url.href,screenshots:['front.png','side.png','back.png']};
    fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(result,null,2));
    console.log(JSON.stringify(result));
  } finally {
    if (client) {try {await client('Browser.close');} catch (_) {}}
    if (ws) ws.close();
    for (const task of pending.values()) clearTimeout(task.timer);
    if (chrome.exitCode===null) chrome.kill();
    fs.closeSync(log);
  }
}
main().catch(error => {console.error(error.message);process.exitCode=1;});
