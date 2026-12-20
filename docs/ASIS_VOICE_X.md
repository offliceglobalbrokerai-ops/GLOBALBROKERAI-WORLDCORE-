# ASIS VOICE X

ASIS VOICE X is the first native voice-output module for GLOBALBROKERAI WORLD CORE.

## Current implementation
- Browser-native speech output through the Web Speech API; no external voice vendor or API key.
- Five selectable UI profiles: DĚTSKÝ, MUŽSKÝ, CHLAPECKÝ, ŽENSKÝ and HOLČIČÍ.
- Selecting a profile immediately speaks the ASIS greeting.
- Pitch/depth, speaking rate and volume controls.
- Replay and stop controls.
- Uses voices installed by the user's operating system/browser and prefers the current device language.

## Important limits
The Web Speech API does not guarantee that a device has a distinct child, boy or girl voice, nor does it expose reliable voice gender metadata. The profile selector matches available voice names where possible and otherwise falls back to a voice for the device language. Pitch/rate/volume are applied to playback. A dedicated bundled offline TTS engine and microphone/STT are separate future integrations.

## Privacy and permissions
This initial module does not upload text or audio to a remote provider. Speech synthesis is handled by the browser/operating system. Microphone access is not requested.

## Integration
AsisVoicePanel is mounted in the main WORLDCORE frontend. The backend plugin registry remains metadata-only; this frontend component is a local capability and does not execute downloaded plugin code.