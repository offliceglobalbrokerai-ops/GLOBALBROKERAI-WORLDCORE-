import { useEffect, useState } from "react";
import "./asis-voice.css";

type VoiceProfile = "DĚTSKÝ" | "MUŽSKÝ" | "CHLAPECKÝ" | "ŽENSKÝ" | "HOLČIČÍ";
const PROFILES: VoiceProfile[] = ["DĚTSKÝ", "MUŽSKÝ", "CHLAPECKÝ", "ŽENSKÝ", "HOLČIČÍ"];
const MATCH_TERMS: Record<VoiceProfile, string[]> = {
  "DĚTSKÝ": ["child", "kid", "young"],
  "MUŽSKÝ": ["male", "man", "david", "thomas", "george", "daniel"],
  "CHLAPECKÝ": ["boy", "young male", "child"],
  "ŽENSKÝ": ["female", "woman", "zira", "samantha", "victoria", "karen"],
  "HOLČIČÍ": ["girl", "young female", "child"]
};

function chooseVoice(voices: SpeechSynthesisVoice[], profile: VoiceProfile, locale: string) {
  const language = locale.toLowerCase().split("-")[0];
  const localized = voices.filter((voice) => voice.lang.toLowerCase().startsWith(language));
  if (!localized.length) return undefined;
  const candidates = localized;
  const terms = MATCH_TERMS[profile];
  return candidates.find((voice) => terms.some((term) => voice.name.toLowerCase().includes(term))) ??
    candidates.find((voice) => voice.default) ?? candidates[0];
}

export default function AsisVoicePanel() {
  const [selected, setSelected] = useState<VoiceProfile | null>(null);
  const [screen, setScreen] = useState<"main" | "voices" | "settings">("main");
  const [pitch, setPitch] = useState(1);
  const [rate, setRate] = useState(1);
  const [volume, setVolume] = useState(1);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [status, setStatus] = useState("Vyber hlas ASIS.");
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;
  // ASIS greeting is Czech; do not accidentally pronounce Czech text with an
  // unrelated device-language voice.
  const locale = "cs-CZ";

  useEffect(() => {
    if (!supported) return;
    const load = () => setVoices(window.speechSynthesis.getVoices());
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, [supported]);

  useEffect(() => () => {
    if (supported) window.speechSynthesis.cancel();
  }, [supported]);

  function stopSpeech() {
    if (supported) window.speechSynthesis.cancel();
  }

  function speak(profile: VoiceProfile) {
    if (!supported) {
      setStatus("Toto zařízení nebo prohlížeč nepodporuje hlasový výstup.");
      return;
    }
    const utterance = new SpeechSynthesisUtterance(
      "Ahoj, jsem ASIS. Od teď mě můžeš využívat pro všechno."
    );
    utterance.lang = locale;
    utterance.pitch = pitch;
    utterance.rate = rate;
    utterance.volume = volume;
    const voice = chooseVoice(voices, profile, locale);
    if (voice) utterance.voice = voice;
    const hasCzechVoice = voices.some((item) => item.lang.toLowerCase().startsWith("cs"));
    if (!hasCzechVoice) {
      setStatus("Český hlas není v zařízení nalezen; prohlížeč zkusí systémový hlas pro cs-CZ.");
    }
    utterance.onstart = () => setStatus(hasCzechVoice ? "ASIS mluví." : "ASIS mluví; český hlas není potvrzen.");
    utterance.onend = () => setStatus("Hlas ASIS je připraven.");
    utterance.onerror = () => setStatus("Přehrávání hlasu se nezdařilo.");
    stopSpeech();
    window.speechSynthesis.speak(utterance);
  }

  return (
    <section className="asis-voice" aria-labelledby="asis-voice-title">
      <div className="asis-voice-heading">
        <p>PERSONAL VOICE X</p>
        <h2 id="asis-voice-title">ASIS</h2>
      </div>
      <button className="asis-cell" type="button" onClick={() => {
        if (screen === "settings" && selected) speak(selected);
        else setScreen(screen === "voices" ? "main" : "voices");
      }}>ASIS <span aria-hidden="true">›</span></button>
      {screen === "voices" && (
        <div className="asis-voice-options" role="group" aria-label="Výběr hlasu">
          {PROFILES.map((profile) => (
            <button className="asis-cell" type="button" key={profile}
              onClick={() => { setSelected(profile); setScreen("settings"); speak(profile); }}>
              {profile}<span aria-hidden="true">›</span>
            </button>
          ))}
        </div>
      )}
      {screen === "settings" && selected && (
        <>
        <button className="asis-cell selected" type="button" onClick={() => speak(selected)}>
          {selected}<span aria-hidden="true">▶</span>
        </button>
        <div className="asis-voice-controls">
          <label className="asis-cell asis-range-cell">
            <span>VÝŠKA / HLOUBKA</span>
            <input aria-label="Výška a hloubka hlasu" type="range" min="0.5" max="2" step="0.01"
              value={pitch} onChange={(event) => setPitch(Number(event.target.value))} />
          </label>
          <label className="asis-cell asis-range-cell">
            <span>RYCHLOST</span>
            <input aria-label="Rychlost hlasu" type="range" min="0.65" max="1.35" step="0.01"
              value={rate} onChange={(event) => setRate(Number(event.target.value))} />
          </label>
          <label className="asis-cell asis-range-cell">
            <span>HLASITOST</span>
            <input aria-label="Hlasitost hlasu" type="range" min="0" max="1" step="0.01"
              value={volume} onChange={(event) => setVolume(Number(event.target.value))} />
          </label>
          <button className="asis-cell" type="button" onClick={() => speak(selected)}>PŘEHRÁT HLAS <span aria-hidden="true">▶</span></button>
          <button className="asis-cell" type="button" onClick={() => {
            stopSpeech(); setStatus("Přehrávání zastaveno.");
          }}>ZASTAVIT</button>
          <button className="asis-cell" type="button" onClick={() => setScreen("voices")}>ZMĚNIT HLAS</button>
        </div>
        </>
      )}
      <p className="asis-voice-status" role="status">{status}</p>
      {!supported && <p className="asis-voice-status">Hlasový výstup není v tomto prohlížeči dostupný.</p>}
      <p className="asis-voice-note">Uvítací věta používá češtinu (cs-CZ). Dostupnost českého a konkrétního dětského či genderového hlasu závisí na instalovaných hlasech; nastavení výšky, rychlosti a hlasitosti ovládá přehrávání.</p>
    </section>
  );
}
