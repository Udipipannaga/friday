import {useCallback, useEffect, useRef, useState} from 'react';
import {isWindowsLoopbackPage, MAX_SPEECH_WAV, prepareLocalSpeech} from './replySpeechText';
import './local-reply-speech.css';

type Message = {id: string; role: string; text: string};
type Job = {id: string; status: string};
type Phase = 'idle' | 'preparing' | 'speaking' | 'ready' | 'error';
type Pending = {conversation: string; job: string; previousReplyId: string | null};
type Playback = {
  id: string;
  controller: AbortController;
  audio?: HTMLAudioElement;
  url?: string;
  resume?: () => void;
};

function cleanAudio(run: Playback) {
  if (run.audio) {
    run.audio.pause();
    run.audio.removeAttribute('src');
    run.audio.load();
    run.audio = undefined;
  }
  if (run.url) { URL.revokeObjectURL(run.url); run.url = undefined; }
  run.resume = undefined;
}

export function useLocalReplySpeech({owner, active, conversationId, snapshotId, messages, jobs, microphoneBusy}: {
  owner: boolean; active: boolean; conversationId: string | null; snapshotId: string | null;
  messages: Message[]; jobs: Job[]; microphoneBusy: boolean;
}) {
  const localPage = owner && isWindowsLoopbackPage();
  const [available, setAvailable] = useState(false);
  const [checking, setChecking] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [phase, setPhase] = useState<Phase>('idle');
  const [activeMessage, setActiveMessage] = useState<string | null>(null);
  const [status, setStatus] = useState('');
  const playback = useRef<Playback | null>(null);
  const pending = useRef<Pending | null>(null);
  const autoEpoch = useRef(0);
  const autoEnabled = useRef(false);
  const scope = useRef({active, conversationId, available, snapshotId, microphoneBusy});
  scope.current = {active, conversationId, available, snapshotId, microphoneBusy};
  const previousScope = useRef({active, conversationId});
  const expectedNewConversation = useRef<string | null>(null);

  const abandon = useCallback(() => {
    const run = playback.current;
    playback.current = null;
    if (run) { run.controller.abort(); cleanAudio(run); }
  }, []);

  const stop = useCallback(() => {
    abandon();
    pending.current = null;
    setPhase('idle');
    setActiveMessage(null);
    setStatus('Voice stopped.');
  }, [abandon]);

  useEffect(() => {
    if (!localPage || !active) {setAvailable(false);setChecking(false);return;}
    const controller = new AbortController();
    setChecking(true);
    setAvailable(false);
    void fetch('/api/openultron/voice/status', {credentials: 'include', signal: controller.signal})
      .then(response => response.ok ? response.json() : null)
      .then(data => {if (!controller.signal.aborted) setAvailable(data?.enabled === true && data?.available === true);})
      .catch(() => {})
      .finally(() => {if (!controller.signal.aborted) setChecking(false);});
    return () => controller.abort();
  }, [localPage, active]);

  useEffect(() => {
    const prior = previousScope.current;
    const ownNewChat = prior.active && active && prior.conversationId === null && conversationId !== null &&
      conversationId === expectedNewConversation.current;
    if (!ownNewChat && (prior.active !== active || prior.conversationId !== conversationId)) autoEpoch.current++;
    expectedNewConversation.current = null;
    previousScope.current = {active, conversationId};
    abandon();
    if (!ownNewChat) pending.current = null;
    setActiveMessage(null);
    setPhase('idle');
    setStatus('');
    return abandon;
  }, [conversationId, active, abandon]);

  useEffect(() => {
    if (!available) {abandon();pending.current = null;setPhase('idle');setActiveMessage(null);}
  }, [available, abandon]);

  // Both auto-read and playback are session-scoped, not persisted.
  function toggleAuto(value: boolean) {
    autoEpoch.current++;
    autoEnabled.current = value;
    pending.current = null;
    setAutoSpeak(value);
    if (!value) stop();
    else setStatus('New replies to messages you send from now on will be spoken locally.');
  }

  function beginRequest(): number | null {
    return autoEnabled.current && scope.current.available && scope.current.active ? autoEpoch.current : null;
  }

  function expectConversation(conversation: string) {
    expectedNewConversation.current = conversation;
  }

  function noteRequest(epoch: number | null, conversation: string, job: string, previousReplyId: string | null) {
    if (epoch === null || epoch !== autoEpoch.current || !autoEnabled.current || !scope.current.active) return;
    if (scope.current.conversationId !== conversation && expectedNewConversation.current !== conversation) return;
    pending.current = {conversation, job, previousReplyId};
  }

  const speak = useCallback(async (message: Message) => {
    const current = scope.current;
    if (!current.available || !current.active || current.microphoneBusy || current.snapshotId !== current.conversationId || message.role !== 'assistant') return;
    abandon();
    pending.current = null;
    const prepared = prepareLocalSpeech(message.text);
    if (prepared.blocked || !prepared.chunks.length) {
      setActiveMessage(null);setPhase('error');
      setStatus(prepared.blocked ? 'This reply may contain credentials. Read it privately instead.' : 'No plain text to speak.');
      return;
    }
    const run: Playback = {id: message.id, controller: new AbortController()};
    playback.current = run;
    setActiveMessage(message.id);
    const suffix = (prepared.truncated ? ' Long answer: only the first bounded portion will be spoken; full text stays in the chat.' : '') +
      (prepared.omitted ? ' Code and links may be omitted.' : '');
    const announce = (value: string) => { if (playback.current === run) setStatus(value + suffix); };
    const ensureCurrent = () => {
      if (playback.current !== run || run.controller.signal.aborted || !scope.current.active ||
          scope.current.conversationId !== current.conversationId || scope.current.microphoneBusy) throw new Error('Voice stopped.');
    };
    const playChunk = (blob: Blob): Promise<void> => new Promise((resolve, reject) => {
      const audio = new Audio();
      run.audio = audio;
      run.url = URL.createObjectURL(blob);
      audio.src = run.url;
      audio.preload = 'auto';
      let ended = false;
      const finish = (error?: Error) => {
        if (ended) return;
        ended = true;
        run.controller.signal.removeEventListener('abort', cancel);
        audio.removeEventListener('ended', done);
        audio.removeEventListener('error', failed);
        window.clearTimeout(timer);
        cleanAudio(run);
        if (error) reject(error); else resolve();
      };
      const cancel = () => finish(new Error('Voice stopped.'));
      const done = () => finish();
      const failed = () => finish(new Error('The local WAV could not be played.'));
      const timer = window.setTimeout(() => finish(new Error('Voice playback timed out.')), 120000);
      const begin = () => {
        if (ended || playback.current !== run || run.controller.signal.aborted) return;
        run.resume = undefined;
        void audio.play().then(() => {
          if (ended || playback.current !== run) return;
          setPhase('speaking');announce('FRIDAY is speaking locally.');
        }).catch((error: unknown) => {
          if (ended || playback.current !== run) return;
          if (error instanceof DOMException && error.name === 'NotAllowedError') {
            run.resume = begin;
            setPhase('ready');announce('Audio is ready. Press Play audio to allow playback.');
          } else finish(new Error('Local audio could not be played. No browser voice fallback.'));
        });
      };
      run.controller.signal.addEventListener('abort', cancel, {once: true});
      audio.addEventListener('ended', done, {once: true});
      audio.addEventListener('error', failed, {once: true});
      begin();
    });

    try {
      for (const text of prepared.chunks) {
        ensureCurrent();
        setPhase('preparing');announce('Preparing local speech.');
        const requestController = new AbortController();
        const cancelRequest = () => requestController.abort();
        run.controller.signal.addEventListener('abort', cancelRequest, {once: true});
        const timer = window.setTimeout(cancelRequest, 55000);
        let blob: Blob;
        try {
          const response = await fetch('/api/openultron/voice/speak', {
            method: 'POST', credentials: 'include', signal: requestController.signal,
            headers: {'Content-Type': 'application/json', 'X-Friday-Request': '1'},
            body: JSON.stringify({text}),
          });
          ensureCurrent();
          if (!response.ok) throw new Error('Local Windows speech could not prepare this reply. No cloud fallback.');
          if (Number(response.headers.get('Content-Length')) > MAX_SPEECH_WAV) throw new Error('Local audio exceeded its size limit.');
          blob = await response.blob();
          if (blob.type !== 'audio/wav' || blob.size <= 44 || blob.size > MAX_SPEECH_WAV) throw new Error('Local voice returned invalid audio.');
        } finally {
          window.clearTimeout(timer);
          run.controller.signal.removeEventListener('abort', cancelRequest);
        }
        ensureCurrent();
        await playChunk(blob);
      }
      ensureCurrent();
      setPhase('idle');
      announce('Local voice finished.');
      setActiveMessage(null);
    } catch (error) {
      if (playback.current !== run) return;
      setPhase('error');setActiveMessage(null);
      announce(error instanceof Error && error.name !== 'AbortError' ? error.message : 'Local speech timed out. No cloud fallback.');
    } finally {
      if (playback.current === run) {playback.current = null;cleanAudio(run);}
    }
  }, [abandon]);

  useEffect(() => {
    const request = pending.current;
    if (!request || !autoSpeak || !available || !active || microphoneBusy || snapshotId !== conversationId ||
        request.conversation !== conversationId) return;
    const job = jobs[0];
    if (!job || job.id !== request.job) return;
    if (job.status === 'failed' || job.status === 'cancelled') {pending.current = null;return;}
    if (job.status !== 'succeeded') return;
    const reply = messages[messages.length - 1];
    if (!reply || reply.role !== 'assistant' || reply.id === request.previousReplyId) return;
    pending.current = null;
    void speak(reply);
  }, [autoSpeak, available, active, conversationId, snapshotId, jobs, messages, microphoneBusy, speak]);

  const outputActive = phase === 'preparing' || phase === 'speaking' || phase === 'ready';
  return {localPage, available, checking, autoSpeak, phase, activeMessage, status, outputActive,
    toggleAuto, beginRequest, expectConversation, noteRequest, speak, stop,
    resume: () => playback.current?.resume?.()};
}

