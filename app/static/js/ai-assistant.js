/* =========================================
   SAMTECH SOLUTIONS
   PUBLIC AI ASSISTANT
   CHAT + VOICE INPUT + VOICE OUTPUT
========================================= */

document.addEventListener("DOMContentLoaded", () => {

    const toggle = document.getElementById("samtech-ai-toggle");
    const panel = document.getElementById("samtech-ai-panel");
    const close = document.getElementById("samtech-ai-close");
    const clear = document.getElementById("samtech-ai-clear");

    const form = document.getElementById("samtech-ai-form");
    const input = document.getElementById("samtech-ai-input");
    const send = document.getElementById("samtech-ai-send");
    const messages = document.getElementById("samtech-ai-messages");

    const voiceInput = document.getElementById("samtech-ai-voice");
    const voiceOutput = document.getElementById("samtech-ai-voice-output");
    const voiceStatus = document.getElementById("samtech-ai-voice-status");

    const csrfToken = document
        .querySelector('meta[name="csrf-token"]')
        ?.getAttribute("content");

    if (
        !toggle || !panel || !close || !clear ||
        !form || !input || !send || !messages
    ) {
        console.warn("SAMTECH AI: Required chat elements are missing.");
        return;
    }

    const STORAGE_KEY = "samtech_ai_conversation_v1";

    const FRIENDLY_ERROR =
        "I'm temporarily unable to respond. Please try again shortly.";

    let history = [];
    let speechEnabled = false;

    let mediaRecorder = null;
    let mediaStream = null;
    let audioChunks = [];
    let listening = false;
    let starting = false;
    let transcribing = false;

    /* =========================================
       VOICE STATUS
    ========================================= */

    function setVoiceStatus(message) {

        if (voiceStatus) {
            voiceStatus.textContent = message;
        }
    }

    /* =========================================
       CHAT MESSAGES
    ========================================= */

    function addMessage(text, sender, save = true) {

        const message = document.createElement("div");

        message.className = `samtech-ai-message ${sender}`;
        message.textContent = text;

        messages.appendChild(message);
        messages.scrollTop = messages.scrollHeight;

        if (save) {
            saveConversation();
        }

        return message;
    }

    /* =========================================
       SAVE CONVERSATION
    ========================================= */

    function saveConversation() {

        const conversation = Array.from(
            messages.querySelectorAll(".samtech-ai-message")
        ).map(message => ({
            text: message.textContent,
            sender: message.classList.contains("user")
                ? "user"
                : "assistant"
        }));

        try {

            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify(conversation.slice(-30))
            );

        } catch (error) {

            console.warn("Could not save AI conversation.");
        }
    }

    /* =========================================
       LOAD CONVERSATION
    ========================================= */

    function loadConversation() {

        try {

            const saved = JSON.parse(
                localStorage.getItem(STORAGE_KEY) || "[]"
            );

            if (!Array.isArray(saved) || saved.length === 0) {
                return false;
            }

            messages.innerHTML = "";

            saved.slice(-30).forEach(item => {

                if (
                    !item ||
                    typeof item.text !== "string" ||
                    !["user", "assistant"].includes(item.sender)
                ) {
                    return;
                }

                const message = document.createElement("div");

                message.className =
                    `samtech-ai-message ${item.sender}`;

                message.textContent = item.text;

                messages.appendChild(message);
            });

            messages.scrollTop = messages.scrollHeight;

            history = saved
                .slice(-8)
                .map(item => ({
                    role: item.sender === "user" ? "user" : "model",
                    text: item.text
                }));

            return true;

        } catch (error) {

            console.warn("Could not load saved conversation.");
            return false;
        }
    }

    /* =========================================
       MICROPHONE BUTTON STATE
    ========================================= */

    function setMicrophoneButton(active) {

        if (!voiceInput) {
            return;
        }

        voiceInput.textContent = active ? "Stop" : "Mic";
        voiceInput.classList.toggle("is-listening", active);
        voiceInput.classList.toggle("listening", active);
        voiceInput.setAttribute("aria-pressed", String(active));
        voiceInput.setAttribute(
            "aria-label",
            active ? "Stop voice recording" : "Start voice recording"
        );
    }

    function resetMicrophoneButton() {

        listening = false;
        starting = false;
        setMicrophoneButton(false);
    }

    /* =========================================
       STOP MICROPHONE
    ========================================= */

    function stopListening() {

        if (mediaRecorder && mediaRecorder.state === "recording") {
            setVoiceStatus("Finishing recording...");
            mediaRecorder.stop();
            return;
        }

        if (starting && !mediaRecorder) {
            starting = false;
            resetMicrophoneButton();

            if (mediaStream) {
                mediaStream.getTracks().forEach(track => track.stop());
                mediaStream = null;
            }

            setVoiceStatus("Recording cancelled.");
        }
    }


    /* =========================================
       OPEN AND CLOSE ASSISTANT
    ========================================= */

    function openAssistant() {

        panel.hidden = false;

        toggle.setAttribute("aria-expanded", "true");

        input.focus();
    }

    function closeAssistant() {

        stopListening();

        panel.hidden = true;

        toggle.setAttribute("aria-expanded", "false");
    }

    toggle.addEventListener("click", () => {

        if (panel.hidden) {
            openAssistant();
        } else {
            closeAssistant();
        }
    });

    close.addEventListener("click", closeAssistant);

    /* =========================================
       CLEAR CONVERSATION
    ========================================= */

    clear.addEventListener("click", () => {

        const confirmed = window.confirm(
            "Clear your SAMTECH AI conversation?"
        );

        if (!confirmed) {
            return;
        }

        stopListening();

        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }

        history = [];

        messages.innerHTML = "";

        addMessage(
            "Hello! Welcome to SAMTECH SOLUTIONS. How can I assist you today?",
            "assistant"
        );

        localStorage.removeItem(STORAGE_KEY);

        setVoiceStatus("");
    });

    /* =========================================
       VOICE OUTPUT
    ========================================= */

    function speakResponse(text) {

        if (
            !speechEnabled ||
            !("speechSynthesis" in window)
        ) {
            return;
        }

        window.speechSynthesis.cancel();

        const speech = new SpeechSynthesisUtterance(text);

        speech.lang = "en-US";
        speech.rate = 1;
        speech.pitch = 1;

        window.speechSynthesis.speak(speech);
    }

    if (voiceOutput) {

        voiceOutput.addEventListener("click", () => {

            if (!("speechSynthesis" in window)) {

                setVoiceStatus(
                    "Spoken responses are not supported by this browser."
                );

                return;
            }

            speechEnabled = !speechEnabled;

            voiceOutput.textContent =
                speechEnabled ? "Voice On" : "Voice Off";

            voiceOutput.setAttribute(
                "aria-pressed",
                String(speechEnabled)
            );

            if (!speechEnabled) {
                window.speechSynthesis.cancel();
            }
        });
    }

    /* =========================================
       AUDIO RECORDING AND GEMINI TRANSCRIPTION
    ========================================= */

    function getSupportedAudioType() {

        if (!window.MediaRecorder) {
            return "";
        }

        const candidates = [
            "audio/webm;codecs=opus",
            "audio/webm",
            "audio/ogg;codecs=opus",
            "audio/ogg",
            "audio/mp4"
        ];

        return candidates.find(type =>
            MediaRecorder.isTypeSupported(type)
        ) || "";
    }

    async function startMicrophone() {

        if (starting || listening || transcribing) {
            return;
        }

        if (
            !window.isSecureContext ||
            !navigator.mediaDevices ||
            !navigator.mediaDevices.getUserMedia ||
            !window.MediaRecorder
        ) {
            setVoiceStatus(
                "Audio recording requires a supported browser and HTTPS or localhost."
            );
            return;
        }

        if (!csrfToken) {
            setVoiceStatus(
                "Your session needs refreshing. Reload the page and try again."
            );
            return;
        }

        starting = true;
        audioChunks = [];
        setMicrophoneButton(true);
        setVoiceStatus("Requesting microphone access...");

        try {

            mediaStream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true
                }
            });

            const mimeType = getSupportedAudioType();

            mediaRecorder = mimeType
                ? new MediaRecorder(mediaStream, { mimeType })
                : new MediaRecorder(mediaStream);

            mediaRecorder.ondataavailable = event => {

                if (event.data && event.data.size > 0) {
                    audioChunks.push(event.data);
                }
            };

            mediaRecorder.onerror = event => {
                console.error(
                    "SAMTECH AI audio recording error:",
                    event.error || event
                );
                setVoiceStatus(
                    "An audio recording error occurred. Please try again."
                );
            };

            mediaRecorder.onstop = async () => {

                const recordedType =
                    mediaRecorder.mimeType || mimeType || "audio/webm";

                const audioBlob = new Blob(audioChunks, {
                    type: recordedType
                });

                if (mediaStream) {
                    mediaStream.getTracks().forEach(track => track.stop());
                    mediaStream = null;
                }

                mediaRecorder = null;
                audioChunks = [];
                resetMicrophoneButton();

                if (!audioBlob.size) {
                    setVoiceStatus(
                        "No audio was captured. Please try recording again."
                    );
                    return;
                }

                await transcribeRecording(audioBlob);
            };

            mediaRecorder.start(250);
            starting = false;
            listening = true;
            setMicrophoneButton(true);
            setVoiceStatus(
                "Recording... Speak naturally. Press Stop when you are finished."
            );

        } catch (error) {

            console.error(
                "SAMTECH AI microphone access failed:",
                error
            );

            if (mediaStream) {
                mediaStream.getTracks().forEach(track => track.stop());
                mediaStream = null;
            }

            mediaRecorder = null;
            resetMicrophoneButton();

            if (error && error.name === "NotAllowedError") {
                setVoiceStatus(
                    "Microphone permission was denied. Allow microphone access for this website in Chrome."
                );
            } else if (error && error.name === "NotFoundError") {
                setVoiceStatus(
                    "No microphone was found. Connect or enable a microphone and try again."
                );
            } else {
                setVoiceStatus(
                    "Could not start audio recording. Check your microphone and try again."
                );
            }
        }
    }

    async function transcribeRecording(audioBlob) {

        if (transcribing) {
            return;
        }

        transcribing = true;

        if (voiceInput) {
            voiceInput.disabled = true;
        }

        setVoiceStatus("Transcribing your recording...");

        try {

            const extension = audioBlob.type.includes("ogg")
                ? "ogg"
                : audioBlob.type.includes("mp4")
                    ? "mp4"
                    : "webm";

            const formData = new FormData();

            formData.append(
                "audio",
                audioBlob,
                `samtech-recording.${extension}`
            );

            const response = await fetch("/ai/transcribe", {
                method: "POST",
                headers: {
                    "X-CSRFToken": csrfToken
                },
                body: formData
            });

            let data = {};

            try {
                data = await response.json();
            } catch (error) {
                throw new Error("The transcription server returned an invalid response.");
            }

            if (
                !response.ok ||
                !data ||
                typeof data.transcript !== "string" ||
                !data.transcript.trim()
            ) {
                throw new Error(
                    data.error || "The recording could not be transcribed."
                );
            }

            const transcript = data.transcript.trim();
            const existingText = input.value.trim();

            input.value = existingText
                ? `${existingText} ${transcript}`
                : transcript;

            input.focus();
            setVoiceStatus(
                "Transcription ready. Review your message and press Send."
            );

        } catch (error) {

            console.error("SAMTECH AI transcription failed:", error);

            setVoiceStatus(
                error.message ||
                "The recording could not be transcribed. Please try again."
            );

        } finally {

            transcribing = false;

            if (voiceInput) {
                voiceInput.disabled = false;
            }
        }
    }

    if (
        voiceInput &&
        window.MediaRecorder &&
        navigator.mediaDevices &&
        navigator.mediaDevices.getUserMedia
    ) {

        voiceInput.addEventListener("click", () => {

            if (starting || listening) {
                stopListening();
                return;
            }

            startMicrophone();
        });

    } else if (voiceInput) {

        voiceInput.disabled = true;
        voiceInput.title =
            "Audio recording is not supported by this browser.";

        voiceInput.setAttribute(
            "aria-label",
            "Audio recording is not supported"
        );

        setVoiceStatus(
            "Audio recording is not supported. Please use an updated version of Chrome or Edge over HTTPS."
        );
    }


    /* =========================================
       SEND MESSAGE TO GEMINI
    ========================================= */

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const message = input.value.trim();

        if (!message || send.disabled || transcribing || listening || starting) {
            return;
        }

        if (!csrfToken) {

            addMessage(
                "Your session needs refreshing. Please reload the page and try again.",
                "assistant"
            );

            return;
        }

        stopListening();

        addMessage(message, "user");

        input.value = "";

        send.disabled = true;
        input.disabled = true;

        if (voiceInput) {
            voiceInput.disabled = true;
        }

        const typing = addMessage(
            "Please wait while I prepare a response.",
            "assistant",
            false
        );

        try {

            const response = await fetch("/ai/chat", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken
                },

                body: JSON.stringify({
                    message: message,
                    history: history
                })
            });

            let data = {};

            try {
                data = await response.json();
            } catch (error) {
                throw new Error("Invalid server response.");
            }

            if (
                !response.ok ||
                !data ||
                typeof data.reply !== "string" ||
                !data.reply.trim()
            ) {
                throw new Error("AI request failed.");
            }

            typing.remove();

            addMessage(data.reply.trim(), "assistant");

            history.push({
                role: "user",
                text: message
            });

            history.push({
                role: "model",
                text: data.reply.trim()
            });

            history = history.slice(-8);

            speakResponse(data.reply.trim());

        } catch (error) {

            typing.remove();

            console.error(
                "SAMTECH AI request failed. Technical details are available in the server logs."
            );

            addMessage(
                FRIENDLY_ERROR,
                "assistant"
            );

        } finally {

            send.disabled = false;
            input.disabled = false;

            if (voiceInput) {
                voiceInput.disabled = !(
                    window.MediaRecorder &&
                    navigator.mediaDevices &&
                    navigator.mediaDevices.getUserMedia
                );
            }

            input.focus();
        }
    });

    /* =========================================
       INITIALIZE ASSISTANT
    ========================================= */

    if (!loadConversation()) {

        addMessage(
            "Hello! Welcome to SAMTECH SOLUTIONS. How can I assist you today?",
            "assistant"
        );
    }

});