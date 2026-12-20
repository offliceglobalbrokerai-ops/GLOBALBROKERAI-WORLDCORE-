# ASIS VOICE X plugin package

This package contains the local browser-native ASIS voice interface. It uses the Web Speech API and voices provided by the device/browser; it does not require network access, microphone permission, an API key, or a third-party voice account.

The five UI profiles are selectable presets. The actual voice identity depends on voices installed by the operating system. The package does not claim that every device provides distinct child/boy/girl voices.

The frontend component is integrated into the WORLDCORE IDE build. The current WORLDCORE backend plugin registry stores plugin metadata and does not execute downloaded frontend code. Installing this package into the backend registry alone will not mount the React component.