export type LocalReplySpeechState = ReturnType<typeof useLocalReplySpeech>;

export function ReplySpeakButton({message, voice, disabled}: {
  message: Message; voice: LocalReplySpeechState; disabled?: boolean;
}) {
  if (!voice.localPage || message.role !== 'assistant') return null;
  const current = voice.activeMessage === message.id;
  const resume = current && voice.phase === 'ready';
  return <button type="button" className="reply-speak-button"
    aria-label={resume ? 'Play generated FRIDAY audio' : current ? 'Stop this spoken reply' : 'Speak this FRIDAY reply locally'}
    disabled={!current && (disabled || !voice.available)}
    onClick={() => resume ? voice.resume() : current ? voice.stop() : void voice.speak(message)}>
    {resume ? 'Play audio' : current ? 'Stop voice' : 'Speak'}
  </button>;
}

export function ReplyVoicePanel({voice}: {voice: LocalReplySpeechState}) {
  if (!voice.localPage) return null;
  return <section className="local-reply-voice" aria-label="Local spoken replies">
    <div className="local-reply-voice-actions">
      <label><input type="checkbox" checked={voice.autoSpeak} disabled={!voice.available}
        onChange={e => voice.toggleAuto(e.target.checked)}/> Speak new replies automatically</label>
      {voice.phase === 'ready' && <button type="button" onClick={voice.resume}>Play audio</button>}
      {voice.outputActive && <button type="button" onClick={voice.stop}>Stop voice</button>}
    </div>
    <p role="status" aria-live="polite" className={voice.phase === 'error' ? 'voice-error' : ''}>
      {voice.status || (voice.checking ? 'Checking local voice…' : voice.available
        ? 'Speak any completed FRIDAY answer. Automatic speech is off by default.'
        : 'Local speech unavailable. Use the OpenUltron Windows launcher; no cloud voice fallback.')}
    </p>
    <details className="voice-privacy"><summary>Speech privacy</summary>Windows installed default voice · No browser or cloud voice fallback. Code and credential-like text may be skipped.</details>
  </section>;
}
