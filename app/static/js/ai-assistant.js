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
    let recognition = null;
    let listening = false;
    let starting = false;

    /* =========================================
       STATUS MESSAGES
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
       OPEN AND CLOSE ASSISTANT
    ========================================= */

    function openAssistant() {

        panel.hidden = false;

        toggle.setAttribute("aria-expanded", "true");

        input.focus();
    }

    function stopListening() {

        if (recognition && (listening || starting)) {

            try {
                recognition.stop();
            } catch (error) {
                console.warn("Could not stop microphone.");
            }
        }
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
       MICROPHONE SUPPORT
    ========================================= */

    const SpeechRecognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;

    function resetMicrophoneButton() {

        listening = false;
        starting = false;

        if (voiceInput) {

            voiceInput.textContent = "Mic";

            voiceInput.classList.remove("is-listening");
            voiceInput.classList.remove("listening");

            voiceInput.setAttribute("aria-pressed", "false");

            voiceInput.setAttribute(
                "aria-label",
                "Start voice input"
            );
        }
    }

    function recognitionErrorMessage(error) {

        switch (error) {

            case "not-allowed":
            case "service-not-allowed":
                return "Microphone permission was denied. Allow microphone access for SAMTECH SOLUTIONS in your browser settings.";

            case "no-speech":
                return "No speech detected. Please speak clearly and try again.";

            case "audio-capture":
                return "The browser could not access your microphone.";

            case "network":
                return "Voice recognition encountered a network problem. Check your internet connection.";

            case "language-not-supported":
                return "English voice recognition is not supported.";

            case "aborted":
                return "Voice recognition was stopped.";

            default:
                return "Voice recognition is temporarily unavailable. Please try again.";
        }
    }

    function startMicrophone() {

        if (starting || listening || !recognition) {
            return;
        }

        if (!window.isSecureContext) {

            setVoiceStatus(
                "Microphone access requires HTTPS or localhost."
            );

            return;
        }

        starting = true;

        setVoiceStatus("Starting microphone...");

        try {

            recognition.start();

        } catch (error) {

            starting = false;

            if (error.name === "InvalidStateError") {

                setVoiceStatus(
                    "Voice recognition is already running. Please wait."
                );

            } else {

                setVoiceStatus(
                    "Could not start the microphone. Please try again."
                );

                console.error(
                    "SAMTECH AI microphone start error:",
                    error
                );
            }
        }
    }

    if (SpeechRecognition && voiceInput) {

        recognition = new SpeechRecognition();

        recognition.lang = "en-US";
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        recognition.onstart = () => {

            starting = false;
            listening = true;

            voiceInput.textContent = "Stop";

            voiceInput.classList.add("is-listening");
            voiceInput.classList.add("listening");

            voiceInput.setAttribute("aria-pressed", "true");

            voiceInput.setAttribute(
                "aria-label",
                "Stop voice input"
            );

            setVoiceStatus(
                "Listening. Speak clearly into your microphone."
            );
        };

        recognition.onresult = event => {

            let finalTranscript = "";
            let interimTranscript = "";

            for (
                let i = event.resultIndex;
                i < event.results.length;
                i++
            ) {

                const transcript =
                    event.results[i][0].transcript;

                if (event.results[i].isFinal) {
                    finalTranscript += transcript;
                } else {
                    interimTranscript += transcript;
                }
            }

            if (finalTranscript.trim()) {

                const existingText = input.value.trim();

                input.value = (
                    existingText + " " + finalTranscript.trim()
                ).trim();

                setVoiceStatus(
                    "Speech captured. Review your message and press Send."
                );

                input.focus();

            } else if (interimTranscript.trim()) {

                setVoiceStatus(
                    "Recognising: " + interimTranscript.trim()
                );
            }
        };

        recognition.onerror = event => {

            starting = false;

            setVoiceStatus(
                recognitionErrorMessage(event.error)
            );

            console.warn(
                "SAMTECH AI speech recognition encountered an error:",
                event.error
            );
        };

        recognition.onnomatch = () => {

            setVoiceStatus(
                "Your speech was not recognised. Please try again."
            );
        };

        recognition.onend = () => {

            resetMicrophoneButton();
        };

        voiceInput.addEventListener("click", () => {

            if (listening) {

                recognition.stop();

                setVoiceStatus("Stopping microphone...");

                return;
            }

            if (starting) {
                return;
            }

            startMicrophone();
        });

    } else if (voiceInput) {

        voiceInput.disabled = true;

        voiceInput.title =
            "Voice input is not supported by this browser.";

        voiceInput.setAttribute(
            "aria-label",
            "Voice input is not supported"
        );

        setVoiceStatus(
            "Voice input is not supported by this browser. Please use Chrome or Microsoft Edge."
        );
    }

    /* =========================================
       SEND MESSAGE TO GEMINI
    ========================================= */

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const message = input.value.trim();

        if (!message || send.disabled) {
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
                voiceInput.disabled = !recognition;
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