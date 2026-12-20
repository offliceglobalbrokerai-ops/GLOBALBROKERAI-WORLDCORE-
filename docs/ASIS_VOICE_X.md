# ASIS VOICE X

ASIS VOICE X is the initial local speech-output interface for GLOBALBROKERAI WORLD CORE.

## Current implementation
- Browser-native speech output through the Web Speech API; no external voice vendor or API key.
- Five selectable UI profiles: DĚTSKÝ, MUŽSKÝ, CHLAPECKÝ, ŽENSKÝ and HOLČIČÍ.
- Selecting a profile immediately speaks the ASIS greeting in Czech (cs-CZ).
- Pitch/depth, speaking rate and volume controls.
- Replay and stop controls.
- Uses Czech voices exposed by the browser or operating system when available.

## Important limits
The Web Speech API does not guarantee that a device has a distinct child, boy, girl, male or female voice, and it does not expose reliable gender or age metadata. The profile selector can match some voice names, but profiles may resolve to the same installed Czech voice. If no Czech voice is available, the interface does not deliberately select an unrelated foreign-language voice; the browser may still attempt its configured system fallback for cs-CZ. A dedicated bundled offline TTS engine and microphone/speech recognition (STT) are separate future integrations.

## Privacy and permissions
This initial module does not upload text or audio to a remote provider. Speech synthesis is handled by the browser/operating system. Microphone access is not requested.

## Integration
AsisVoicePanel is mounted in the main WORLDCORE frontend. The backend plugin registry remains metadata-only; it does not execute downloaded frontend code. The plugin frontend copy is kept aligned with the component integrated into the IDE.
