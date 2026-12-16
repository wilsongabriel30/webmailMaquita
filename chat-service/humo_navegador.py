# Navegador real (Chromium sin ventana) manejado por CDP, para los candados que
# necesitan audio y video de verdad. Lo usa humo_llamada_real.py.
import json, os, shutil, subprocess, tempfile, time, urllib.request
import websocket

CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser') or '/usr/bin/chromium'

# Se inyecta antes que cualquier script de la pagina: guarda cada RTCPeerConnection
# para poder leerle las estadisticas y, si se pide, obliga a pasar por el TURN.
ESPIA_WEBRTC = r"""
(function () {
    var Original = window.RTCPeerConnection;
    if (!Original || window.__humoPcs) return;
    window.__humoPcs = [];
    window.__humoErrores = [];
    window.addEventListener('error', function (e) { window.__humoErrores.push(String(e.message)); });
    window.addEventListener('unhandledrejection', function (e) { window.__humoErrores.push('promesa: ' + String(e.reason)); });
    function Espia(config) {
        config = config || {};
        if (window.__humoSoloRelay) config.iceTransportPolicy = 'relay';
        var pc = new Original(config);
        window.__humoPcs.push({ pc: pc, servidores: JSON.parse(JSON.stringify(config.iceServers || [])) });
        return pc;
    }
    Espia.prototype = Original.prototype;
    Object.keys(Original).forEach(function (k) { Espia[k] = Original[k]; });
    Espia.generateCertificate = Original.generateCertificate;
    window.RTCPeerConnection = Espia;
})();
"""

LEER_ESTADO = r"""
(async function () {
    var salida = { detalle: '', errores: window.__humoErrores || [], conexiones: [] };
    var d = document.getElementById('vcDetalle'); if (d) salida.detalle = d.textContent.trim();
    for (var i = 0; i < (window.__humoPcs || []).length; i++) {
        var reg = window.__humoPcs[i], pc = reg.pc;
        var c = { estado: pc.connectionState, ice: pc.iceConnectionState, audioRecibido: 0, audioEnviado: 0,
                  videoRecibido: 0, par: '', urls: [] };
        reg.servidores.forEach(function (s) { c.urls = c.urls.concat(s.urls || []); });
        try {
            var st = await pc.getStats(), porId = {}, elegido = null;
            st.forEach(function (r) { porId[r.id] = r; });
            st.forEach(function (r) {
                if (r.type === 'inbound-rtp' && r.kind === 'audio') c.audioRecibido += r.bytesReceived || 0;
                if (r.type === 'inbound-rtp' && r.kind === 'video') c.videoRecibido += r.bytesReceived || 0;
                if (r.type === 'outbound-rtp' && r.kind === 'audio') c.audioEnviado += r.bytesSent || 0;
                if (r.type === 'transport' && r.selectedCandidatePairId) elegido = porId[r.selectedCandidatePairId];
            });
            if (elegido) {
                var l = porId[elegido.localCandidateId] || {}, r2 = porId[elegido.remoteCandidateId] || {};
                c.par = (l.candidateType || '?') + '/' + (l.protocol || '?') + (l.relayProtocol ? '(' + l.relayProtocol + ')' : '')
                      + ' -> ' + (r2.candidateType || '?') + ' ' + (r2.address || r2.ip || '') + ':' + (r2.port || '');
            }
        } catch (e) { c.par = 'sin estadisticas: ' + e; }
        salida.conexiones.push(c);
    }
    return JSON.stringify(salida);
})()
"""


class Navegador:
    def __init__(self, puerto, nombre):
        self.puerto, self.nombre, self._id = puerto, nombre, 0
        self.perfil = tempfile.mkdtemp(prefix='humo-llamada-')
        self.proc = subprocess.Popen([
            CHROMIUM, '--headless=new', '--no-sandbox', '--disable-gpu', '--mute-audio',
            '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
            '--autoplay-policy=no-user-gesture-required',
            '--remote-debugging-port=%d' % puerto, '--remote-allow-origins=*',
            '--user-data-dir=' + self.perfil, 'about:blank',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.ws = websocket.create_connection(self._url_pagina(), timeout=30)
        self.consola = []
        for metodo in ('Page.enable', 'Network.enable', 'Runtime.enable'):
            self.cdp(metodo)
        self.cdp('Page.addScriptToEvaluateOnNewDocument', source=ESPIA_WEBRTC)

    def _url_pagina(self):
        limite = time.time() + 20
        while time.time() < limite:
            try:
                paginas = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json' % self.puerto, timeout=2))
                for p in paginas:
                    if p.get('type') == 'page':
                        return p['webSocketDebuggerUrl']
            except Exception:
                time.sleep(0.4)
        raise RuntimeError('Chromium no arranco (%s)' % self.nombre)

    def cdp(self, metodo, **params):
        self._id += 1
        mi_id = self._id
        self.ws.send(json.dumps({'id': mi_id, 'method': metodo, 'params': params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == mi_id:
                if 'error' in m:
                    raise RuntimeError('%s: %s' % (metodo, m['error'].get('message')))
                return m.get('result', {})
            if m.get('method') == 'Runtime.consoleAPICalled' and m['params'].get('type') in ('error', 'warning'):
                texto = ' '.join(str(a.get('value', a.get('description', ''))) for a in m['params'].get('args', []))
                self.consola.append(texto[:300])

    def preparar(self, base, token, solo_relay=False, bloquear=None):
        dominio = base.split('://', 1)[1].split('/', 1)[0]
        self.cdp('Network.setCookie', name='access_token', value=token, domain=dominio, path='/',
                 secure=True, httpOnly=True)
        if bloquear:
            self.cdp('Network.setBlockedURLs', urls=bloquear)
        if solo_relay:
            self.cdp('Page.addScriptToEvaluateOnNewDocument', source='window.__humoSoloRelay = true;')

    def abrir(self, url):
        self.cdp('Page.navigate', url=url)

    def evaluar(self, expresion):
        r = self.cdp('Runtime.evaluate', expression=expresion, awaitPromise=True, returnByValue=True)
        return r.get('result', {}).get('value')

    def estado(self):
        crudo = self.evaluar(LEER_ESTADO)
        return json.loads(crudo) if crudo else {'detalle': '', 'errores': [], 'conexiones': []}

    def cerrar(self):
        try: self.ws.close()
        except Exception: pass
        try:
            self.proc.terminate(); self.proc.wait(timeout=8)
        except Exception:
            try: self.proc.kill()
            except Exception: pass
        shutil.rmtree(self.perfil, ignore_errors=True)
