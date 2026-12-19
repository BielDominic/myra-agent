// Barge-in real: ouvir o microfone ENQUANTO a Myra fala e parar o TTS
// assim que o usuário começar a falar, sem o eco da própria voz dela
// se autointerromper.
//
// Defesas anti-eco (em camadas, porque nenhuma sozinha basta):
//  1. getUserMedia com echoCancellation/noiseSuppression/autoGainControl
//     (o AEC do sistema remove a saída dos alto-falantes do microfone).
//  2. VAD adaptativo: o limiar acompanha o nível residual do eco do TTS
//     (EMA congelada quando há candidato a fala); só dispara com nível
//     bem acima do eco E sustentado por ~200 ms (clique/ruído curto não
//     interrompe; fala humana sim).
//  3. Período de graça curto no início do TTS p/ o AEC convergir.
//  4. Filtro de transcrição: se o Whisper devolver basicamente o texto
//     que a Myra estava falando, é eco — descarta e volta a ouvir.
(function (global) {
    "use strict";

    var MIC_CONSTRAINTS = {
        audio: {
            echoCancellation: { ideal: true },
            noiseSuppression: { ideal: true },
            autoGainControl: { ideal: true },
            channelCount: { ideal: 1 },
        },
    };

    // Detector puro (testável sem navegador): recebe RMS por quadro.
    function BargeInDetector(options) {
        var o = options || {};
        this.minRms = o.minRms != null ? o.minRms : 0.022;
        this.echoFactor = o.echoFactor != null ? o.echoFactor : 2.4;
        this.sustainMs = o.sustainMs != null ? o.sustainMs : 200;
        this.graceMs = o.graceMs != null ? o.graceMs : 350;
        this.reset(0);
    }
    BargeInDetector.prototype.reset = function (now) {
        this.startedAt = now || 0;
        this.echoLevel = 0;          // EMA do resíduo do TTS no microfone
        this.candidateSince = null;  // início da fala candidata sustentada
        this.triggered = false;
    };
    BargeInDetector.prototype.threshold = function () {
        return Math.max(this.minRms, this.echoLevel * this.echoFactor);
    };
    // Retorna true uma única vez, no quadro em que a interrupção dispara.
    BargeInDetector.prototype.feed = function (rms, now) {
        if (this.triggered) return false;
        var level = Math.max(0, Number(rms) || 0);
        if (now - this.startedAt < this.graceMs) {
            // AEC ainda convergindo: só calibra o nível do eco.
            this.echoLevel = Math.max(this.echoLevel * 0.8, level);
            return false;
        }
        if (level > this.threshold()) {
            if (this.candidateSince == null) this.candidateSince = now;
            if (now - this.candidateSince >= this.sustainMs) {
                this.triggered = true;
                return true;
            }
            return false;
        }
        // Sem candidato: o eco residual pode subir/descer devagar.
        this.candidateSince = null;
        this.echoLevel = this.echoLevel * 0.92 + level * 0.08;
        return false;
    };

    function normalizeWords(text) {
        return String(text || "")
            .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
            .toLowerCase().replace(/[^a-z0-9 ]/g, " ")
            .split(/\s+/).filter(Boolean);
    }
    // True se a transcrição é (quase) só o eco do que a Myra falava.
    function isEchoTranscript(transcript, spokenText) {
        var heard = normalizeWords(transcript);
        var spoken = normalizeWords(spokenText);
        if (!heard.length) return true;
        if (!spoken.length) return false;
        var spokenSet = {};
        spoken.forEach(function (w) { spokenSet[w] = true; });
        var overlap = heard.filter(function (w) { return spokenSet[w]; }).length;
        // Fala nova de verdade traz palavras fora do texto falado; eco é
        // subconjunto dele. Exige maioria fora do eco p/ aceitar.
        return overlap / heard.length >= 0.7;
    }

    function encodeWav(samples, sampleRate) {
        var targetRate = 16000;
        var ratio = sampleRate / targetRate;
        var outLength = Math.max(1, Math.floor(samples.length / ratio));
        var buffer = new ArrayBuffer(44 + outLength * 2);
        var view = new DataView(buffer);
        function writeString(offset, str) {
            for (var i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
        }
        writeString(0, "RIFF"); view.setUint32(4, 36 + outLength * 2, true);
        writeString(8, "WAVE"); writeString(12, "fmt ");
        view.setUint32(16, 16, true); view.setUint16(20, 1, true);
        view.setUint16(22, 1, true); view.setUint32(24, targetRate, true);
        view.setUint32(28, targetRate * 2, true); view.setUint16(32, 2, true);
        view.setUint16(34, 16, true); writeString(36, "data");
        view.setUint32(40, outLength * 2, true);
        for (var i = 0; i < outLength; i++) {
            var start = Math.floor(i * ratio);
            var end = Math.min(samples.length, Math.floor((i + 1) * ratio));
            var sum = 0, count = 0;
            for (var j = start; j < end; j++) { sum += samples[j]; count++; }
            var s = Math.max(-1, Math.min(1, count ? sum / count : 0));
            view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
        }
        return new Blob([buffer], { type: "audio/wav" });
    }

    // Monitor de microfone durante o TTS. Uso:
    //   var mon = new MyraBargeIn.Monitor({stream?, onBargeIn, onUtterance});
    //   await mon.arm(spokenText);   // antes/durante a fala da Myra
    //   mon.disarm();                // TTS terminou sem interrupção
    // onBargeIn dispara na hora (parar o áudio já); onUtterance(blob, spoken)
    // chega quando o usuário termina a frase (silêncio) p/ transcrever.
    function Monitor(options) {
        var o = options || {};
        this.onBargeIn = o.onBargeIn || function () {};
        this.onUtterance = o.onUtterance || function () {};
        this.externalStream = o.stream || null;
        this.detector = new BargeInDetector(o.detector);
        this.armed = false;
        this.capturing = false;
        this.spokenText = "";
    }
    Monitor.prototype._ensureGraph = async function () {
        if (this.context) { await this.context.resume().catch(function () {}); return; }
        if (!this.externalStream) {
            this.stream = await navigator.mediaDevices.getUserMedia(MIC_CONSTRAINTS);
        } else {
            this.stream = this.externalStream;
        }
        var Ctx = global.AudioContext || global.webkitAudioContext;
        this.context = new Ctx();
        await this.context.resume();
        this.source = this.context.createMediaStreamSource(this.stream);
        this.analyser = this.context.createAnalyser();
        this.analyser.fftSize = 1024;
        this.source.connect(this.analyser);
        // ScriptProcessor: captura PCM p/ pré-roll (não perder o início da
        // fala do usuário) e p/ montar o WAV da frase interrompida.
        this.processor = this.context.createScriptProcessor(2048, 1, 1);
        var self = this;
        this.processor.onaudioprocess = function (event) {
            var input = event.inputBuffer.getChannelData(0);
            self._onPcm(input);
        };
        this.source.connect(this.processor);
        // Destino mudo: o processador só roda ligado à saída.
        this.mute = this.context.createGain();
        this.mute.gain.value = 0;
        this.processor.connect(this.mute);
        this.mute.connect(this.context.destination);
        this.preRoll = [];
        this.preRollSamples = 0;
        this.capture = [];
        this.lastVoiceAt = 0;
        this.captureStartedAt = 0;
    };
    Monitor.prototype._onPcm = function (input) {
        if (!this.armed && !this.capturing) return;
        var copy = new Float32Array(input);
        if (this.capturing) {
            this.capture.push(copy);
            var sum = 0;
            for (var i = 0; i < copy.length; i++) sum += copy[i] * copy[i];
            var rms = Math.sqrt(sum / copy.length);
            var now = performance.now();
            if (rms > 0.012) this.lastVoiceAt = now;
            if ((now - this.lastVoiceAt > 900 && now - this.captureStartedAt > 600) ||
                now - this.captureStartedAt > 15000) {
                this._finishCapture();
            }
            return;
        }
        // Pré-roll de ~0,6 s: quando o VAD dispara, o começo da frase
        // (que o VAD levou ~200 ms p/ confirmar) já está guardado.
        this.preRoll.push(copy);
        this.preRollSamples += copy.length;
        var maxSamples = this.context.sampleRate * 0.6;
        while (this.preRollSamples > maxSamples && this.preRoll.length > 1) {
            this.preRollSamples -= this.preRoll.shift().length;
        }
    };
    Monitor.prototype._tick = function () {
        if (!this.armed) return;
        var data = new Uint8Array(this.analyser.fftSize);
        this.analyser.getByteTimeDomainData(data);
        var sum = 0;
        for (var i = 0; i < data.length; i++) {
            var v = (data[i] - 128) / 128;
            sum += v * v;
        }
        var rms = Math.sqrt(sum / data.length);
        if (this.detector.feed(rms, performance.now())) {
            this.armed = false;
            this.capturing = true;
            this.capture = this.preRoll.slice();
            this.preRoll = []; this.preRollSamples = 0;
            this.captureStartedAt = performance.now();
            this.lastVoiceAt = this.captureStartedAt;
            // Parar o TTS AGORA; a transcrição vem depois da frase.
            try { this.onBargeIn(this.spokenText); } catch (_) {}
            return;
        }
        var self = this;
        this.frame = requestAnimationFrame(function () { self._tick(); });
    };
    Monitor.prototype.arm = async function (spokenText) {
        if (!global.navigator || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            return false;
        }
        try {
            await this._ensureGraph();
        } catch (_) {
            return false; // sem microfone: barge-in por toque continua valendo
        }
        this.spokenText = String(spokenText || "");
        this.capturing = false;
        this.capture = [];
        this.detector.reset(performance.now());
        this.armed = true;
        cancelAnimationFrame(this.frame);
        this._tick();
        return true;
    };
    Monitor.prototype.disarm = function () {
        this.armed = false;
        cancelAnimationFrame(this.frame);
        // Não corta uma captura em andamento: a frase do usuário manda.
    };
    Monitor.prototype._finishCapture = function () {
        this.capturing = false;
        var total = 0;
        this.capture.forEach(function (c) { total += c.length; });
        var samples = new Float32Array(total);
        var offset = 0;
        this.capture.forEach(function (c) { samples.set(c, offset); offset += c.length; });
        this.capture = [];
        var blob = encodeWav(samples, this.context.sampleRate);
        try { this.onUtterance(blob, this.spokenText); } catch (_) {}
    };
    Monitor.prototype.dispose = function () {
        this.armed = false;
        this.capturing = false;
        cancelAnimationFrame(this.frame);
        if (this.processor) { this.processor.onaudioprocess = null; try { this.processor.disconnect(); } catch (_) {} }
        if (this.source) { try { this.source.disconnect(); } catch (_) {} }
        if (this.stream && !this.externalStream) {
            this.stream.getTracks().forEach(function (t) { t.stop(); });
        }
        this.stream = null;
        if (this.context) { this.context.close().catch(function () {}); this.context = null; }
    };

    global.MyraBargeIn = {
        MIC_CONSTRAINTS: MIC_CONSTRAINTS,
        Detector: BargeInDetector,
        Monitor: Monitor,
        isEchoTranscript: isEchoTranscript,
        encodeWav: encodeWav,
    };
    if (typeof module !== "undefined" && module.exports) {
        module.exports = global.MyraBargeIn;
    }
})(typeof window !== "undefined" ? window : globalThis);
