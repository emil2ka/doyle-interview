// Project configuration — editable for credits, interviewer variant, language, and graphics defaults.
export const CONFIG = {
  title: {
    overline: 'A CONVERSATION WITH',
    main: 'SIR ARTHUR CONAN DOYLE',
    subtitle: 'Crowborough, Sussex · 1927',
    locationCard: 'Windlesham, Crowborough — 1927',
  },
  credits: {
    students: 'An English pair project', // Update with student names, e.g. 'An English pair project · Name 1 & Name 2'
  },
  // 'male' (1920s male journalist) or 'female' (1920s female journalist)
  interviewerVariant: 'male',
  // Default speech recognition locale ('en-GB' or 'en-US')
  defaultLang: 'en-GB',
  // Networking
  net: {
    peerPrefix: 'doyle-',
    peerFallbackTimeoutMs: 8000,
    reconnectDelayMs: 2000,
    mqttBrokerUrl: 'wss://broker.hivemq.com:8884/mqtt',
    mqttTopicPrefix: 'doyle/',
  },
  // Visual quality default ('high' | 'low')
  defaultQuality: 'high',
  // Subtle ambient audio volume (0..1) so live classroom voices always stay front and center
  ambientVolume: 0.10,
};

export const ROLES = {
  I: {
    code: 'I',
    name: 'THE INTERVIEWER',
    displayName: 'The Interviewer',
    shortName: 'Interviewer',
  },
  D: {
    code: 'D',
    name: 'SIR ARTHUR CONAN DOYLE',
    displayName: 'Sir Arthur Conan Doyle',
    shortName: 'Sir Arthur Conan Doyle',
  },
};
