/* EntryPass / camera-to-existing-POST check-in.
 * QR decoding is local to the browser. Ticket validation remains server-side.
 * Library: html5-qrcode 2.3.8 (Apache-2.0), loaded on demand with SRI.
 */
(function () {
    "use strict";
    const panel = document.querySelector("[data-l3-scanner]");
    if (!panel) return;

    const form = document.getElementById("entrypass-checkin-form");
    const codeInput = form && form.querySelector('input[name="ticket_code"]');
    const startButton = panel.querySelector("[data-l3-start]");
    const stopButton = panel.querySelector("[data-l3-stop]");
    const flipButton = panel.querySelector("[data-l3-flip-preview]");
    const statusNode = panel.querySelector("[data-l3-status]");
    const eventId = panel.dataset.eventId;
    const enabled = panel.dataset.checkinEnabled === "true";
    const hasResult = panel.dataset.hasResult === "true";
    if (!form || !codeInput || !startButton || !stopButton || !flipButton || !statusNode || !eventId) return;

    const storageKey = `entrypass-camera:${eventId}`;
    const lastKey = `${storageKey}:last`;
    const flipKey = `${storageKey}:preview-flipped`;
    let reader = null;
    let running = false;
    let starting = false;
    let submitting = false;
    let lastCode = "";
    let lastTime = 0;
    // Camera frames are never flipped for decoding; only the on-screen video is.
    let previewFlipped = true;

    function storageGet(key) {
        try { return sessionStorage.getItem(key); } catch (_) { return null; }
    }
    function storageSet(key, value) {
        try { sessionStorage.setItem(key, value); } catch (_) { /* private mode */ }
    }
    function storageRemove(key) {
        try { sessionStorage.removeItem(key); } catch (_) { /* private mode */ }
    }
    function say(message, kind) {
        statusNode.textContent = message;
        statusNode.dataset.kind = kind || "info";
    }
    function buttons() {
        startButton.hidden = running || starting;
        stopButton.hidden = !running;
        flipButton.hidden = !running;
        flipButton.disabled = submitting;
        flipButton.textContent = previewFlipped ? "Use original camera view" : "Flip camera preview";
        flipButton.setAttribute("aria-pressed", String(previewFlipped));
        panel.dataset.previewFlipped = previewFlipped ? "true" : "false";
        startButton.disabled = !enabled || submitting;
        stopButton.disabled = submitting;
        panel.dataset.cameraActive = running ? "true" : "false";
    }
    function errorDescription(error) {
        const name = error && error.name;
        if (name === "NotAllowedError" || name === "PermissionDeniedError") {
            return "Camera access was denied. Allow camera permission in your browser, or enter the code manually.";
        }
        if (name === "NotFoundError" || name === "DevicesNotFoundError") {
            return "No camera was found. You can still check in by entering the ticket code.";
        }
        if (name === "NotReadableError" || name === "TrackStartError") {
            return "The camera is already in use. Close other camera apps and try again.";
        }
        return "The camera could not start. Try another browser or use manual entry.";
    }
    function loadDecoder() {
        if (window.Html5Qrcode && window.Html5QrcodeSupportedFormats) return Promise.resolve();
        if (window.__entrypassQrLoader) return window.__entrypassQrLoader;
        window.__entrypassQrLoader = new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = "https://cdnjs.cloudflare.com/ajax/libs/html5-qrcode/2.3.8/html5-qrcode.min.js";
            script.integrity = "sha512-r6rDA7W6ZeQhvl8S7yRVQUKVHdexq+GAlNkNNqVC7YyIV+NwqCTJe2hDWCiffTyRNOeGEzRRJ9ifvRm/HCzGYg==";
            script.crossOrigin = "anonymous";
            script.onload = () => {
                if (window.Html5Qrcode && window.Html5QrcodeSupportedFormats) resolve();
                else reject(new Error("QR decoder not available"));
            };
            script.onerror = () => reject(new Error("QR decoder download failed"));
            document.head.appendChild(script);
        }).catch((error) => { window.__entrypassQrLoader = null; throw error; });
        return window.__entrypassQrLoader;
    }
    async function stopReader() {
        if (!reader) {
            running = false;
            buttons();
            return;
        }
        const instance = reader;
        reader = null;
        try {
            if (running) await instance.stop();
        } catch (_) { /* stopping after a navigation may reject */ }
        try { instance.clear(); } catch (_) { /* nothing to clear */ }
        running = false;
        buttons();
    }
    function scanned(text) {
        if (submitting) return;
        const code = String(text || "").trim().toUpperCase();
        if (!/^EP-[A-F0-9]{32}$/.test(code)) {
            say("This is not an EntryPass QR ticket. Point the camera at an EntryPass ticket.", "error");
            return;
        }
        const now = Date.now();
        // Avoid immediately re-submitting the same QR code when the camera resumes.
        if (code === lastCode && now - lastTime < 12000) return;
        lastCode = code;
        lastTime = now;
        storageSet(lastKey, JSON.stringify({code, time: now}));
        storageSet(storageKey, "resume");
        submitting = true;
        codeInput.value = code;
        say("Ticket detected. Checking it against this event…", "success");
        buttons();
        stopReader().finally(() => {
            if (typeof form.requestSubmit === "function") form.requestSubmit();
            else form.submit();
        });
    }
    async function start() {
        if (running || starting || submitting || !enabled) return;
        storageRemove(storageKey);
        if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            say("Camera scanning needs HTTPS or localhost and a browser with camera support. Manual entry is available below.", "error");
            return;
        }
        starting = true;
        buttons();
        say("Preparing camera…", "info");
        try {
            await loadDecoder();
            const Reader = window.Html5Qrcode;
            const formats = window.Html5QrcodeSupportedFormats;
            reader = new Reader("entrypass-camera", {formatsToSupport: [formats.QR_CODE], verbose: false});
            // Decode the whole frame so QR codes outside a fixed center box work.
            // Keep the library's mirrored-code decoder enabled (also its default).
            const configuration = { fps: 10, disableFlip: false };
            const onSuccess = (text) => scanned(text);
            const onFailure = () => { /* no QR in this frame: normal */ };
            try {
                await reader.start({facingMode: "environment"}, configuration, onSuccess, onFailure);
            } catch (cameraError) {
                // Some desktop cameras do not advertise an environment-facing camera.
                if (cameraError && (cameraError.name === "NotAllowedError" || cameraError.name === "PermissionDeniedError")) throw cameraError;
                const cameras = await Reader.getCameras();
                if (!cameras.length) throw cameraError;
                const backCamera = cameras.find((camera) => /back|rear|environment/i.test(camera.label || ""));
                await reader.start((backCamera || cameras[0]).id, configuration, onSuccess, onFailure);
            }
            running = true;
            // Use an unmirrored preview by default for webcam/front-facing cameras.
            // Prefer the original view on rear-facing cameras. Staff can change it.
            const savedChoice = storageGet(flipKey);
            if (savedChoice === "true" || savedChoice === "false") {
                previewFlipped = savedChoice === "true";
            } else {
                let facingMode = "";
                try { facingMode = reader.getRunningTrackSettings().facingMode || ""; } catch (_) { /* optional */ }
                previewFlipped = facingMode !== "environment";
            }
            say("Camera ready. Hold an EntryPass QR code inside the frame.", "success");
        } catch (error) {
            const decoderFailure = error && /decoder|download/i.test(String(error.message || error));
            say(decoderFailure ? "The QR scanner library could not load. Check your internet connection or use manual entry." : errorDescription(error), "error");
            try { if (reader) reader.clear(); } catch (_) { /* ignored */ }
            reader = null;
            running = false;
        } finally {
            starting = false;
            buttons();
        }
    }

    startButton.addEventListener("click", () => { start(); });
    flipButton.addEventListener("click", () => {
        previewFlipped = !previewFlipped;
        storageSet(flipKey, String(previewFlipped));
        buttons();
        say("Preview orientation changed. QR decoding still checks both orientations.", "info");
    });
    stopButton.addEventListener("click", () => {
        storageRemove(storageKey);
        stopReader().then(() => say("Camera stopped. You can restart it or enter a code manually.", "info"));
    });
    window.addEventListener("pagehide", () => {
        // Preserve the one-time auto-resume marker only when a scan just submitted.
        if (!submitting) storageRemove(storageKey);
        if (reader && running) reader.stop().catch(() => {});
    });
    const last = storageGet(lastKey);
    if (last) {
        try {
            const saved = JSON.parse(last);
            if (Date.now() - saved.time < 12000) {
                lastCode = saved.code;
                lastTime = saved.time;
            }
        } catch (_) { /* stale cache */ }
    }
    const resume = storageGet(storageKey) === "resume";
    storageRemove(storageKey);
    if (!enabled) {
        say("Check-in is available only on the event date. Camera scanning is disabled for now.", "info");
    } else if (hasResult && resume) {
        say("Result shown above. Camera will resume for the next ticket.", "info");
        // Leave enough time to read success, duplicate, and invalid results.
        setTimeout(() => start(), 3500);
    }
    buttons();
})();
